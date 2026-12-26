import logging
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from postgrest.exceptions import APIError

from app.core.security import AuthenticatedUser, require_recruiter
from app.core.supabase import get_admin_client
from app.schemas.analysis import (
    AnalysisDetail,
    AnalysisResult,
    AnalysisRunRequest,
    AnalysisSuggestionsResponse,
    ResumeImprovementSuggestions,
)
from app.services.groq_service import (
    GroqServiceError,
    explain_skill_gaps,
    improve_resume,
)
from app.services.ranking_service import analyze_job_description, rank_resume

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/analyses", tags=["analyses"])
JOB_COLUMNS = "id,recruiter_id,title,description,required_skills"
ANALYSIS_COLUMNS = (
    "id,job_id,resume_id,semantic_score,skill_score,final_score,skill_gaps"
)
ANALYSIS_DETAIL_COLUMNS = f"{ANALYSIS_COLUMNS},suggestions"


def _get_recruiter_job(job_id: UUID, user_id: str) -> dict[str, object]:
    try:
        result = (
            get_admin_client()
            .table("jobs")
            .select(JOB_COLUMNS)
            .eq("id", str(job_id))
            .eq("recruiter_id", user_id)
            .maybe_single()
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not load job %s for recruiter %s", job_id, user_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load this job right now.",
        ) from exc

    if not result.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found.",
        )
    return result.data


def _get_analysis_context(
    analysis_id: UUID,
    user_id: str,
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    try:
        analysis_result = (
            get_admin_client()
            .table("analyses")
            .select(ANALYSIS_DETAIL_COLUMNS)
            .eq("id", str(analysis_id))
            .maybe_single()
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not load analysis %s", analysis_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load this analysis right now.",
        ) from exc

    analysis = analysis_result.data
    if not analysis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis not found.",
        )

    job = _get_recruiter_job(UUID(str(analysis["job_id"])), user_id)
    try:
        resume_result = (
            get_admin_client()
            .table("resumes")
            .select("id,candidate_name,skills,extracted_text")
            .eq("id", str(analysis["resume_id"]))
            .eq("user_id", user_id)
            .maybe_single()
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not load resume for analysis %s", analysis_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load the candidate resume right now.",
        ) from exc

    if not resume_result.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis not found.",
        )
    return analysis, job, resume_result.data


@router.get("/{analysis_id}", response_model=AnalysisDetail)
def get_analysis(
    analysis_id: UUID,
    user: Annotated[AuthenticatedUser, Depends(require_recruiter)],
) -> AnalysisDetail:
    analysis, _job, resume = _get_analysis_context(analysis_id, user.id)
    return AnalysisDetail.model_validate(
        {
            **analysis,
            "resume_name": resume["candidate_name"] or "Unknown",
        }
    )


@router.post(
    "/{analysis_id}/suggestions",
    response_model=AnalysisSuggestionsResponse,
)
def generate_analysis_suggestions(
    analysis_id: UUID,
    user: Annotated[AuthenticatedUser, Depends(require_recruiter)],
) -> AnalysisSuggestionsResponse:
    analysis, job, resume = _get_analysis_context(analysis_id, user.id)
    candidate_skills = list(resume.get("skills") or [])
    skill_gaps = list(analysis.get("skill_gaps") or [])

    try:
        suggestions = improve_resume(
            resume_text=str(resume.get("extracted_text") or ""),
            candidate_skills=candidate_skills,
            skill_gaps=skill_gaps,
        )
        explanation = explain_skill_gaps(
            candidate_name=str(resume.get("candidate_name") or "The candidate"),
            candidate_skills=candidate_skills,
            required_skills=list(job.get("required_skills") or []),
            gaps=skill_gaps,
        )
    except GroqServiceError as exc:
        logger.exception("AI analysis failed for analysis %s", analysis_id)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI analysis is temporarily unavailable. Please try again.",
        ) from exc

    try:
        update_result = (
            get_admin_client()
            .table("analyses")
            .update({"suggestions": suggestions})
            .eq("id", str(analysis_id))
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not save AI suggestions for analysis %s", analysis_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI suggestions were generated but could not be saved.",
        ) from exc

    if not update_result.data:
        logger.error("No analysis row was updated for %s", analysis_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="AI suggestions were generated but could not be saved.",
        )

    return AnalysisSuggestionsResponse(
        suggestions=ResumeImprovementSuggestions.model_validate(suggestions),
        skill_gap_explanation=explanation,
    )


