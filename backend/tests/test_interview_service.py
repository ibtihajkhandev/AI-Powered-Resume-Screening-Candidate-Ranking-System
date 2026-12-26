import json
from types import SimpleNamespace

from app.services import groq_service, interview_service


def _questions() -> list[str]:
    return [f"Interview question {index}?" for index in range(1, 9)]


def _evaluation(questions: list[str], answers: list[str]) -> dict[str, object]:
    return {
        "per_question": [
            {
                "question": question,
                "answer": answer,
                "score": score,
                "feedback": f"Feedback for answer {score}.",
                "model_answer": f"Example response {score}.",
            }
            for score, (question, answer) in enumerate(
                zip(questions, answers, strict=True),
                start=1,
            )
        ],
        "overall": {
            "overall_score": 0,
            "summary": "A useful practice session.",
            "strengths": ["Clear examples"],
            "weaknesses": ["Add more detail"],
        },
    }


class FakeCompletions:
    def __init__(self, outputs: list[str]) -> None:
        self.outputs = outputs
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs: object) -> SimpleNamespace:
        self.calls.append(kwargs)
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=self.outputs.pop(0)),
                )
            ]
        )


def _install_fake_groq(monkeypatch, outputs: list[str]) -> FakeCompletions:
    completions = FakeCompletions(outputs)
    monkeypatch.setattr(
        groq_service,
        "_get_groq_client",
        lambda: SimpleNamespace(
            chat=SimpleNamespace(completions=completions),
        ),
    )
    return completions


def test_generate_questions_returns_8(monkeypatch) -> None:
    expected_questions = _questions()
    completions = _install_fake_groq(
        monkeypatch,
        [json.dumps({"questions": expected_questions})],
    )

    result = interview_service.generate_questions(
        "Backend Engineer",
        "Build Python services.",
        ["python"],
        "Built an API project.",
        "Ada",
    )

    assert result == expected_questions
    assert completions.calls[0]["model"] == "openai/gpt-oss-120b"
    assert completions.calls[0]["temperature"] == 0.7
    assert completions.calls[0]["response_format"] == {"type": "json_object"}
    assert '"questions"' in completions.calls[0]["messages"][0]["content"]


def test_generate_questions_retries_on_bad_json(monkeypatch) -> None:
    expected_questions = _questions()
    completions = _install_fake_groq(
        monkeypatch,
        ["not valid json", json.dumps({"questions": expected_questions})],
    )

    result = interview_service.generate_questions(
        "Backend Engineer",
        "Build Python services.",
        ["python"],
        "Built an API project.",
        "Ada",
    )

    assert result == expected_questions
    assert [call["temperature"] for call in completions.calls] == [0.7, 0.4]


def test_generate_questions_rejects_wrong_count_after_retry(monkeypatch) -> None:
    completions = _install_fake_groq(
        monkeypatch,
        [
            json.dumps({"questions": _questions()[:5]}),
            json.dumps({"questions": _questions()[:5]}),
        ],
    )

    try:
        interview_service.generate_questions(
            "Backend Engineer",
            "Build Python services.",
            ["python"],
            "Built an API project.",
            "Ada",
        )
    except interview_service.InterviewServiceError:
        pass
    else:
        raise AssertionError("Five questions must fail validation after retry.")

    assert len(completions.calls) == 2
    assert [call["temperature"] for call in completions.calls] == [0.7, 0.4]


def test_evaluate_answers_scores_in_range_and_uses_average(monkeypatch) -> None:
    questions = _questions()
    answers = [f"My answer for question {index}." for index in range(1, 9)]
    completions = _install_fake_groq(
        monkeypatch,
        [json.dumps(_evaluation(questions, answers))],
    )

    result = interview_service.evaluate_answers(
        "Backend Engineer",
        "Build Python services.",
        questions,
        answers,
    )

    scores = [item["score"] for item in result["per_question"]]
    assert all(1 <= score <= 10 for score in scores)
    assert result["overall"]["overall_score"] == 4.5
    assert completions.calls[0]["temperature"] == 0.3
    assert completions.calls[0]["response_format"] == {"type": "json_object"}
