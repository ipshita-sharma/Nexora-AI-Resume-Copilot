from unittest.mock import AsyncMock

import pytest

from app.core.config import get_settings
from app.services.ai.job_matcher import JobDescriptionMatcher
from app.services.ai.learning_engine import LearningEngine
from app.services.ai.llm import LLMGateway
from app.services.ai.resume_analyzer import ResumeAnalyzer

RESUME = """
Summary
Software engineering student building React, Next.js, Python, FastAPI and PostgreSQL applications.
Experience
- Built analytics dashboards with TypeScript and REST APIs.
- Created AI tools with LangChain, embeddings, and Docker.
Education
Computer Science
Skills
React, Next.js, TypeScript, Python, FastAPI, PostgreSQL, SQL, Docker, LangChain, embeddings
"""

JD = """
Build full-stack AI products with React, Next.js, TypeScript, Python, FastAPI, PostgreSQL,
Docker, embeddings, vector search, system design, and strong communication.
"""


@pytest.fixture(autouse=True)
def mock_ai_provider(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "mock")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_resume_analyzer_returns_structured_scores():
    result = await ResumeAnalyzer().analyze(RESUME, "Software Engineer Intern", JD)
    assert 0 <= result["scores"]["ats"] <= 100
    assert "sections" in result
    assert "python" in result["extracted_skills"]


@pytest.mark.asyncio
async def test_job_matcher_detects_missing_skills():
    result = await JobDescriptionMatcher().match(RESUME, JD, "AI Engineering Intern")
    assert 0 <= result["match_score"] <= 100
    assert isinstance(result["roadmap"], list)


@pytest.mark.asyncio
async def test_job_matcher_falls_back_when_provider_roadmap_items_are_strings(monkeypatch):
    malformed = {
        "summary": "Synthetic alignment summary.",
        "roadmap": ["Debugging", "Unit testing"],
    }
    monkeypatch.setattr(LLMGateway, "structured_insights", AsyncMock(return_value=malformed))

    result = await JobDescriptionMatcher().match(RESUME, JD, "AI Engineering Intern")

    assert result["roadmap"]
    assert all({"topic", "reason", "actions", "priority"} <= set(step) for step in result["roadmap"])


@pytest.mark.asyncio
async def test_learning_engine_builds_weekly_plan():
    result = await LearningEngine().roadmap(
        target_role="Software Engineer Intern",
        timeline="2 Weeks",
        resume_context="Built a FastAPI project.",
        resume_skills=["python"],
        missing_skills=["system design"],
        jd_missing_skills=["dbms joins"],
        interview_weak_areas=["quantified impact"],
        resume_weak_sections=["experience"],
        job_match_score=62,
    )
    assert result["recommendations"]
    assert len(result["weekly_plan"]) == 2
    assert result["weekly_plan"][0]["day"] == "Week 1"


@pytest.mark.asyncio
async def test_learning_engine_fallback_has_plan_for_valid_role_without_explicit_gaps():
    result = await LearningEngine().roadmap(
        target_role="Backend Engineer",
        timeline="2 Weeks",
        resume_context="Built and deployed a FastAPI service.",
        resume_skills=["python", "fastapi"],
        missing_skills=[],
        jd_missing_skills=[],
        interview_weak_areas=[],
        resume_weak_sections=[],
        job_match_score=86,
    )
    assert result["recommendations"]
    assert len(result["weekly_plan"]) == 2
