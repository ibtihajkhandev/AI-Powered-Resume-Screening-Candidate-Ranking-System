import re
from typing import TypedDict

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.services.extraction_service import extract_skills


class JobDescriptionAnalysis(TypedDict):
    raw_text: str
    required_skills: list[str]
    keywords: list[str]


class ResumeRanking(TypedDict):
    semantic_score: float
    skill_score: float
    final_score: float
    skill_gaps: list[str]


def analyze_job_description(jd_text: str) -> JobDescriptionAnalysis:
    required_skills = extract_skills(jd_text)

    words = re.findall(r"\b[a-zA-Z]{4,}\b", jd_text.lower())
    unique_keywords = list(set(words))[:50]

    return {
        "raw_text": jd_text,
        "required_skills": required_skills,
        "keywords": unique_keywords,
    }


def calculate_match_score(candidate_text: str, jd_text: str) -> float:
    vectorizer = TfidfVectorizer(stop_words="english")
    tfidf_matrix = vectorizer.fit_transform([candidate_text, jd_text])
    score = cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:2])[0][0]
    return round(float(score) * 100, 2)


def calculate_skill_match(
    candidate_skills: list[str],
    jd_skills: list[str],
) -> float:
    if not jd_skills:
        return 0.0

    matched = set(candidate_skills) & set(jd_skills)
    score = len(matched) / len(jd_skills) * 100
    return round(score, 2)


def get_final_score(semantic_score: float, skill_score: float) -> float:
    return round((semantic_score * 0.6) + (skill_score * 0.4), 2)


def rank_resume(
    candidate_text: str,
    candidate_skills: list[str],
    jd_text: str,
    jd_skills: list[str],
) -> ResumeRanking:
    semantic_score = calculate_match_score(candidate_text, jd_text)
    skill_score = calculate_skill_match(candidate_skills, jd_skills)
    return {
        "semantic_score": semantic_score,
        "skill_score": skill_score,
        "final_score": get_final_score(semantic_score, skill_score),
        "skill_gaps": sorted(set(jd_skills) - set(candidate_skills)),
    }
