import json
from types import SimpleNamespace

import pytest
from starlette.requests import Request

from app.core.config import get_settings
from app.main import ai_response_error_handler
from app.services.ai.assistant_service import ask_career_ai
from app.services.ai.interview_engine import InterviewEngine
from app.services.ai.llm import AIProviderError, AIResponseError, LLMGateway, run_sync_with_retries


@pytest.fixture(autouse=True)
def clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_structured_gateway_rejects_empty_invalid_and_incomplete_responses():
    with pytest.raises(AIResponseError):
        LLMGateway._json_or_fallback("", {}, ("summary",))
    with pytest.raises(AIResponseError):
        LLMGateway._json_or_fallback("not json", {}, ("summary",))
    with pytest.raises(AIResponseError):
        LLMGateway._json_or_fallback('{"other":"value"}', {}, ("summary",))


@pytest.mark.asyncio
async def test_sync_provider_retries_rate_limit_once(monkeypatch):
    monkeypatch.setenv("AI_RETRY_COUNT", "1")
    monkeypatch.setenv("AI_REQUEST_TIMEOUT_SECONDS", "2")
    attempts = 0

    class RateLimitError(RuntimeError):
        status_code = 429

    def call():
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RateLimitError("rate limited")
        return "ok"

    assert await run_sync_with_retries("synthetic provider", call) == "ok"
    assert attempts == 2


@pytest.mark.asyncio
async def test_sync_provider_failure_is_bounded_and_not_silent(monkeypatch):
    monkeypatch.setenv("AI_RETRY_COUNT", "1")
    attempts = 0

    def call():
        nonlocal attempts
        attempts += 1
        raise TimeoutError("synthetic timeout")

    with pytest.raises(AIProviderError):
        await run_sync_with_retries("synthetic provider", call)
    assert attempts == 2


def test_interview_scores_are_bounded_and_types_are_normalized():
    fallback_answer = {
        "score": 70,
        "communication_score": 70,
        "technical_score": 70,
        "confidence_score": 70,
        "strengths": ["fallback"],
        "improvements": ["fallback"],
        "follow_up_question": "Continue.",
    }
    answer = InterviewEngine._normalize_answer_feedback(
        {
            "score": 120,
            "communication_score": -5,
            "technical_score": "bad",
            "confidence_score": 50,
            "strengths": "invalid",
            "improvements": [],
            "follow_up_question": 4,
        },
        fallback_answer,
    )
    assert answer["score"] == 100
    assert answer["communication_score"] == 0
    assert answer["technical_score"] == 70
    assert answer["strengths"] == ["fallback"]
    assert answer["follow_up_question"] == "Continue."


@pytest.mark.asyncio
async def test_mock_interview_lifecycle_returns_questions_answer_and_final_feedback(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "mock")
    engine = InterviewEngine()

    started = await engine.start(
        role="Backend Engineer",
        difficulty="medium",
        interview_type="mixed",
        company_type="startup",
        resume_context="Built a FastAPI service.",
        focus_skills=["PostgreSQL"],
    )
    assert started["questions"]

    answer = await engine.evaluate_answer(
        question=started["questions"][0]["question"],
        answer="I used a transaction and added an index.",
        role="Backend Engineer",
        difficulty="medium",
        transcript=[],
    )
    assert 0 <= answer["score"] <= 100

    feedback = await engine.final_feedback(
        [
            {
                "question": started["questions"][0]["question"],
                "answer": "I used a transaction and added an index.",
                "score": answer["score"],
            }
        ],
        "Backend Engineer",
    )
    assert feedback["summary"]
    assert 0 <= feedback["overall_score"] <= 100


@pytest.mark.asyncio
async def test_assistant_empty_provider_response_is_an_error(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-test-key")
    monkeypatch.setenv("GROQ_FAST_MODEL", "openai/gpt-oss-20b")
    client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **_kwargs: SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content=""))]
                )
            )
        )
    )
    monkeypatch.setattr("app.services.ai.assistant_service.get_groq_client", lambda: client)

    with pytest.raises(AIResponseError):
        await ask_career_ai("Give me one synthetic interview tip.")


@pytest.mark.asyncio
async def test_response_validation_errors_use_a_distinct_safe_http_classification():
    response = await ai_response_error_handler(
        Request({"type": "http", "method": "POST", "path": "/api/v1/resumes/analyze", "headers": []}),
        AIResponseError("synthetic validation failure"),
    )

    assert response.status_code == 502
    assert json.loads(response.body) == {
        "detail": "AI response validation failed. Please try again."
    }
