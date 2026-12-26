from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import jobs
from app.core.security import AuthenticatedUser, get_current_user


class FakeJobsQuery:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self.rows = rows
        self.filters: list[tuple[str, object]] = []
        self.desc = False
        self.columns: list[str] = []
        self.update_values: dict[str, object] | None = None
        self.delete_rows = False
        self.single = False

    def select(self, _columns: str) -> "FakeJobsQuery":
        self.columns = _columns.split(",")
        return self

    def update(self, values: dict[str, object]) -> "FakeJobsQuery":
        self.update_values = values
        return self

    def delete(self) -> "FakeJobsQuery":
        self.delete_rows = True
        return self

    def maybe_single(self) -> "FakeJobsQuery":
        self.single = True
        return self

    def eq(self, column: str, value: object) -> "FakeJobsQuery":
        self.filters.append((column, value))
        return self

    def order(self, _column: str, desc: bool) -> "FakeJobsQuery":
        self.desc = desc
        return self

    def execute(self) -> SimpleNamespace:
        rows = [
            row
            for row in self.rows
            if all(row.get(column) == value for column, value in self.filters)
        ]
        if self.update_values is not None:
            for row in rows:
                row.update(self.update_values)
        if self.delete_rows:
            for row in rows:
                self.rows.remove(row)
        if self.desc:
            rows = list(reversed(rows))
        data = [
            {column: row[column] for column in self.columns if column in row}
            for row in rows
        ]
        return SimpleNamespace(data=(data[0] if data else None) if self.single else data)


class FakeAdminClient:
    def __init__(
        self,
        rows: list[dict[str, object]],
        analyses: list[dict[str, object]] | None = None,
        interview_sessions: list[dict[str, object]] | None = None,
    ) -> None:
        self.tables = {
            "jobs": rows,
            "analyses": analyses or [],
            "interview_sessions": interview_sessions or [],
        }

    def table(self, name: str) -> FakeJobsQuery:
        assert name in self.tables
        return FakeJobsQuery(self.tables[name])


