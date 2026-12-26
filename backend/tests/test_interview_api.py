from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Literal
from uuid import UUID

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.routes import interview
from app.core.security import AuthenticatedUser, get_current_user
from app.schemas.interview import InterviewStartRequest, InterviewSubmitRequest

RECRUITER_ID = "349e8400-e29b-41d4-a716-446655440000"
CANDIDATE_ID = "349e8400-e29b-41d4-a716-446655440010"
OTHER_USER_ID = "349e8400-e29b-41d4-a716-446655440020"
JOB_ID = "349e8400-e29b-41d4-a716-446655440001"
RESUME_ID = "349e8400-e29b-41d4-a716-446655440002"
SESSION_ID = "349e8400-e29b-41d4-a716-446655440003"


class FakeQuery:
    def __init__(self, client: "FakeAdminClient", table: str) -> None:
        self.client = client
        self.table = table
        self.filters: list[tuple[str, object]] = []
        self.ids: list[str] | None = None
        self.insert_data: dict[str, object] | None = None
        self.update_data: dict[str, object] | None = None
        self.single = False
        self.order_by: str | None = None
        self.desc = False

    def select(self, _columns: str) -> "FakeQuery":
        return self

    def eq(self, column: str, value: object) -> "FakeQuery":
        self.filters.append((column, value))
        return self

    def in_(self, column: str, values: list[str]) -> "FakeQuery":
        assert column == "id"
        self.ids = values
        return self

    def order(self, column: str, desc: bool) -> "FakeQuery":
        self.order_by = column
        self.desc = desc
        return self

    def maybe_single(self) -> "FakeQuery":
        self.single = True
        return self

    def insert(self, data: dict[str, object]) -> "FakeQuery":
        self.insert_data = data
        return self

    def update(self, data: dict[str, object]) -> "FakeQuery":
        self.update_data = data
        return self

    def execute(self) -> SimpleNamespace:
        table_rows = getattr(self.client, self.table)
        if self.insert_data is not None:
            row = {
                **self.insert_data,
                "id": SESSION_ID,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            table_rows[SESSION_ID] = row
            return SimpleNamespace(data=[row])

        selected = [
            row
            for row in table_rows.values()
            if all(row.get(column) == value for column, value in self.filters)
            and (self.ids is None or str(row.get("id")) in self.ids)
        ]
        if self.order_by:
            selected.sort(
                key=lambda row: row.get(self.order_by, ""),
                reverse=self.desc,
            )
        if self.update_data is not None:
            for row in selected:
                row.update(self.update_data)
            return SimpleNamespace(data=selected)
        if self.single:
            return SimpleNamespace(data=selected[0] if selected else None)
        return SimpleNamespace(data=selected)


class FakeAdminClient:
    def __init__(self) -> None:
        self.jobs = {
            JOB_ID: {
                "id": JOB_ID,
                "recruiter_id": RECRUITER_ID,
                "title": "Backend Engineer",
                "description": "Build Python APIs and operate SQL databases.",
                "required_skills": ["python", "sql"],
            }
        }
        self.resumes = {
            RESUME_ID: {
                "id": RESUME_ID,
                "user_id": CANDIDATE_ID,
                "candidate_name": "Ada Lovelace",
                "extracted_text": "Built an API project using Python.",
            }
        }
        self.interview_sessions: dict[str, dict[str, object]] = {}

    def table(self, name: str) -> FakeQuery:
        return FakeQuery(self, name)


def make_user(
    user_id: str = CANDIDATE_ID,
    role: Literal["recruiter", "candidate"] = "candidate",
) -> AuthenticatedUser:
    return AuthenticatedUser(
        id=user_id,
        email="interview@example.com",
        role=role,
    )


def make_feedback(questions: list[str], answers: list[str]) -> dict[str, object]:
    per_question = [
        {
            "question": question,
            "answer": answer,
            "score": 8,
            "feedback": "Clear and relevant.",
            "model_answer": "A strong example answer.",
        }
        for question, answer in zip(questions, answers, strict=True)
    ]
    return {
        "per_question": per_question,
        "overall": {
            "overall_score": 8.0,
            "summary": "Strong interview practice.",
            "strengths": ["Clear examples"],
            "weaknesses": ["Add more detail"],
        },
    }


def make_api_client(user: AuthenticatedUser) -> TestClient:
    app = FastAPI()
    app.include_router(interview.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


def test_candidate_cannot_use_other_resume(monkeypatch) -> None:
    client = FakeAdminClient()
    client.resumes[RESUME_ID]["user_id"] = OTHER_USER_ID
    monkeypatch.setattr(interview, "get_admin_client", lambda: client)

    with pytest.raises(HTTPException) as error:
        interview.start_interview(
            InterviewStartRequest(job_id=UUID(JOB_ID), resume_id=UUID(RESUME_ID)),
            make_user(),
        )

    assert error.value.status_code == 403


def test_submit_wrong_answer_count_returns_400(monkeypatch) -> None:
    client = FakeAdminClient()
    client.interview_sessions[SESSION_ID] = {
        "id": SESSION_ID,
        "user_id": CANDIDATE_ID,
        "job_id": JOB_ID,
        "job_title": "Backend Engineer",
        "manual_job": None,
        "questions": [f"Question {index}" for index in range(7)],
        "answers": None,
        "feedback": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    monkeypatch.setattr(interview, "get_admin_client", lambda: client)
    payload = InterviewSubmitRequest(
        answers=[f"Answer {index} has enough content." for index in range(8)]
    )

    with pytest.raises(HTTPException) as error:
        interview.submit_interview(UUID(SESSION_ID), payload, make_user())

    assert error.value.status_code == 400
    assert "exactly 7 answers" in error.value.detail


def test_submit_other_users_session_returns_403(monkeypatch) -> None:
    client = FakeAdminClient()
    client.interview_sessions[SESSION_ID] = {
        "id": SESSION_ID,
        "user_id": OTHER_USER_ID,
        "job_id": JOB_ID,
        "job_title": "Backend Engineer",
        "manual_job": None,
        "questions": ["Question"],
        "answers": None,
        "feedback": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    monkeypatch.setattr(interview, "get_admin_client", lambda: client)

    with pytest.raises(HTTPException) as error:
        interview.submit_interview(
            UUID(SESSION_ID),
            InterviewSubmitRequest(
                answers=[f"Answer {index} has enough content." for index in range(8)]
            ),
            make_user(),
        )

    assert error.value.status_code == 403


def test_candidate_start_existing_job_and_submit_saves_feedback(monkeypatch) -> None:
    client = FakeAdminClient()
    monkeypatch.setattr(interview, "get_admin_client", lambda: client)
    questions = [f"Interview question {index}?" for index in range(1, 9)]
    monkeypatch.setattr(interview, "generate_questions", lambda **_kwargs: questions)
    answers = [f"My answer for question {index}." for index in range(1, 9)]
    feedback = make_feedback(questions, answers)
    monkeypatch.setattr(
        interview,
        "evaluate_answers",
        lambda **_kwargs: feedback,
    )

    with make_api_client(make_user()) as test_client:
        start_response = test_client.post(
            "/api/v1/interview/start",
            json={"job_id": JOB_ID, "resume_id": RESUME_ID},
        )
        assert start_response.status_code == 201
        session_id = start_response.json()["session_id"]
        assert start_response.json()["questions"] == questions

        submit_response = test_client.post(
            f"/api/v1/interview/{session_id}/submit",
            json={"answers": answers},
        )

    assert submit_response.status_code == 200
    assert submit_response.json() == feedback
    stored = client.interview_sessions[session_id]
    assert stored["user_id"] == CANDIDATE_ID
    assert stored["job_id"] == JOB_ID
    assert stored["job_title"] == "Backend Engineer"
    assert stored["manual_job"] is None
    assert stored["answers"] == answers
    assert stored["feedback"]["overall"]["overall_score"] == 8.0


def test_candidate_start_manual_job_saves_without_job_id(monkeypatch) -> None:
    client = FakeAdminClient()
    monkeypatch.setattr(interview, "get_admin_client", lambda: client)
    questions = [f"Practice question {index}?" for index in range(1, 9)]
    monkeypatch.setattr(interview, "generate_questions", lambda **_kwargs: questions)

    with make_api_client(make_user()) as test_client:
        response = test_client.post(
            "/api/v1/interview/start",
            json={
                "resume_id": RESUME_ID,
                "manual_job": {
                    "title": "Platform Engineer",
                    "description": "Build reliable services and support deployments.",
                    "required_skills": [" Python ", "SQL"],
                },
            },
        )

    assert response.status_code == 201
    stored = client.interview_sessions[response.json()["session_id"]]
    assert stored["user_id"] == CANDIDATE_ID
    assert stored["job_id"] is None
    assert stored["job_title"] == "Platform Engineer"
    assert stored["manual_job"] == {
        "title": "Platform Engineer",
        "description": "Build reliable services and support deployments.",
        "required_skills": ["Python", "SQL"],
    }
    assert stored["questions"] == questions


def test_groq_rate_limit_returns_429_not_save_failure(monkeypatch) -> None:
    client = FakeAdminClient()
    monkeypatch.setattr(interview, "get_admin_client", lambda: client)

    def rate_limited(**_kwargs):
        raise interview.InterviewServiceError(
            "The interview AI provider is rate-limiting requests.",
            status_code=429,
        )

    monkeypatch.setattr(interview, "generate_questions", rate_limited)
    with make_api_client(make_user()) as test_client:
        response = test_client.post(
            "/api/v1/interview/start",
            json={"job_id": JOB_ID, "resume_id": RESUME_ID},
        )

    assert response.status_code == 429
    assert "rate-limiting" in response.json()["detail"]
    assert not client.interview_sessions


def test_start_requires_exactly_one_job_source(monkeypatch) -> None:
    client = FakeAdminClient()
    monkeypatch.setattr(interview, "get_admin_client", lambda: client)

    with make_api_client(make_user()) as test_client:
        neither = test_client.post(
            "/api/v1/interview/start",
            json={"resume_id": RESUME_ID},
        )
        both = test_client.post(
            "/api/v1/interview/start",
            json={
                "resume_id": RESUME_ID,
                "job_id": JOB_ID,
                "manual_job": {
                    "title": "Platform Engineer",
                    "description": "Build services.",
                },
            },
        )

    assert neither.status_code == 400
    assert both.status_code == 400


def test_recruiter_gets_403_on_all_interview_endpoints() -> None:
    with make_api_client(make_user(RECRUITER_ID, "recruiter")) as test_client:
        responses = [
            test_client.post(
                "/api/v1/interview/start",
                json={"resume_id": RESUME_ID},
            ),
            test_client.post(
                f"/api/v1/interview/{SESSION_ID}/submit",
                json={"answers": [f"Answer {i} is at least ten chars." for i in range(8)]},
            ),
            test_client.get(f"/api/v1/interview/{SESSION_ID}"),
            test_client.get("/api/v1/interview"),
        ]

    assert [response.status_code for response in responses] == [403, 403, 403, 403]


def test_list_interviews_returns_empty_list_when_user_has_none(monkeypatch) -> None:
    client = FakeAdminClient()
    monkeypatch.setattr(interview, "get_admin_client", lambda: client)

    with make_api_client(make_user()) as test_client:
        response = test_client.get("/api/v1/interview")

    assert response.status_code == 200
    assert response.json() == []


def test_list_interviews_maps_existing_and_manual_job_titles(monkeypatch) -> None:
    client = FakeAdminClient()
    created_at = datetime.now(timezone.utc).isoformat()
    client.interview_sessions = {
        SESSION_ID: {
            "id": SESSION_ID,
            "user_id": CANDIDATE_ID,
            "job_id": JOB_ID,
            "job_title": None,
            "manual_job": None,
            "questions": [],
            "answers": None,
            "feedback": None,
            "created_at": created_at,
        },
        "349e8400-e29b-41d4-a716-446655440004": {
            "id": "349e8400-e29b-41d4-a716-446655440004",
            "user_id": CANDIDATE_ID,
            "job_id": None,
            "job_title": "Manual Data Analyst",
            "manual_job": {
                "title": "Manual Data Analyst",
                "description": "Analyze data.",
                "required_skills": [],
            },
            "questions": [],
            "answers": None,
            "feedback": {"overall": {}},
            "created_at": created_at,
        },
    }
    monkeypatch.setattr(interview, "get_admin_client", lambda: client)

    with make_api_client(make_user()) as test_client:
        response = test_client.get("/api/v1/interview")

    assert response.status_code == 200
    sessions = {session["id"]: session for session in response.json()}
    assert sessions[SESSION_ID]["job_id"] == JOB_ID
    assert sessions[SESSION_ID]["job_title"] == "Backend Engineer"
    assert sessions["349e8400-e29b-41d4-a716-446655440004"]["job_id"] is None
    assert (
        sessions["349e8400-e29b-41d4-a716-446655440004"]["job_title"]
        == "Manual Data Analyst"
    )