@router.post("/run", response_model=list[AnalysisResult])
def run_analysis(
    payload: AnalysisRunRequest,
    user: Annotated[AuthenticatedUser, Depends(require_recruiter)],
) -> list[AnalysisResult]:
    job = _get_recruiter_job(payload.job_id, user.id)
    resume_ids = list(dict.fromkeys(payload.resume_ids))
    if not resume_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Select at least one resume to analyze.",
        )

    try:
        result = (
            get_admin_client()
            .table("resumes")
            .select("id,candidate_name,skills,extracted_text")
            .eq("user_id", user.id)
            .in_("id", [str(resume_id) for resume_id in resume_ids])
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not load selected resumes for recruiter %s", user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load the selected resumes right now.",
        ) from exc

    resumes = result.data or []
    resumes_by_id = {str(resume["id"]): resume for resume in resumes}
    if len(resumes_by_id) != len(resume_ids):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or more resumes were not found or are not accessible.",
        )

    jd_text = str(job["description"])
    jd_analysis = analyze_job_description(jd_text)
    required_skills = jd_analysis["required_skills"]
    ranking_results: list[AnalysisResult] = []
    rows_to_save: list[dict[str, object]] = []

    for resume_id in resume_ids:
        resume = resumes_by_id[str(resume_id)]
        try:
            ranking = rank_resume(
                candidate_text=str(resume["extracted_text"] or ""),
                candidate_skills=list(resume["skills"]),
                jd_text=jd_text,
                jd_skills=required_skills,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Could not rank resume "
                    f"'{resume['candidate_name'] or 'Unknown'}': {exc}"
                ),
            ) from exc

        result_data: dict[str, object] = {
            "job_id": payload.job_id,
            "resume_id": resume_id,
            "resume_name": str(resume["candidate_name"] or "Unknown"),
            "semantic_score": ranking["semantic_score"] / 100,
            "skill_score": ranking["skill_score"] / 100,
            "final_score": ranking["final_score"] / 100,
            "skill_gaps": ranking["skill_gaps"],
        }
        ranking_results.append(AnalysisResult.model_validate(result_data))
        rows_to_save.append(
            {
                "job_id": str(payload.job_id),
                "resume_id": str(resume_id),
                "semantic_score": result_data["semantic_score"],
                "skill_score": result_data["skill_score"],
                "final_score": result_data["final_score"],
                "skill_gaps": result_data["skill_gaps"],
            }
        )

    try:
        (
            get_admin_client()
            .table("analyses")
            .upsert(rows_to_save, on_conflict="job_id,resume_id")
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        logger.exception(
            "Could not save analyses for job %s by recruiter %s",
            payload.job_id,
            user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The rankings were calculated but could not be saved.",
        ) from exc

    return sorted(ranking_results, key=lambda item: item.final_score, reverse=True)


@router.get("/job/{job_id}", response_model=list[AnalysisResult])
def list_job_analyses(
    job_id: UUID,
    user: Annotated[AuthenticatedUser, Depends(require_recruiter)],
) -> list[AnalysisResult]:
    _get_recruiter_job(job_id, user.id)
    try:
        result = (
            get_admin_client()
            .table("analyses")
            .select(ANALYSIS_COLUMNS)
            .eq("job_id", str(job_id))
            .order("final_score", desc=True)
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not list analyses for job %s", job_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load rankings right now.",
        ) from exc

    rows = result.data or []
    if not rows:
        return []

    resume_ids = list({str(row["resume_id"]) for row in rows})
    try:
        resumes_result = (
            get_admin_client()
            .table("resumes")
            .select("id,candidate_name")
            .in_("id", resume_ids)
            .eq("user_id", user.id)
            .execute()
        )
    except (APIError, httpx.HTTPError) as exc:
        logger.exception("Could not load candidate names for job %s", job_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load candidate names right now.",
        ) from exc

    resume_names = {
        str(resume["id"]): str(resume["candidate_name"] or "Unknown")
        for resume in resumes_result.data or []
    }
    if len(resume_names) != len(resume_ids):
        logger.error("An analysis for job %s refers to a missing resume", job_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="A saved analysis refers to a missing resume.",
        )

    results = [
        AnalysisResult.model_validate(
            {
                **row,
                "resume_name": resume_names[str(row["resume_id"])],
            }
        )
        for row in rows
    ]
    return sorted(results, key=lambda item: item.final_score, reverse=True)
