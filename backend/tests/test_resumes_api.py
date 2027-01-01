from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import resumes
from app.core.security import AuthenticatedUser, get_current_user
from app.services import extraction_service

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
            self.temp_paths: list[Path] = []

        def from_(self, bucket: str) -> "FakeStorage":
            assert bucket == "resumes"
            return self

        def upload(
            self, path: str, content: Path, options: dict[str, str]
        ) -> None:
            assert options["content-type"] == "application/pdf"
            assert content.exists()
            self.temp_paths.append(content)
            self.uploaded[path] = content.read_bytes()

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
    temporary_paths_seen_by_reader: list[str] = []

    def read_temp_pdf(path: str) -> str:
        assert Path(path).exists()
        temporary_paths_seen_by_reader.append(path)
        return "Ada resume"

    monkeypatch.setattr(resumes, "extract_pdf_text", read_temp_pdf)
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
    pdf_content = b"%PDF-1.4 test"
    assert extraction_service._nlp is None
    response = TestClient(app).post(
        "/api/v1/resumes/upload",
        files=[("files", ("resume.pdf", BytesIO(pdf_content), "application/pdf"))],
    )

    assert response.status_code == 201
    assert response.json()[0]["name"] == "Ada Lovelace"
    assert fake_client.rows[0]["user_id"] == USER_ID
    assert fake_client.rows[0]["candidate_name"] == "Ada Lovelace"
    assert fake_client.rows[0]["extracted_text"] == "Ada resume"
    assert fake_client.rows[0]["file_path"].endswith("__resume.pdf")
    assert list(fake_client.storage.uploaded.values()) == [pdf_content]
    assert all(not path.exists() for path in fake_client.storage.temp_paths)
    assert temporary_paths_seen_by_reader
    assert all(not Path(path).exists() for path in temporary_paths_seen_by_reader)
    assert extraction_service._nlp is None


def test_upload_streams_4_5_mb_pdf_without_loading_spacy(monkeypatch) -> None:
    class FakeStorage:
        def from_(self, _bucket: str) -> "FakeStorage":
            return self

        def upload(self, _path: str, content: Path, _options: dict[str, str]) -> None:
            assert content.stat().st_size == len(pdf_content)

    class FakeClient:
        storage = FakeStorage()

        def table(self, _name: str) -> "FakeClient":
            return self

        def insert(self, rows: list[dict[str, object]]) -> "FakeInsert":
            return FakeInsert(rows)

    class FakeInsert:
        def __init__(self, rows: list[dict[str, object]]) -> None:
            self.rows = rows

        def execute(self) -> SimpleNamespace:
            return SimpleNamespace(
                data=[
                    {
                        **self.rows[0],
                        "id": str(RESUME_ID),
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    }
                ]
            )

    pdf_content = b"%PDF-1.4" + b"x" * (int(4.5 * 1024 * 1024) - 8)
    monkeypatch.setattr(resumes, "get_admin_client", lambda: FakeClient())
    monkeypatch.setattr(resumes, "extract_pdf_text", lambda _path: "Ada resume")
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

    assert extraction_service._nlp is None
    response = TestClient(app).post(
        "/api/v1/resumes/upload",
        files=[("files", ("large-resume.pdf", BytesIO(pdf_content), "application/pdf"))],
    )

    assert response.status_code == 201
    assert extraction_service._nlp is None


def test_upload_over_5_mb_returns_413_without_processing(monkeypatch) -> None:
    monkeypatch.setattr(
        resumes,
        "get_admin_client",
        lambda: (_ for _ in ()).throw(AssertionError("upload must be rejected first")),
    )
    monkeypatch.setattr(
        resumes,
        "extract_resume_fields",
        lambda *_: (_ for _ in ()).throw(AssertionError("must not extract oversized file")),
    )
    app = FastAPI()
    app.include_router(resumes.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = make_user

    response = TestClient(app).post(
        "/api/v1/resumes/upload",
        files=[
            (
                "files",
                ("too-large.pdf", BytesIO(b"%PDF-" + b"x" * (5 * 1024 * 1024)), "application/pdf"),
            )
        ],
    )

    assert response.status_code == 413
    assert "5 MB" in response.json()["detail"]


def test_scanned_pdf_is_rejected_before_spacy_extraction(monkeypatch) -> None:
    monkeypatch.setattr(resumes, "get_admin_client", lambda: object())
    monkeypatch.setattr(
        resumes,
        "extract_pdf_text",
        lambda *_: (_ for _ in ()).throw(
            extraction_service.NoExtractableTextError("No text")
        ),
    )
    monkeypatch.setattr(
        resumes,
        "extract_resume_fields",
        lambda *_: (_ for _ in ()).throw(
            AssertionError("spaCy extraction must not run for image-only PDFs")
        ),
    )
    app = FastAPI()
    app.include_router(resumes.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = make_user

    response = TestClient(app).post(
        "/api/v1/resumes/upload",
        files=[("files", ("scanned.pdf", BytesIO(b"%PDF-scanned"), "application/pdf"))],
    )

    assert response.status_code == 400
    assert "Scanned PDFs are not supported" in response.json()["detail"]


def test_upload_rejects_multiple_files_with_413() -> None:
    app = FastAPI()
    app.include_router(resumes.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = make_user

    response = TestClient(app).post(
        "/api/v1/resumes/upload",
        files=[
            ("files", ("first.pdf", BytesIO(b"%PDF-first"), "application/pdf")),
            ("files", ("second.pdf", BytesIO(b"%PDF-second"), "application/pdf")),
        ],
    )

    assert response.status_code == 413
    assert "no more than 1 PDF" in response.json()["detail"]


def test_spacy_model_load_is_lazy(monkeypatch) -> None:
    calls = 0
    fake_nlp = object()

    def load_model(model_name: str) -> object:
        nonlocal calls
        calls += 1
        assert model_name == "en_core_web_sm"
        return fake_nlp

    monkeypatch.setattr(extraction_service, "_nlp", None)
    monkeypatch.setitem(
        __import__("sys").modules,
        "spacy",
        SimpleNamespace(load=load_model),
    )

    assert extraction_service._nlp is None
    assert extraction_service.get_nlp() is fake_nlp
    assert extraction_service.get_nlp() is fake_nlp
    assert calls == 1
