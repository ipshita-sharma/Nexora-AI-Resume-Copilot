from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.config import get_settings
from app.services.ai import assistant_service, llm, resume_engine


@pytest.fixture(autouse=True)
def isolated_groq_settings(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "phase1-test-key")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("GROQ_FAST_MODEL", "openai/gpt-oss-20b")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def fake_client(content: str) -> Mock:
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )
    return client


def test_groq_models_are_centralized_in_settings():
    settings = get_settings()

    assert settings.groq_model == "openai/gpt-oss-120b"
    assert settings.groq_fast_model == "openai/gpt-oss-20b"


@pytest.mark.asyncio
async def test_structured_gateway_prompt_declares_required_top_level_keys(monkeypatch):
    client = fake_client('{"summary":"structured response","suggestions":[]}')
    monkeypatch.setattr(llm, "get_groq_client", lambda: client)

    await llm.LLMGateway().structured_insights(
        "resume_analysis",
        {"target_role": "Junior Software Engineer"},
        {"summary": "fallback", "suggestions": []},
        required_keys=("summary", "suggestions"),
    )

    prompt = client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
    assert "summary, suggestions" in prompt
    assert "exact key names" in prompt
    assert '"suggestions" value must be an array of objects' in prompt
    assert '"title", "impact", and "action"' in prompt


@pytest.mark.asyncio
async def test_structured_gateway_uses_complex_model_without_network(monkeypatch):
    client = fake_client('{"summary":"structured response"}')
    monkeypatch.setattr(llm, "get_groq_client", lambda: client)

    result = await llm.LLMGateway().structured_insights(
        "resume_analysis",
        {"target_role": "Backend Engineer"},
        {"summary": "fallback"},
    )

    assert result["summary"] == "structured response"
    call = client.chat.completions.create.call_args.kwargs
    assert call["model"] == "openai/gpt-oss-120b"
    assert call["response_format"] == {"type": "json_object"}
    assert call["include_reasoning"] is False
    assert call["max_completion_tokens"] == 4096


@pytest.mark.asyncio
async def test_structured_gateway_propagates_provider_error(monkeypatch):
    client = fake_client("ignored")
    client.chat.completions.create.side_effect = RuntimeError("simulated provider error")
    monkeypatch.setattr(llm, "get_groq_client", lambda: client)
    fallback = {"summary": "fallback"}

    with pytest.raises(llm.AIProviderError):
        await llm.LLMGateway().structured_insights("resume_analysis", {}, fallback)


@pytest.mark.asyncio
async def test_assistant_uses_fast_model_without_network(monkeypatch):
    client = fake_client("assistant response")
    monkeypatch.setattr(assistant_service, "get_groq_client", lambda: client)

    result = await assistant_service.ask_career_ai("How should I prepare?")

    assert result == "assistant response"
    call = client.chat.completions.create.call_args.kwargs
    assert call["model"] == "openai/gpt-oss-20b"
    assert call["include_reasoning"] is False
    assert call["max_completion_tokens"] == 1024


@pytest.mark.asyncio
async def test_resume_generation_uses_complex_model_without_network(monkeypatch):
    client = fake_client(
        '{"summary":"optimized","improved_resume":"Python FastAPI","changes":[]}'
    )
    monkeypatch.setattr(resume_engine, "get_groq_client", lambda: client)

    result = await resume_engine.ResumeEngine().generate_resume(
        resume_text="Python FastAPI",
        target_role="Backend Engineer",
        industry="Technology",
        experience_level="Entry level",
        company_types=["Product"],
        priorities=["ATS keywords"],
    )

    assert result["improved_resume"] == "Python FastAPI"
    call = client.chat.completions.create.call_args.kwargs
    assert call["model"] == "openai/gpt-oss-120b"
    assert call["response_format"] == {"type": "json_object"}
    assert call["include_reasoning"] is False
    assert call["max_completion_tokens"] == 8192
