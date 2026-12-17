from fastapi import APIRouter
from pydantic import ValidationError

from app.api.deps import CurrentUser, DbSession
from app.schemas.learning import LearningRoadmapRequest, LearningRoadmapResponse
from app.services.ai.learning_engine import LearningEngine
from app.services.ai.llm import AIResponseError
from app.services.ai.quota import reserve_ai_quota
from app.services.persistence.learning import replace_learning_recommendations
from app.services.security.users import ensure_user

router = APIRouter()


@router.post("/roadmap", response_model=LearningRoadmapResponse)
async def roadmap(payload: LearningRoadmapRequest, current_user: CurrentUser, db: DbSession):
    user = await ensure_user(db, current_user)
    user_id = user.id
    # ensure_user may have opened a read transaction; recommendation replacement
    # starts only after AI generation and validation have completed.
    await db.rollback()
    await reserve_ai_quota(db, user_id)
    result = await LearningEngine().roadmap(
    target_role=payload.target_role,
    timeline=payload.timeline,
    resume_context=payload.resume_context,

    resume_skills=payload.resume_skills,
    missing_skills=payload.missing_skills,
    jd_missing_skills=payload.jd_missing_skills,

    interview_weak_areas=payload.interview_weak_areas,
    resume_weak_sections=payload.resume_weak_sections,

    job_match_score=payload.job_match_score,
)
    try:
        validated = LearningRoadmapResponse.model_validate(result)
    except ValidationError as exc:
        raise AIResponseError("Generated roadmap failed validation") from exc

    await replace_learning_recommendations(
        db,
        user_id,
        [recommendation.model_dump() for recommendation in validated.recommendations],
    )
    return validated.model_dump()
