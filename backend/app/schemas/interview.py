from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

InterviewAnswerText = Annotated[str, Field(min_length=10, max_length=2000)]


class ManualInterviewJob(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    required_skills: list[str] = Field(default_factory=list)

    @field_validator("title", "description")
    @classmethod
    def require_non_whitespace(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be blank.")
        return value

    @field_validator("required_skills")
    @classmethod
    def normalize_skills(cls, skills: list[str]) -> list[str]:
        return [skill.strip() for skill in skills if skill.strip()]


class InterviewStartRequest(BaseModel):
    job_id: UUID | None = None
    resume_id: UUID
    manual_job: ManualInterviewJob | None = None


class InterviewStartResponse(BaseModel):
    session_id: UUID
    questions: list[str]


class InterviewSubmitRequest(BaseModel):
    answers: list[InterviewAnswerText] = Field(min_length=8, max_length=8)


class PerQuestionFeedback(BaseModel):
    question: str
    answer: str
    score: int = Field(ge=1, le=10)
    feedback: str
    model_answer: str


class OverallFeedback(BaseModel):
    overall_score: float = Field(ge=0, le=10)
    summary: str
    strengths: list[str]
    weaknesses: list[str]


class InterviewFeedbackResponse(BaseModel):
    per_question: list[PerQuestionFeedback] = Field(min_length=8, max_length=8)
    overall: OverallFeedback


class InterviewSessionSummary(BaseModel):
    id: UUID
    job_id: UUID | None
    job_title: str
    created_at: datetime
    has_feedback: bool


class InterviewSessionResponse(BaseModel):
    id: UUID
    job_id: UUID | None
    job_title: str
    questions: list[str]
    answers: list[str] | None
    feedback: InterviewFeedbackResponse | None
    created_at: datetime
