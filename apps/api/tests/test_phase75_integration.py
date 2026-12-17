from __future__ import annotations

from io import BytesIO

import httpx
import pytest
from pypdf import PdfReader
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.api import deps
from app.main import app
from app.models.interview import Interview
from app.models.job_match import JobMatch
from app.models.learning import LearningRecommendation
from app.models.resume import Resume
from app.models.user import User
from app.services.security import users as user_service
from app.services.security.auth import UserContext

ORIGINAL_ID = "synthetic-original-user"
ISOLATED_ID = "synthetic-phase75-user"
ORIGINAL_RESUME_ID = "synthetic-original-resume"
ORIGINAL_INTERVIEW_ID = "synthetic-original-interview"
ORIGINAL_MARKER = "ORIGINAL_PRIVATE_SYNTHETIC_DATA"


async def _create_temp_tables(connection) -> None:
    for table in ("users", "resumes", "job_matches", "interviews", "learning_recommendations"):
        await connection.execute(
            text(f'CREATE TEMP TABLE "{table}" ON COMMIT PRESERVE ROWS AS TABLE public."{table}" WITH NO DATA')
        )
    await connection.execute(
        text(
            """
            CREATE TEMP TABLE ai_quota_windows (
                id VARCHAR(36) PRIMARY KEY,
                scope VARCHAR(16) NOT NULL,
                subject VARCHAR(128) NOT NULL,
                window_start TIMESTAMP NOT NULL,
                request_count INTEGER NOT NULL,
                CONSTRAINT uq_ai_quota_window_scope_subject_start
                    UNIQUE (scope, subject, window_start),
                CONSTRAINT ck_ai_quota_window_count_nonnegative
                    CHECK (request_count >= 0)
            ) ON COMMIT PRESERVE ROWS
            """
        )
    )
    await connection.commit()


async def _seed_isolated_fixture(session: AsyncSession) -> None:
    session.add_all(
        [
            User(id=ORIGINAL_ID, email="original@example.invalid", full_name="Original Synthetic User"),
            User(id=ISOLATED_ID, email=None, full_name=None),
            Resume(
                id=ORIGINAL_RESUME_ID,
                user_id=ORIGINAL_ID,
                filename="original-synthetic-resume.txt",
                raw_text=ORIGINAL_MARKER,
                parsed_sections={},
                extracted_skills=["Python"],
                missing_skills=[],
                missing_keywords=[],
                suggestions=[],
                weak_sections=[],
                ats_score=80,
                semantic_score=80,
                keyword_score=80,
                formatting_score=80,
                grammar_score=80,
            ),
            Interview(
                id=ORIGINAL_INTERVIEW_ID,
                user_id=ORIGINAL_ID,
                role="Synthetic Backend Engineer",
                difficulty="medium",
                interview_type="mixed",
                company_type="startup",
                questions=[],
                transcript=[],
                feedback={},
            ),
            JobMatch(
                id="synthetic-original-match",
                user_id=ORIGINAL_ID,
                resume_id=ORIGINAL_RESUME_ID,
                title="Synthetic Backend Engineer",
                job_description=ORIGINAL_MARKER,
                missing_skills=["Docker"],
                suggested_keywords=[],
                roadmap=[],
                match_score=70,
                semantic_score=70,
                keyword_score=70,
            ),
        ]
    )
    session.add_all(
        [
            LearningRecommendation(
                id=f"synthetic-original-rec-{index}",
                user_id=ORIGINAL_ID,
                topic=f"Original synthetic topic {index}",
                source_type="generated_roadmap",
                priority=(index % 3) + 1,
                reason="Original synthetic fixture",
                actions=[],
            )
            for index in range(17)
        ]
    )
    await session.commit()


def _roadmap_payload(topic_prefix: str) -> dict:
    return {
        "target_role": "Synthetic Backend Engineer",
        "recommendations": [
            {
                "topic": f"{topic_prefix} SQL",
                "priority": 1,
                "reason": "Synthetic database practice",
                "actions": [{"label": "Build a query exercise", "type": "project", "effort": "short"}],
            },
            {
                "topic": f"{topic_prefix} Testing",
                "priority": 2,
                "reason": "Synthetic test coverage practice",
                "actions": [{"label": "Add API tests", "type": "practice", "effort": "medium"}],
            },
        ],
        "weekly_plan": [{"week": 1, "milestone": f"Complete {topic_prefix.lower()} exercises"}],
    }


