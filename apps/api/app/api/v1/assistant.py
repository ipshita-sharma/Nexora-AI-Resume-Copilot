from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import CurrentUser, DbSession
from app.services.ai.assistant_service import ask_career_ai
from app.services.ai.quota import reserve_ai_quota

router = APIRouter()


class AssistantRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4_000)
    resume_text: str = Field(default="", max_length=50_000)


@router.post("/assistant")
async def assistant_chat(payload: AssistantRequest, current_user: CurrentUser, db: DbSession):
    await reserve_ai_quota(db, current_user.id)

    response = await ask_career_ai(payload.message, payload.resume_text)

    return {
        "response": response
    }
