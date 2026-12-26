from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

JobStatus = Literal["draft", "open", "paused", "closed"]


class JobCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=50000)

    @field_validator("title", "description")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("This field must contain non-whitespace text.")
        return value


class JobUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, min_length=1, max_length=50000)
    required_skills: list[str] | None = None

    @field_validator("title", "description")
    @classmethod
    def reject_blank_text(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("This field must contain non-whitespace text.")
        return value.strip() if value is not None else value

    @field_validator("required_skills")
    @classmethod
    def normalize_required_skills(
        cls, value: list[str] | None
    ) -> list[str] | None:
        if value is None:
            return value
        return [skill.strip() for skill in value if skill.strip()]

    @model_validator(mode="after")
    def require_a_change(self) -> "JobUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one job field must be provided.")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Job fields cannot be null.")
        return self


class JobResponse(BaseModel):
    id: UUID
    recruiter_id: UUID
    title: str
    description: str
    required_skills: list[str]
    status: JobStatus
    created_at: datetime
    updated_at: datetime


class JobListItem(BaseModel):
    id: UUID
    title: str
    description: str
    required_skills: list[str]
    created_at: datetime
    recruiter_id: UUID
