from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class ResumeListItem(BaseModel):
    id: UUID
    original_filename: str
    name: str
    email: str | None
    phone: str | None
    skills: list[str]
    experience: str
    education: list[str]
    created_at: datetime


class ResumeDetail(ResumeListItem):
    raw_text: str