@pytest.mark.asyncio
async def test_isolated_identity_ownership_roadmap_replacement_and_profile_sync(monkeypatch):
    from app.api.v1 import learning as learning_api
    from app.core.config import get_settings

    monkeypatch.setenv("AI_USER_REQUESTS_PER_MINUTE", "20")
    monkeypatch.setenv("AI_GLOBAL_REQUESTS_PER_MINUTE", "40")
    get_settings.cache_clear()

    contexts = {
        "Bearer original-synthetic-token": UserContext(id=ORIGINAL_ID, email="original@example.invalid"),
        "Bearer isolated-synthetic-token": UserContext(id=ISOLATED_ID),
    }

    async def fake_current_user(request: Request) -> UserContext:
        context = contexts.get(request.headers.get("authorization"))
        if context is None:
            from fastapi import HTTPException

            raise HTTPException(status_code=401, detail="Invalid authentication token")
        return context

    async def fake_profile(_context: UserContext) -> dict[str, str]:
        return {
            "email": "isolated@example.invalid",
            "full_name": "Isolated Synthetic User",
        }

    roadmap_outputs = iter([_roadmap_payload("First"), _roadmap_payload("Second"), {"invalid": True}])

    async def fake_roadmap(self, **_kwargs):
        return next(roadmap_outputs)

    monkeypatch.setattr(user_service, "_fetch_verified_clerk_profile", fake_profile)
    monkeypatch.setattr(learning_api.LearningEngine, "roadmap", fake_roadmap)

    from app.db.session import engine

    async with engine.connect() as connection:
        await _create_temp_tables(connection)
        async with AsyncSession(bind=connection, expire_on_commit=False) as session:
            await _seed_isolated_fixture(session)

            async def override_db():
                yield session

            app.dependency_overrides[deps.get_db] = override_db
            app.dependency_overrides[deps.get_current_user] = fake_current_user
            try:
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                    headers = {"Authorization": "Bearer isolated-synthetic-token"}

                    profile = await client.get("/api/v1/users/me", headers=headers)
                    assert profile.status_code == 200
                    assert profile.json()["email"] == "isolated@example.invalid"

                    forbidden_resume = await client.get(
                        f"/api/v1/resumes/{ORIGINAL_RESUME_ID}", headers=headers
                    )
                    assert forbidden_resume.status_code == 404

                    forbidden_match = await client.post(
                        "/api/v1/job-matches/analyze",
                        headers=headers,
                        json={
                            "title": "Synthetic role",
                            "resume_id": ORIGINAL_RESUME_ID,
                            "resume_text": "Synthetic isolated text",
                            "job_description": "Synthetic isolated description",
                        },
                    )
                    assert forbidden_match.status_code == 404

                    forbidden_feedback = await client.post(
                        f"/api/v1/interviews/{ORIGINAL_INTERVIEW_ID}/feedback",
                        headers=headers,
                    )
                    assert forbidden_feedback.status_code == 404

                    first = await client.post(
                        "/api/v1/learning/roadmap",
                        headers=headers,
                        json={
                            "target_role": "Synthetic Backend Engineer",
                            "resume_skills": ["Python", "SQL"],
                            "missing_skills": ["Testing"],
                            "timeline": "1 Month",
                        },
                    )
                    assert first.status_code == 200
                    assert first.json()["recommendations"][0]["topic"] == "First SQL"

                    second = await client.post(
                        "/api/v1/learning/roadmap",
                        headers=headers,
                        json={
                            "target_role": "Synthetic Backend Engineer",
                            "resume_skills": ["Python", "SQL"],
                            "missing_skills": ["Deployment"],
                            "timeline": "1 Month",
                        },
                    )
                    assert second.status_code == 200
                    assert second.json()["recommendations"][0]["topic"] == "Second SQL"

                    overview = await client.get("/api/v1/analytics/overview", headers=headers)
                    assert overview.status_code == 200
                    assert {item["topic"] for item in overview.json()["recommendations"]} == {
                        "Second SQL",
                        "Second Testing",
                    }

                    report = await client.post("/api/v1/reports/export", headers=headers)
                    assert report.status_code == 200
                    report_text = "\n".join(
                        page.extract_text() or "" for page in PdfReader(BytesIO(report.content)).pages
                    )
                    assert ORIGINAL_MARKER not in report_text
                    assert "Second SQL" in report_text

                    invalid = await client.post(
                        "/api/v1/learning/roadmap",
                        headers=headers,
                        json={"target_role": "Synthetic Backend Engineer"},
                    )
                    assert invalid.status_code == 502
                    assert invalid.json() == {"detail": "AI response validation failed. Please try again."}
            finally:
                app.dependency_overrides.pop(deps.get_db, None)
                app.dependency_overrides.pop(deps.get_current_user, None)

            original_recommendations = (
                await session.execute(
                    select(LearningRecommendation)
                    .where(LearningRecommendation.user_id == ORIGINAL_ID)
                    .order_by(LearningRecommendation.id)
                )
            ).scalars().all()
            isolated_recommendations = (
                await session.execute(
                    select(LearningRecommendation)
                    .where(LearningRecommendation.user_id == ISOLATED_ID)
                    .order_by(LearningRecommendation.id)
                )
            ).scalars().all()

            assert len(original_recommendations) == 17
            assert {item.topic for item in original_recommendations} == {
                f"Original synthetic topic {index}" for index in range(17)
            }
            assert {item.topic for item in isolated_recommendations} == {"Second SQL", "Second Testing"}
    get_settings.cache_clear()
