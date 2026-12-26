import logging
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from postgrest.exceptions import APIError

from app.core.security import AuthenticatedUser, get_current_user, require_recruiter
from app.core.supabase import get_admin_client
from app.schemas.job import JobCreate, JobListItem, JobResponse, JobUpdate
from app.services.ranking_service import analyze_job_description

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/jobs", tags=["jobs"])
JOB_COLUMNS = (
    "id,recruiter_id,title,description,required_skills,status,created_at,updated_at"
)
JOB_LIST_COLUMNS = "id,title,description,required_skills,created_at,recruiter_id"


@router.post(
    "",
    response_model=JobResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_job(
    payload: JobCreate,
    user: Annotated[AuthenticatedUser, Depends(require_recruiter)],
) -> JobResponse:
    job_info = analyze_job_description(payload.description)
    try:
        result = (
            get_admin_client()
            .table("jobs")
            .insert(
                {
                    "recruiter_id": user.id,
                    "title": payload.title.strip(),
                    "description": payload.description,
                    "required_skills": job_info["required_skills"],
                }
            )
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not create job for recruiter %s", user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not create this job right now.",
        ) from exc

    if not result.data:
        logger.error("Supabase returned no job after insert for recruiter %s", user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The job was not returned after saving.",
        )
    return JobResponse.model_validate(result.data[0])


@router.get("", response_model=list[JobListItem])
def list_jobs(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> list[JobListItem]:
    try:
        query = get_admin_client().table("jobs").select(JOB_LIST_COLUMNS)
        if user.role == "recruiter":
            query = query.eq("recruiter_id", user.id)
        result = query.order("created_at", desc=True).execute()
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not list jobs for user %s", user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load jobs right now.",
        ) from exc
    return [JobListItem.model_validate(row) for row in result.data or []]


@router.get("/{job_id}", response_model=JobResponse)
def get_job(
    job_id: UUID,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> JobResponse:
    try:
        query = (
            get_admin_client()
            .table("jobs")
            .select(JOB_COLUMNS)
            .eq("id", str(job_id))
        )
        if user.role == "recruiter":
            query = query.eq("recruiter_id", user.id)
        result = query.maybe_single().execute()
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not load job %s for user %s", job_id, user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load this job right now.",
        ) from exc

    if not result.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found.",
        )
    return JobResponse.model_validate(result.data)


def _require_job_owner(client, job_id: UUID, user_id: str) -> None:
    result = (
        client.table("jobs")
        .select("id,recruiter_id")
        .eq("id", str(job_id))
        .maybe_single()
        .execute()
    )
    if not result.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found.",
        )
    if result.data["recruiter_id"] != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only manage your own jobs.",
        )


@router.patch("/{job_id}", response_model=JobResponse)
def update_job(
    job_id: UUID,
    payload: JobUpdate,
    user: Annotated[AuthenticatedUser, Depends(require_recruiter)],
) -> JobResponse:
    client = get_admin_client()
    try:
        _require_job_owner(client, job_id, user.id)
        client.table("jobs").update(payload.model_dump(exclude_unset=True)).eq(
            "id", str(job_id)
        ).eq("recruiter_id", user.id).execute()
        result = (
            client.table("jobs")
            .select(JOB_COLUMNS)
            .eq("id", str(job_id))
            .eq("recruiter_id", user.id)
            .maybe_single()
            .execute()
        )
    except HTTPException:
        raise
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not update job %s for recruiter %s", job_id, user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not update this job right now.",
        ) from exc

    if not result.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found.",
        )
    return JobResponse.model_validate(result.data)


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(
    job_id: UUID,
    user: Annotated[AuthenticatedUser, Depends(require_recruiter)],
) -> None:
    client = get_admin_client()
    try:
        _require_job_owner(client, job_id, user.id)
        client.table("analyses").delete().eq("job_id", str(job_id)).execute()
        client.table("interview_sessions").update({"job_id": None}).eq(
            "job_id", str(job_id)
        ).execute()
        client.table("jobs").delete().eq("id", str(job_id)).eq(
            "recruiter_id", user.id
        ).execute()
    except HTTPException:
        raise
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not delete job %s for recruiter %s", job_id, user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not delete this job and its related records right now.",
        ) from exc
