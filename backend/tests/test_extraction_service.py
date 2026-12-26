from types import SimpleNamespace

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
        "app.services.extraction_service._load_nlp",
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