def test_candidate_jobs_endpoint_returns_jobs_from_all_recruiters(monkeypatch) -> None:
    now = datetime.now(timezone.utc).isoformat()
    rows = [
        {
            "id": "349e8400-e29b-41d4-a716-446655440001",
            "recruiter_id": "349e8400-e29b-41d4-a716-446655440010",
            "title": "Open role",
            "description": "Open job description.",
            "required_skills": ["Python"],
            "created_at": now,
        },
        {
            "id": "349e8400-e29b-41d4-a716-446655440002",
            "recruiter_id": "349e8400-e29b-41d4-a716-446655440020",
            "title": "Another open role",
            "description": "Another job description.",
            "required_skills": ["SQL"],
            "created_at": now,
        },
        {
            "id": "349e8400-e29b-41d4-a716-446655440003",
            "recruiter_id": "349e8400-e29b-41d4-a716-446655440020",
            "title": "Draft role",
            "description": "Draft job description.",
            "required_skills": [],
            "created_at": now,
        },
    ]
    monkeypatch.setattr(jobs, "get_admin_client", lambda: FakeAdminClient(rows))
    user = AuthenticatedUser(
        id="349e8400-e29b-41d4-a716-446655440099",
        email="candidate@example.com",
        role="candidate",
    )
    app = FastAPI()
    app.include_router(jobs.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: user

    with TestClient(app) as client:
        response = client.get("/api/v1/jobs")

    assert response.status_code == 200
    assert {job["id"] for job in response.json()} == {
        "349e8400-e29b-41d4-a716-446655440001",
        "349e8400-e29b-41d4-a716-446655440002",
        "349e8400-e29b-41d4-a716-446655440003",
    }
    assert set(response.json()[0]) == {
        "id",
        "title",
        "description",
        "required_skills",
        "created_at",
        "recruiter_id",
    }


def test_recruiter_jobs_endpoint_returns_only_own_jobs(monkeypatch) -> None:
    now = datetime.now(timezone.utc).isoformat()
    rows = [
        {
            "id": "349e8400-e29b-41d4-a716-446655440001",
            "recruiter_id": "349e8400-e29b-41d4-a716-446655440010",
            "title": "Other recruiter job",
            "description": "Other recruiter description.",
            "required_skills": [],
            "created_at": now,
        },
        {
            "id": "349e8400-e29b-41d4-a716-446655440002",
            "recruiter_id": "349e8400-e29b-41d4-a716-446655440020",
            "title": "Own job",
            "description": "Own job description.",
            "required_skills": ["Python"],
            "created_at": now,
        },
    ]
    monkeypatch.setattr(jobs, "get_admin_client", lambda: FakeAdminClient(rows))
    user = AuthenticatedUser(
        id="349e8400-e29b-41d4-a716-446655440020",
        email="recruiter@example.com",
        role="recruiter",
    )
    app = FastAPI()
    app.include_router(jobs.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: user

    with TestClient(app) as client:
        response = client.get("/api/v1/jobs")

    assert response.status_code == 200
    assert [job["title"] for job in response.json()] == ["Own job"]


def make_recruiter_client(monkeypatch, rows, **tables):
    monkeypatch.setattr(
        jobs, "get_admin_client", lambda: FakeAdminClient(rows, **tables)
    )
    user = AuthenticatedUser(
        id="349e8400-e29b-41d4-a716-446655440020",
        email="recruiter@example.com",
        role="recruiter",
    )
    app = FastAPI()
    app.include_router(jobs.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


def test_recruiter_can_update_owned_job(monkeypatch) -> None:
    job_id = "349e8400-e29b-41d4-a716-446655440002"
    row = {
        "id": job_id,
        "recruiter_id": "349e8400-e29b-41d4-a716-446655440020",
        "title": "Original title",
        "description": "Original description",
        "required_skills": ["Python"],
        "status": "open",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    with make_recruiter_client(monkeypatch, [row]) as client:
        response = client.patch(
            f"/api/v1/jobs/{job_id}",
            json={"title": "Updated title", "required_skills": ["SQL", " Python "]},
        )

    assert response.status_code == 200
    assert response.json()["title"] == "Updated title"
    assert response.json()["required_skills"] == ["SQL", "Python"]


def test_recruiter_cannot_update_another_recruiters_job(monkeypatch) -> None:
    job_id = "349e8400-e29b-41d4-a716-446655440002"
    row = {
        "id": job_id,
        "recruiter_id": "349e8400-e29b-41d4-a716-446655440010",
        "title": "Other job",
        "description": "Other description",
        "required_skills": [],
        "status": "open",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    with make_recruiter_client(monkeypatch, [row]) as client:
        response = client.patch(f"/api/v1/jobs/{job_id}", json={"title": "Changed"})

    assert response.status_code == 403


def test_job_update_rejects_empty_patch_and_blank_fields(monkeypatch) -> None:
    job_id = "349e8400-e29b-41d4-a716-446655440002"
    with make_recruiter_client(monkeypatch, []) as client:
        empty_response = client.patch(f"/api/v1/jobs/{job_id}", json={})
        blank_response = client.patch(
            f"/api/v1/jobs/{job_id}", json={"title": "   "}
        )

    assert empty_response.status_code == 422
    assert blank_response.status_code == 422


def test_recruiter_cannot_delete_another_recruiters_job(monkeypatch) -> None:
    job_id = "349e8400-e29b-41d4-a716-446655440002"
    row = {
        "id": job_id,
        "recruiter_id": "349e8400-e29b-41d4-a716-446655440010",
        "title": "Other job",
        "description": "Other description",
        "required_skills": [],
        "status": "open",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    with make_recruiter_client(monkeypatch, [row]) as client:
        response = client.delete(f"/api/v1/jobs/{job_id}")

    assert response.status_code == 403


def test_delete_job_removes_analyses_and_unlinks_interviews(monkeypatch) -> None:
    job_id = "349e8400-e29b-41d4-a716-446655440002"
    row = {
        "id": job_id,
        "recruiter_id": "349e8400-e29b-41d4-a716-446655440020",
        "title": "Owned job",
        "description": "Owned description",
        "required_skills": [],
        "status": "open",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    analysis = {"id": "analysis-1", "job_id": job_id}
    other_analysis = {"id": "analysis-2", "job_id": "other-job"}
    interview = {"id": "interview-1", "job_id": job_id}
    client_app = FakeAdminClient([row], [analysis, other_analysis], [interview])
    monkeypatch.setattr(jobs, "get_admin_client", lambda: client_app)
    user = AuthenticatedUser(
        id="349e8400-e29b-41d4-a716-446655440020",
        email="recruiter@example.com",
        role="recruiter",
    )
    app = FastAPI()
    app.include_router(jobs.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: user

    with TestClient(app) as client:
        response = client.delete(f"/api/v1/jobs/{job_id}")

    assert response.status_code == 204
    assert client_app.tables["jobs"] == []
    assert client_app.tables["analyses"] == [other_analysis]
    assert client_app.tables["interview_sessions"] == [{"id": "interview-1", "job_id": None}]
