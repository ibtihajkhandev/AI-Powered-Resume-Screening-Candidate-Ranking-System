import logging
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from postgrest.exceptions import APIError

from app.core.security import AuthenticatedUser, get_current_user, require_candidate
from app.core.supabase import get_admin_client
from app.schemas.interview import (
    InterviewFeedbackResponse,
    InterviewSessionResponse,
    InterviewSessionSummary,
    InterviewStartRequest,
    InterviewStartResponse,
    InterviewSubmitRequest,
)
from app.services.interview_service import (
    InterviewServiceError,
    evaluate_answers,
    generate_questions,
)

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/interview",
    tags=["interview"],
    dependencies=[Depends(require_candidate)],
)
SESSION_COLUMNS = (
    "id,user_id,job_id,job_title,manual_job,questions,answers,feedback,created_at"
)


def _session_row(session_id: UUID, user_id: str) -> dict[str, object]:
    try:
        result = (
            get_admin_client()
            .table("interview_sessions")
            .select(SESSION_COLUMNS)
            .eq("id", str(session_id))
            .maybe_single()
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not load interview session %s", session_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load this interview right now.",
        ) from exc

    session = result.data
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Interview session not found.",
        )
    if str(session["user_id"]) != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot access another user's interview.",
        )
    return session


def _feedback_response(value: object) -> InterviewFeedbackResponse | None:
    if value is None:
        return None
    try:
        return InterviewFeedbackResponse.model_validate(value)
    except (TypeError, ValueError) as exc:
        logger.exception("Stored interview feedback has an invalid shape")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Saved interview feedback is invalid.",
        ) from exc


def _manual_job(session: dict[str, object]) -> dict[str, object] | None:
    value = session.get("manual_job")
    return value if isinstance(value, dict) else None


def _session_job_title(
    session: dict[str, object],
    job_titles: dict[str, str] | None = None,
) -> str:
    title = session.get("job_title")
    if isinstance(title, str) and title.strip():
        return title
    manual_job = _manual_job(session)
    if manual_job:
        manual_title = manual_job.get("title")
        if isinstance(manual_title, str) and manual_title.strip():
            return manual_title
    job_id = session.get("job_id")
    if job_id is not None and job_titles:
        return job_titles.get(str(job_id), "Interview practice")
    return "Interview practice"


@router.post(
    "/start",
    response_model=InterviewStartResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_interview(
    payload: InterviewStartRequest,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> InterviewStartResponse:
    if (payload.job_id is None) == (payload.manual_job is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide exactly one of job_id or manual_job.",
        )

    try:
        resume_result = (
            get_admin_client()
            .table("resumes")
            .select("id,user_id,candidate_name,extracted_text")
            .eq("id", str(payload.resume_id))
            .maybe_single()
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        logger.exception(
            "Could not load resume %s for interview start",
            payload.resume_id,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load this resume right now.",
        ) from exc

    resume = resume_result.data
    if not resume:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found.",
        )
    if str(resume["user_id"]) != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only practice with resumes in your account.",
        )

    job: dict[str, object] | None = None
    if payload.job_id is not None:
        try:
            job_result = (
                get_admin_client()
                .table("jobs")
                .select("id,title,description,required_skills")
                .eq("id", str(payload.job_id))
                .maybe_single()
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Could not load job %s for interview start", payload.job_id)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Could not load this job right now.",
            ) from exc

        job = job_result.data
        if not job:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Job not found.",
            )
    if job is not None:
        job_title = str(job["title"])
        job_description = str(job["description"])
        required_skills = list(job.get("required_skills") or [])
        manual_job_value = None
        stored_job_id = str(payload.job_id)
    else:
        assert payload.manual_job is not None
        job_title = payload.manual_job.title
        job_description = payload.manual_job.description
        required_skills = payload.manual_job.required_skills
        manual_job_value = payload.manual_job.model_dump(mode="json")
        stored_job_id = None

    try:
        questions = generate_questions(
            job_title=job_title,
            job_description=job_description,
            required_skills=required_skills,
            resume_text=str(resume.get("extracted_text") or ""),
            candidate_name=str(resume.get("candidate_name") or "Candidate"),
        )
    except InterviewServiceError as exc:
        logger.exception("Could not generate interview questions")
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc

    try:
        insert_result = (
            get_admin_client()
            .table("interview_sessions")
            .insert(
                {
                    "user_id": user.id,
                    "job_id": stored_job_id,
                    "job_title": job_title,
                    "manual_job": manual_job_value,
                    "questions": questions,
                }
            )
            .execute()
        )
    except APIError as exc:
        logger.exception("Could not save interview session for user %s", user.id)
        code = getattr(exc, "code", None)
        if code in {"PGRST204", "42703", "23502"}:
            detail = (
                "The interview_sessions table needs the job_title and manual_job "
                "columns, and job_id must allow NULL. Apply the interview SQL "
                "update in Supabase, then retry."
            )
        else:
            detail = "Could not save this interview session. Please try again."
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=detail,
        ) from exc
    except httpx.HTTPError as exc:
        logger.exception("Could not save interview session for user %s", user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not reach the database to save this interview.",
        ) from exc

    rows = insert_result.data or []
    session = rows[0] if isinstance(rows, list) and rows else rows
    if not isinstance(session, dict) or not session.get("id"):
        logger.error("Supabase returned no interview session after insert")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The interview session was not returned after saving.",
        )
    return InterviewStartResponse(session_id=session["id"], questions=questions)


