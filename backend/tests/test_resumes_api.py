from datetime import datetime, timezone
from io import BytesIO
from types import SimpleNamespace
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import resumes
from app.core.security import AuthenticatedUser, get_current_user

USER_ID = "349e8400-e29b-41d4-a716-446655440000"
RESUME_ID = UUID("349e8400-e29b-41d4-a716-446655440001")


class FakeQuery:
    def __init__(self, data: object) -> None:
        self.data = data
        self.filters: list[tuple[str, object]] = []

    def select(self, columns: str) -> "FakeQuery":
        assert columns
        return self

    def eq(self, column: str, value: object) -> "FakeQuery":
        self.filters.append((column, value))
        return self

    def order(self, column: str, desc: bool) -> "FakeQuery":
        assert column == "created_at"
        assert desc is True
        return self

    def maybe_single(self) -> "FakeQuery":
        return self

    def execute(self) -> SimpleNamespace:
        return SimpleNamespace(data=self.data)


class FakeAdminClient:
    def __init__(self, query: FakeQuery) -> None:
        self.query = query

    def table(self, name: str) -> FakeQuery:
        assert name == "resumes"
        return self.query


def make_user() -> AuthenticatedUser:
    return AuthenticatedUser(
        id=USER_ID,
        email="candidate@example.com",
        role="candidate",
    )


def make_resume_row() -> dict[str, object]:
    return {
        "id": str(RESUME_ID),
        "file_path": f"{USER_ID}/resume-id__resume.pdf",
        "candidate_name": "Ada Lovelace",
        "email": "ada@example.com",
        "phone": None,
        "skills": ["python"],
        "experience": "Experience section found",
        "education": ["bachelor"],
        "extracted_text": "Ada Lovelace resume text",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def test_list_resumes_is_scoped_to_authenticated_user(monkeypatch) -> None:
    query = FakeQuery([make_resume_row()])
    monkeypatch.setattr(
        resumes,
        "get_admin_client",
        lambda: FakeAdminClient(query),
    )

    result = resumes.list_resumes(make_user())

    assert [item.name for item in result] == ["Ada Lovelace"]
    assert query.filters == [("user_id", USER_ID)]


def test_resume_detail_is_scoped_to_id_and_authenticated_user(monkeypatch) -> None:
    query = FakeQuery(make_resume_row())
    monkeypatch.setattr(
        resumes,
        "get_admin_client",
        lambda: FakeAdminClient(query),
    )

    result = resumes.get_resume(RESUME_ID, make_user())

    assert result.raw_text == "Ada Lovelace resume text"
    assert query.filters == [("id", str(RESUME_ID)), ("user_id", USER_ID)]
    assert result.original_filename == "resume.pdf"


def test_upload_stores_file_and_extracted_data_for_current_user(monkeypatch) -> None:
    class FakeStorage:
        def __init__(self) -> None:
            self.uploaded: dict[str, bytes] = {}

        def from_(self, bucket: str) -> "FakeStorage":
            assert bucket == "resumes"
            return self

        def upload(self, path: str, content: bytes, options: dict[str, str]) -> None:
            assert options["content-type"] == "application/pdf"
            self.uploaded[path] = content

    class FakeInsertQuery:
        def __init__(self, rows: list[dict[str, object]]) -> None:
            self.rows = rows

        def execute(self) -> SimpleNamespace:
            stored = [
                {
                    **row,
                    "id": str(RESUME_ID),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
                for row in self.rows
            ]
            return SimpleNamespace(data=stored)

    class FakeUploadClient:
        def __init__(self) -> None:
            self.storage = FakeStorage()
            self.rows: list[dict[str, object]] = []

        def table(self, name: str) -> "FakeUploadClient":
            assert name == "resumes"
            return self

        def insert(self, rows: list[dict[str, object]]) -> FakeInsertQuery:
            self.rows = rows
            return FakeInsertQuery(rows)

    fake_client = FakeUploadClient()
    monkeypatch.setattr(resumes, "get_admin_client", lambda: fake_client)
    monkeypatch.setattr(resumes, "extract_pdf_text", lambda *_: "Ada resume")
    monkeypatch.setattr(
        resumes,
        "extract_resume_fields",
        lambda *_: {
            "name": "Ada Lovelace",
            "email": "ada@example.com",
            "phone": None,
            "skills": ["python"],
            "experience": "Experience section found",
            "education": ["bachelor"],
            "raw_text": "Ada resume",
        },
    )

    app = FastAPI()
    app.include_router(resumes.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = make_user
    response = TestClient(app).post(
        "/api/v1/resumes/upload",
        files=[("files", ("resume.pdf", BytesIO(b"%PDF-1.4 test"), "application/pdf"))],
    )

    assert response.status_code == 201
    assert response.json()[0]["name"] == "Ada Lovelace"
    assert fake_client.rows[0]["user_id"] == USER_ID
    assert fake_client.rows[0]["candidate_name"] == "Ada Lovelace"
    assert fake_client.rows[0]["extracted_text"] == "Ada resume"
    assert fake_client.rows[0]["file_path"].endswith("__resume.pdf")
    assert list(fake_client.storage.uploaded.values()) == [b"%PDF-1.4 test"]
