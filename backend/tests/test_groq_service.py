import json
from types import SimpleNamespace

import httpx
from groq import RateLimitError

from app.services import groq_service

SUGGESTIONS = {
    "strengths": ["Python development"],
    "weaknesses": ["No listed SQL projects"],
    "improvement_suggestions": ["Add a project that demonstrates SQL."],
    "missing_keywords": ["SQL"],
    "rewritten_bullet_points": ["Built Python tools to automate data tasks."],
}


class FakeCompletions:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = outcomes
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs: object) -> SimpleNamespace:
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=str(outcome)),
                )
            ]
        )


def fake_client(completions: FakeCompletions) -> SimpleNamespace:
    return SimpleNamespace(
        chat=SimpleNamespace(completions=completions),
    )


def test_improve_resume_returns_exact_suggestion_keys(monkeypatch) -> None:
    completions = FakeCompletions([json.dumps(SUGGESTIONS)])
    monkeypatch.setattr(
        groq_service,
        "_get_groq_client",
        lambda: fake_client(completions),
    )

    result = groq_service.improve_resume(
        "Python developer resume",
        ["python"],
        ["SQL"],
    )

    assert result == SUGGESTIONS
    assert set(result) == groq_service.SUGGESTION_KEYS
    assert completions.calls[0]["model"] == "openai/gpt-oss-120b"
    assert completions.calls[0]["temperature"] == 0.3
    assert completions.calls[0]["response_format"] == {"type": "json_object"}
    assert completions.calls[0]["messages"][0]["role"] == "system"


def test_improve_resume_retries_rate_limit(monkeypatch) -> None:
    rate_limit_error = RateLimitError(
        "rate limited",
        response=httpx.Response(
            429,
            request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions"),
        ),
        body=None,
    )
    completions = FakeCompletions([rate_limit_error, json.dumps(SUGGESTIONS)])
    monkeypatch.setattr(
        groq_service,
        "_get_groq_client",
        lambda: fake_client(completions),
    )

    result = groq_service.improve_resume("Resume", ["python"], ["SQL"])

    assert result == SUGGESTIONS
    assert len(completions.calls) == 2


def test_explain_skill_gaps_returns_short_explanation(monkeypatch) -> None:
    completions = FakeCompletions(
        ["SQL is the main gap for this role. A small project can demonstrate it."]
    )
    monkeypatch.setattr(
        groq_service,
        "_get_groq_client",
        lambda: fake_client(completions),
    )

    result = groq_service.explain_skill_gaps(
        "Ada",
        ["Python"],
        ["Python", "SQL"],
        ["SQL"],
    )

    assert result == "SQL is the main gap for this role. A small project can demonstrate it."
    assert completions.calls[0]["temperature"] == 0.3
    assert "response_format" not in completions.calls[0]


def test_explain_skill_gaps_does_not_call_groq_without_gaps(monkeypatch) -> None:
    def fail_if_called():
        raise AssertionError("Groq should not be called when there are no gaps")

    monkeypatch.setattr(groq_service, "_get_groq_client", fail_if_called)

    assert (
        groq_service.explain_skill_gaps("Ada", ["Python"], ["Python"], [])
        == "Ada has all detected skills required for this role."
    )
