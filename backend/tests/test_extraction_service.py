from types import SimpleNamespace

import pytest

from app.services import extraction_service
from app.services.extraction_service import extract_resume_fields


def test_extract_resume_fields_uses_notebook_keywords_and_patterns(monkeypatch) -> None:
    class FakeNlp:
        def __call__(self, _text: str) -> SimpleNamespace:
            return SimpleNamespace(
                ents=[
                    SimpleNamespace(
                        text="Ada Lovelace\nada@example.com | +1 (555) 123-4567",
                        label_="PERSON",
                    )
                ]
            )

    monkeypatch.setattr(
        "app.services.extraction_service.get_nlp",
        lambda: FakeNlp(),
    )
    text = (
        "Ada Lovelace\nada@example.com | +1 (555) 123-4567\n"
        "Python, Machine Learning, and SQL. BS Computer Science. "
        "3 years of experience."
    )

    result = extract_resume_fields(text)

    assert result["name"] == "Ada Lovelace"
    assert result["email"] == "ada@example.com"
    assert result["phone"] == "+1 (555) 123-4567"
    assert result["skills"] == ["python", "sql", "machine learning"]
    assert "bachelor" not in result["education"]
    assert "university" not in result["education"]
    assert result["experience"] == "Experience section found"


def test_extract_pdf_text_rejects_pdf_without_extractable_text(tmp_path) -> None:
    from pypdf import PdfWriter

    pdf_path = tmp_path / "scanned.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    with pdf_path.open("wb") as pdf_file:
        writer.write(pdf_file)

    with pytest.raises(extraction_service.NoExtractableTextError) as exc_info:
        extraction_service.extract_pdf_text(pdf_path)
    assert "No extractable text" in str(exc_info.value)
