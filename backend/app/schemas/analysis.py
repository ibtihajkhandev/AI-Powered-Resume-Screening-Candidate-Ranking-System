from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ResumeImprovementSuggestions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strengths: list[str]
    weaknesses: list[str]
    improvement_suggestions: list[str]
    missing_keywords: list[str]
    rewritten_bullet_points: list[str]


class AnalysisSuggestionsResponse(BaseModel):
    suggestions: ResumeImprovementSuggestions
    skill_gap_explanation: str


class AnalysisRunRequest(BaseModel):
    job_id: UUID
    resume_ids: list[UUID] = Field(min_length=1)


class AnalysisResult(BaseModel):
    id: UUID | None = None
    job_id: UUID
    resume_id: UUID
    resume_name: str
    semantic_score: float = Field(ge=0, le=1)
    skill_score: float = Field(ge=0, le=1)
    final_score: float = Field(ge=0, le=1)
    skill_gaps: list[str]


class AnalysisDetail(AnalysisResult):
    id: UUID
    suggestions: ResumeImprovementSuggestions | None = None
