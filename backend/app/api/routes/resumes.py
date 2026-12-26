import logging
import re
from typing import Annotated
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from postgrest.exceptions import APIError
from pypdf.errors import PdfReadError
from storage3.exceptions import StorageException

from app.core.security import AuthenticatedUser, get_current_user
from app.core.supabase import get_admin_client
from app.schemas.resume import ResumeDetail, ResumeListItem
from app.services.extraction_service import (
    SpacyModelUnavailableError,
    extract_pdf_text,
    extract_resume_fields,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/resumes", tags=["resumes"])
MAX_RESUMES_PER_UPLOAD = 10
MAX_PDF_SIZE_BYTES = 10 * 1024 * 1024
RESUME_LIST_COLUMNS = (
    "id,file_path,candidate_name,email,phone,skills,experience,education,created_at"
)
RESUME_DETAIL_COLUMNS = f"{RESUME_LIST_COLUMNS},extracted_text"


def _safe_filename(filename: str) -> str:
    basename = filename.replace("\\", "/").rsplit("/", maxsplit=1)[-1]
    return re.sub(r"[^A-Za-z0-9._-]+", "_", basename).strip("._") or "resume.pdf"


def _resume_response_row(
    row: dict[str, object],
    *,
    include_text: bool = False,
) -> dict[str, object]:
    file_path = str(row["file_path"])
    stored_name = file_path.rsplit("/", maxsplit=1)[-1]
    original_filename = stored_name.split("__", maxsplit=1)[-1]
    response: dict[str, object] = {
        "id": row["id"],
        "original_filename": original_filename,
        "name": row.get("candidate_name") or "Unknown",
        "email": row.get("email"),
        "phone": row.get("phone"),
        "skills": row.get("skills") or [],
        "experience": row.get("experience") or "No clear experience info",
        "education": row.get("education") or [],
        "created_at": row["created_at"],
    }
    if include_text:
        response["raw_text"] = row.get("extracted_text") or ""
    return response


def _remove_storage_objects(paths: list[str]) -> None:
    if not paths:
        return
    try:
        get_admin_client().storage.from_("resumes").remove(paths)
    except (StorageException, httpx.HTTPError):
        logger.exception("Could not clean up staged resume files")


@router.post(
    "/upload",
    response_model=list[ResumeListItem],
    status_code=status.HTTP_201_CREATED,
)
def upload_resumes(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    files: Annotated[list[UploadFile], File(description="PDF resumes to process")],
) -> list[ResumeListItem]:
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Select at least one PDF file.",
        )
    if len(files) > MAX_RESUMES_PER_UPLOAD:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Upload no more than {MAX_RESUMES_PER_UPLOAD} PDFs at a time.",
        )

    prepared: list[dict[str, object]] = []
    try:
        for upload in files:
            filename = upload.filename or "resume.pdf"
            if not filename.lower().endswith(".pdf"):
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail=f"{filename} is not a PDF file.",
                )

            pdf_bytes = upload.file.read(MAX_PDF_SIZE_BYTES + 1)
            if len(pdf_bytes) > MAX_PDF_SIZE_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"{filename} exceeds the 10 MB per-file limit.",
                )
            if b"%PDF-" not in pdf_bytes[:1024]:
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail=f"{filename} is not a valid PDF file.",
                )

            try:
                raw_text = extract_pdf_text(pdf_bytes)
            except (PdfReadError, ValueError) as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Could not extract text from {filename}. "
                    "The PDF may be invalid, encrypted, or image-only.",
                ) from exc

            try:
                extracted = extract_resume_fields(raw_text)
            except SpacyModelUnavailableError as exc:
                logger.exception("spaCy model is unavailable")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=str(exc),
                ) from exc

            prepared.append(
                {
                    "filename": _safe_filename(filename),
                    "pdf_bytes": pdf_bytes,
                    "extracted": extracted,
                    "storage_path": (
                        f"{user.id}/{uuid4().hex}__{_safe_filename(filename)}"
                    ),
                }
            )
    finally:
        for upload in files:
            upload.file.close()

    client = get_admin_client()
    staged_paths: list[str] = []
    rows: list[dict[str, object]] = []
    try:
        for item in prepared:
            path = str(item["storage_path"])
            client.storage.from_("resumes").upload(
                path,
                item["pdf_bytes"],
                {"content-type": "application/pdf", "upsert": "false"},
            )
            staged_paths.append(path)
            extracted = item["extracted"]
            rows.append(
                {
                    "user_id": user.id,
                    "file_path": path,
                    "candidate_name": extracted["name"],
                    "email": extracted["email"],
                    "phone": extracted["phone"],
                    "skills": extracted["skills"],
                    "experience": extracted["experience"],
                    "education": extracted["education"],
                    "extracted_text": extracted["raw_text"],
                }
            )
    except (StorageException, httpx.HTTPError) as exc:
        _remove_storage_objects(staged_paths)
        logger.exception("Could not store uploaded resume for user %s", user.id)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not store the resume files in Supabase Storage.",
        ) from exc

    try:
        result = (
            client.table("resumes")
            .insert(rows)
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        _remove_storage_objects(staged_paths)
        logger.exception("Could not save resume records for user %s", user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The files were uploaded, but their extracted data could not be saved.",
        ) from exc

    if not result.data:
        _remove_storage_objects(staged_paths)
        logger.error("Supabase returned no resume rows for user %s", user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The resume records were not returned after saving.",
        )
    return [
        ResumeListItem.model_validate(_resume_response_row(row))
        for row in result.data
    ]


@router.get("", response_model=list[ResumeListItem])
def list_resumes(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> list[ResumeListItem]:
    try:
        result = (
            get_admin_client()
            .table("resumes")
            .select(RESUME_LIST_COLUMNS)
            .eq("user_id", user.id)
            .order("created_at", desc=True)
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not list resumes for user %s", user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load resumes right now.",
        ) from exc
    return [
        ResumeListItem.model_validate(_resume_response_row(row))
        for row in result.data or []
    ]


@router.get("/{resume_id}", response_model=ResumeDetail)
def get_resume(
    resume_id: UUID,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> ResumeDetail:
    try:
        result = (
            get_admin_client()
            .table("resumes")
            .select(RESUME_DETAIL_COLUMNS)
            .eq("id", str(resume_id))
            .eq("user_id", user.id)
            .maybe_single()
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not load resume %s for user %s", resume_id, user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load this resume right now.",
        ) from exc

    if not result.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found.",
        )
    return ResumeDetail.model_validate(
        _resume_response_row(result.data, include_text=True)
    )
