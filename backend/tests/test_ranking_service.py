import pytest

from app.services.ranking_service import (
    analyze_job_description,
    calculate_match_score,
    calculate_skill_match,
    get_final_score,
    rank_resume,
)


def test_analyze_job_description_extracts_notebook_skills_and_keywords() -> None:
    job = analyze_job_description(
        "Senior Python engineer with SQL experience and machine learning skills."
    )

    assert job["raw_text"].startswith("Senior Python")
    assert job["required_skills"] == ["python", "sql", "machine learning"]
    assert {"senior", "python", "engineer", "experience", "machine"} <= set(
        job["keywords"]
    )


def test_calculate_match_score_uses_tfidf_cosine_similarity() -> None:
    assert calculate_match_score(
        "Python engineer builds reliable data systems",
        "Python engineer builds reliable data systems",
    ) == 100
    assert calculate_match_score(
        "Python engineer builds reliable data systems",
        "Python engineer builds reliable systems",
    ) < 100


def test_skill_score_and_final_score_follow_notebook_weights() -> None:
    assert calculate_skill_match(["python"], ["python", "sql"]) == 50
    assert calculate_skill_match(["python"], []) == 0
    assert get_final_score(100, 50) == 80


def test_rank_resume_returns_scores_and_missing_required_skills() -> None:
    ranking = rank_resume(
        candidate_text="Python engineer builds reliable data systems",
        candidate_skills=["python"],
        jd_text="Python engineer builds reliable data systems with SQL.",
        jd_skills=["python", "sql"],
    )

    assert ranking["semantic_score"] > 0
    assert ranking["skill_score"] == 50
    assert ranking["final_score"] == round(
        ranking["semantic_score"] * 0.6 + ranking["skill_score"] * 0.4,
        2,
    )
    assert ranking["skill_gaps"] == ["sql"]


def test_calculate_match_score_reports_empty_vocabulary() -> None:
    with pytest.raises(ValueError, match="empty vocabulary"):
        calculate_match_score("a an the", "a an the")
