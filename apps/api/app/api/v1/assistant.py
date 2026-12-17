from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import CurrentUser
from app.services.ai.assistant_service import ask_career_ai

router = APIRouter()


class AssistantRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4_000)
    resume_text: str = Field(default="", max_length=50_000)


@router.post("/assistant")
async def assistant_chat(payload: AssistantRequest, _current_user: CurrentUser):

    response = await ask_career_ai(payload.message, payload.resume_text)

    return {
        "response": response
    }
