from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.learning import LearningRecommendation
from app.models.user import User


async def replace_learning_recommendations(
    db: AsyncSession,
    user_id: str,
    recommendations: list[dict],
) -> None:
    """Replace one user's roadmap under a row lock and one transaction."""
    async with db.begin():
        locked_user = await db.execute(
            select(User).where(User.id == user_id).with_for_update()
        )
        if locked_user.scalar_one_or_none() is None:
            raise ValueError("User not found")

        await db.execute(
            delete(LearningRecommendation).where(LearningRecommendation.user_id == user_id)
        )
        for recommendation in recommendations:
            db.add(
                LearningRecommendation(
                    user_id=user_id,
                    topic=recommendation["topic"],
                    source_type="generated_roadmap",
                    priority=recommendation["priority"],
                    reason=recommendation["reason"],
                    actions=recommendation["actions"],
                )
            )