@router.post(
    "/{session_id}/submit",
    response_model=InterviewFeedbackResponse,
)
def submit_interview(
    session_id: UUID,
    payload: InterviewSubmitRequest,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> InterviewFeedbackResponse:
    session = _session_row(session_id, user.id)
    questions = session.get("questions")
    if not isinstance(questions, list):
        logger.error("Interview session %s has invalid questions", session_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Saved interview questions are invalid.",
        )
    if len(payload.answers) != len(questions):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"This interview has {len(questions)} questions; submit exactly "
                f"{len(questions)} answers."
            ),
        )

    manual_job = _manual_job(session)
    job_id = session.get("job_id")
    if job_id is None:
        if not manual_job:
            logger.error("Manual interview session %s has no stored job details", session_id)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Saved interview job details are invalid.",
            )
        job_title_value = session.get("job_title") or manual_job.get("title")
        job_description_value = manual_job.get("description")
        if not isinstance(job_title_value, str) or not isinstance(
            job_description_value, str
        ):
            logger.error("Manual interview session %s has invalid job details", session_id)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Saved interview job details are invalid.",
            )
        job_title = job_title_value
        job_description = job_description_value
    else:
        try:
            job_result = (
                get_admin_client()
                .table("jobs")
                .select("title,description")
                .eq("id", str(job_id))
                .maybe_single()
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Could not load job for interview %s", session_id)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Could not load this job right now.",
            ) from exc

        if not job_result.data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="The job for this interview no longer exists.",
            )
        job_title = str(job_result.data["title"])
        job_description = str(job_result.data["description"])

    try:
        feedback = evaluate_answers(
            job_title=job_title,
            job_description=job_description,
            questions=questions,
            answers=payload.answers,
        )
        validated_feedback = InterviewFeedbackResponse.model_validate(feedback)
    except InterviewServiceError as exc:
        logger.exception("Could not evaluate interview %s", session_id)
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc
    except (TypeError, ValueError) as exc:
        logger.exception("Interview evaluation returned invalid feedback")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Interview feedback could not be validated. Please try again.",
        ) from exc

    try:
        (
            get_admin_client()
            .table("interview_sessions")
            .update(
                {
                    "answers": payload.answers,
                    "feedback": validated_feedback.model_dump(mode="json"),
                }
            )
            .eq("id", str(session_id))
            .eq("user_id", user.id)
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not save feedback for interview %s", session_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Interview feedback was evaluated but could not be saved.",
        ) from exc

    return validated_feedback


@router.get("", response_model=list[InterviewSessionSummary])
def list_interviews(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> list[InterviewSessionSummary]:
    try:
        sessions_result = (
            get_admin_client()
            .table("interview_sessions")
            .select("id,job_id,job_title,manual_job,feedback,created_at")
            .eq("user_id", user.id)
            .order("created_at", desc=True)
            .execute()
        )
    except APIError as exc:
        logger.exception("Could not list interviews for user %s", user.id)
        if getattr(exc, "code", None) in {"PGRST204", "42703", "23502"}:
            detail = (
                "The interview_sessions table is missing required practice fields. "
                "Run supabase/interview_practice_fix.sql in the Supabase SQL Editor."
            )
        else:
            detail = "Could not load interview history right now."
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=detail,
        ) from exc
    except httpx.HTTPError as exc:
        logger.exception("Could not list interviews for user %s", user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load interview history right now.",
        ) from exc

    sessions = sessions_result.data or []
    if not sessions:
        return []

    job_ids = sorted(
        {
            str(session["job_id"])
            for session in sessions
            if session.get("job_id") is not None
        }
    )
    job_titles: dict[str, str] = {}
    if job_ids:
        try:
            jobs_result = (
                get_admin_client()
                .table("jobs")
                .select("id,title")
                .in_("id", job_ids)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Could not load job titles for interview history")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Could not load interview job titles right now.",
            ) from exc
        job_titles = {
            str(job["id"]): str(job["title"])
            for job in jobs_result.data or []
        }

    return [
        InterviewSessionSummary(
            id=session["id"],
            job_id=session.get("job_id"),
            job_title=_session_job_title(session, job_titles),
            created_at=session["created_at"],
            has_feedback=session.get("feedback") is not None,
        )
        for session in sessions
    ]


@router.get(
    "/{session_id}",
    response_model=InterviewSessionResponse,
)
def get_interview(
    session_id: UUID,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> InterviewSessionResponse:
    session = _session_row(session_id, user.id)
    return InterviewSessionResponse(
        id=session["id"],
        job_id=session.get("job_id"),
        job_title=_session_job_title(session),
        questions=session["questions"],
        answers=session.get("answers"),
        feedback=_feedback_response(session.get("feedback")),
        created_at=session["created_at"],
    )
