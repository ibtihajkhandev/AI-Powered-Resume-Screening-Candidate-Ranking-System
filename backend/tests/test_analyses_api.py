from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.api.routes import analyses
from app.core.security import AuthenticatedUser, require_recruiter
from app.schemas.analysis import AnalysisRunRequest

RECRUITER_ID = "349e8400-e29b-41d4-a716-446655440000"
JOB_ID = UUID("349e8400-e29b-41d4-a716-446655440001")
RESUME_ID = UUID("349e8400-e29b-41d4-a716-446655440002")


class FakeQuery:
    def __init__(self, client: "FakeAdminClient", table: str) -> None:
        self.client = client
        self.table_name = table
        self.filters: list[tuple[str, object]] = []
        self.resume_ids: list[str] = []
        self.rows: list[dict[str, object]] | None = None

    def select(self, _columns: str) -> "FakeQuery":
        return self

    def eq(self, column: str, value: object) -> "FakeQuery":
        self.filters.append((column, value))
        return self

    def in_(self, column: str, values: list[str]) -> "FakeQuery":
        assert column == "id"
        self.resume_ids = values
        return self

    def maybe_single(self) -> "FakeQuery":
        return self

    def upsert(
        self,
        rows: list[dict[str, object]],
        on_conflict: str,
    ) -> "FakeQuery":
        assert on_conflict == "job_id,resume_id"
        self.client.saved_rows = rows
        return self

    def execute(self) -> SimpleNamespace:
        if self.table_name == "jobs":
            return SimpleNamespace(data=self.client.job)
        if self.table_name == "resumes":
            return SimpleNamespace(data=self.client.resumes)
        return SimpleNamespace(data=self.rows or [])


class FakeAdminClient:
    def __init__(self) -> None:
        self.job = {
            "id": str(JOB_ID),
            "recruiter_id": RECRUITER_ID,
            "description": "Python and SQL",
            "required_skills": ["python", "sql"],
        }
        self.resumes = [
            {
                "id": str(RESUME_ID),
                "candidate_name": "Ada Lovelace",
                "skills": ["python"],
                "extracted_text": "Python engineer",
            }
        ]
        self.saved_rows: list[dict[str, object]] = []

    def table(self, name: str) -> FakeQuery:
        return FakeQuery(self, name)


def test_run_analysis_saves_normalized_scores_and_returns_sorted_results(
    monkeypatch,
) -> None:
    client = FakeAdminClient()
    monkeypatch.setattr(analyses, "get_admin_client", lambda: client)
    monkeypatch.setattr(
        analyses,
        "rank_resume",
        lambda **_kwargs: {
            "semantic_score": 80.0,
            "skill_score": 50.0,
            "final_score": 68.0,
            "skill_gaps": ["sql"],
        },
    )
    user = AuthenticatedUser(
        id=RECRUITER_ID,
        email="recruiter@example.com",
        role="recruiter",
    )

    result = analyses.run_analysis(
        AnalysisRunRequest(job_id=JOB_ID, resume_ids=[RESUME_ID]),
        user,
    )

    assert result[0].resume_name == "Ada Lovelace"
    assert result[0].semantic_score == 0.8
    assert result[0].skill_score == 0.5
    assert result[0].final_score == 0.68
    assert result[0].skill_gaps == ["sql"]
    assert client.saved_rows == [
        {
            "job_id": str(JOB_ID),
            "resume_id": str(RESUME_ID),
            "semantic_score": 0.8,
            "skill_score": 0.5,
            "final_score": 0.68,
            "skill_gaps": ["sql"],
        }
    ]


def test_recruiter_dependency_rejects_candidate() -> None:
    candidate = AuthenticatedUser(
        id=RECRUITER_ID,
        email="candidate@example.com",
        role="candidate",
    )

    with pytest.raises(HTTPException) as error:
        require_recruiter(candidate)

    assert error.value.status_code == 403
