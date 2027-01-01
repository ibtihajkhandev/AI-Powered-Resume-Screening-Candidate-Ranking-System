import re
from pathlib import Path
from threading import Lock
from typing import TypedDict

from pypdf import PdfReader


SKILL_KEYWORDS = (
    "python",
    "java",
    "javascript",
    "c++",
    "c#",
    "sql",
    "html",
    "css",
    "react",
    "node.js",
    "nodejs",
    "django",
    "flask",
    "fastapi",
    "machine learning",
    "deep learning",
    "nlp",
    "computer vision",
    "tensorflow",
    "pytorch",
    "keras",
    "scikit-learn",
    "pandas",
    "numpy",
    "data analysis",
    "data science",
    "power bi",
    "tableau",
    "docker",
    "kubernetes",
    "git",
    "github",
    "linux",
    "aws",
    "azure",
    "gcp",
    "mongodb",
    "postgresql",
    "mysql",
    "firebase",
    "langchain",
    "hugging face",
    "transformers",
    "llm",
    "excel",
    "communication",
    "teamwork",
    "problem solving",
    "project management",
    "agile",
    "scrum",
)

EDUCATION_KEYWORDS = (
    "bachelor",
    "master",
    "phd",
    "b.sc",
    "m.sc",
    "bscs",
    "bsai",
    "b.e",
    "m.e",
    "mba",
    "degree",
    "university",
    "college",
    "institute",
    "diploma",
    "certification",
    "certified",
)

EXPERIENCE_PATTERNS = (
    r"\d+\+?\s*years?\s*(of\s*)?(experience|exp)",
    r"(internship|intern|trainee)",
    r"(worked at|employed at|position|role|job)",
)


class ExtractedResume(TypedDict):
    name: str
    email: str | None
    phone: str | None
    skills: list[str]
    experience: str
    education: list[str]
    raw_text: str


class SpacyModelUnavailableError(RuntimeError):
    pass


class NoExtractableTextError(ValueError):
    pass


_nlp = None
_nlp_lock = Lock()


def get_nlp():
    global _nlp
    if _nlp is None:
        with _nlp_lock:
            if _nlp is None:
                try:
                    import spacy

                    _nlp = spacy.load("en_core_web_sm")
                except OSError as exc:
                    raise SpacyModelUnavailableError(
                        "The spaCy model is missing. Install it with "
                        "`python -m spacy download en_core_web_sm`."
                    ) from exc
    return _nlp


def extract_pdf_text(pdf_path: str | Path) -> str:
    reader = PdfReader(str(pdf_path))
    try:
        text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
    finally:
        reader.close()
    if not text:
        raise NoExtractableTextError("No extractable text was found in the PDF.")
    return text


def extract_skills(text: str) -> list[str]:
    text_lower = text.lower()
    return [skill for skill in SKILL_KEYWORDS if skill in text_lower]


def _clean_person_name(person_text: str) -> str:
    first_line = person_text.splitlines()[0]
    without_email = re.sub(r"[\w.-]+@[\w.-]+\.\w+", "", first_line)
    without_phone = re.sub(r"(\+?\d[\d\s\-().]{7,}\d)", "", without_email)
    return without_phone.strip(" \t|,;:-")


def extract_resume_fields(text: str) -> ExtractedResume:
    lowered_text = text.lower()
    document = get_nlp()(text[:500])
    name = next(
        (
            candidate
            for entity in document.ents
            if entity.label_ == "PERSON"
            and (candidate := _clean_person_name(entity.text))
        ),
        "Unknown",
    )

    email_match = re.search(r"[\w.-]+@[\w.-]+\.\w+", text)
    phone_match = re.search(r"(\+?\d[\d\s\-().]{7,}\d)", text)
    experience_found = any(
        re.search(pattern, lowered_text) for pattern in EXPERIENCE_PATTERNS
    )

    return {
        "name": name,
        "email": email_match.group(0) if email_match else None,
        "phone": phone_match.group(0).strip() if phone_match else None,
        "skills": extract_skills(text),
        "experience": (
            "Experience section found"
            if experience_found
            else "No clear experience info"
        ),
        "education": [
            keyword for keyword in EDUCATION_KEYWORDS if keyword in lowered_text
        ],
        "raw_text": text,
    }
