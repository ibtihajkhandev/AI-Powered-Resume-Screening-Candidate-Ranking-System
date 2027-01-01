import gc
import logging
import re
import shutil
import tempfile
from pathlib import Path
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
    NoExtractableTextError,
    SpacyModelUnavailableError,
    extract_pdf_text,
    extract_resume_fields,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/resumes", tags=["resumes"])
MAX_RESUMES_PER_UPLOAD = 1
MAX_PDF_SIZE_BYTES = 5 * 1024 * 1024
UPLOAD_CHUNK_SIZE = 64 * 1024
RESUME_LIST_COLUMNS = (
    "id,file_path,candidate_name,email,phone,skills,experience,education,created_at"
)
RESUME_DETAIL_COLUMNS = f"{RESUME_LIST_COLUMNS},extracted_text"


class _LimitedUploadReader:
    def __init__(self, source, filename: str) -> None:
        self.source = source
        self.filename = filename
        self.bytes_read = 0

    def read(self, size: int = -1) -> bytes:
        remaining_with_overflow_byte = MAX_PDF_SIZE_BYTES + 1 - self.bytes_read
        chunk_size = min(
            size if size > 0 else UPLOAD_CHUNK_SIZE,
            UPLOAD_CHUNK_SIZE,
            remaining_with_overflow_byte,
        )
        chunk = self.source.read(chunk_size)
        self.bytes_read += len(chunk)
        if self.bytes_read > MAX_PDF_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"{self.filename} exceeds the 5 MB per-file limit.",
            )
        return chunk


def _stream_upload_to_temp(upload: UploadFile, filename: str) -> str:
    temporary_file = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    temporary_path = temporary_file.name
    try:
        with temporary_file:
            shutil.copyfileobj(
                _LimitedUploadReader(upload.file, filename),
                temporary_file,
                length=UPLOAD_CHUNK_SIZE,
            )
    except Exception:
        Path(temporary_path).unlink(missing_ok=True)
        raise
    return temporary_path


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
            detail=f"Upload no more than {MAX_RESUMES_PER_UPLOAD} PDF at a time.",
        )

    created_resumes: list[ResumeListItem] = []
    for upload in files:
        filename = upload.filename or "resume.pdf"
        temporary_path: str | None = None
        storage_path: str | None = None
        raw_text: str | None = None
        extracted: dict[str, object] | None = None
        row: dict[str, object] | None = None
        result = None
        try:
            if not filename.lower().endswith(".pdf"):
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail=f"{filename} is not a PDF file.",
                )

            temporary_path = _stream_upload_to_temp(upload, filename)
            with open(temporary_path, "rb") as pdf_file:
                if b"%PDF-" not in pdf_file.read(1024):
                    raise HTTPException(
                        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                        detail=f"{filename} is not a valid PDF file.",
                    )

            try:
                raw_text = extract_pdf_text(temporary_path)
            except NoExtractableTextError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"{filename} has no extractable text. Scanned PDFs are not supported; OCR is unavailable.",
                ) from exc
            except (PdfReadError, ValueError) as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Could not extract text from {filename}. The PDF may be invalid or encrypted.",
                ) from exc

            try:
                extracted = extract_resume_fields(raw_text)
            except SpacyModelUnavailableError as exc:
                logger.exception("spaCy model is unavailable")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=str(exc),
                ) from exc

            safe_filename = _safe_filename(filename)
            target_storage_path = f"{user.id}/{uuid4().hex}__{safe_filename}"
            client = get_admin_client()
            try:
                client.storage.from_("resumes").upload(
                    target_storage_path,
                    Path(temporary_path),
                    {"content-type": "application/pdf", "upsert": "false"},
                )
            except (StorageException, httpx.HTTPError) as exc:
                logger.exception("Could not store uploaded resume for user %s", user.id)
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Could not store the resume file in Supabase Storage.",
                ) from exc
            storage_path = target_storage_path

            row = {
                "user_id": user.id,
                "file_path": storage_path,
                "candidate_name": extracted["name"],
                "email": extracted["email"],
                "phone": extracted["phone"],
                "skills": extracted["skills"],
                "experience": extracted["experience"],
                "education": extracted["education"],
                "extracted_text": raw_text,
            }
            try:
                result = client.table("resumes").insert([row]).execute()
            except (APIError, httpx.HTTPError) as exc:
                _remove_storage_objects([storage_path])
                storage_path = None
                logger.exception("Could not save resume record for user %s", user.id)
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="The file was uploaded, but its extracted data could not be saved.",
                ) from exc

            if not result.data:
                _remove_storage_objects([storage_path])
                storage_path = None
                logger.error("Supabase returned no resume row for user %s", user.id)
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="The resume record was not returned after saving.",
                )
            created_resumes.append(
                ResumeListItem.model_validate(_resume_response_row(result.data[0]))
            )
        except HTTPException:
            if storage_path:
                _remove_storage_objects([storage_path])
            raise
        finally:
            if temporary_path:
                Path(temporary_path).unlink(missing_ok=True)
            upload.file.close()
            del raw_text, extracted, row, result
            gc.collect()
    return created_resumes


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
