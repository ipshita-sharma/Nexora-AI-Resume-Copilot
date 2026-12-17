from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from sqlalchemy import desc, select

from app.api.deps import CurrentUser, DbSession
from app.models.interview import Interview
from app.schemas.interview import (
    InterviewAnswerRequest,
    InterviewAnswerResponse,
    InterviewFeedbackResponse,
    InterviewHistoryItem,
    InterviewStartRequest,
    InterviewStartResponse,
)
from app.services.ai.interview_engine import InterviewEngine
from app.services.ai.quota import reserve_ai_quota
from app.services.security.users import ensure_user

router = APIRouter()


def _append_transcript_turn(transcript: list[dict] | None, turn: dict) -> list[dict]:
    """Return a new transcript list so SQLAlchemy persists JSON updates."""
    return [*(transcript or []), turn]


@router.post("/start", response_model=InterviewStartResponse)
async def start_interview(payload: InterviewStartRequest, current_user: CurrentUser, db: DbSession):
    user = await ensure_user(db, current_user)
    await reserve_ai_quota(db, user.id)
    result = await InterviewEngine().start(
        role=payload.role,
        difficulty=payload.difficulty,
        interview_type=payload.interview_type,
        company_type=payload.company_type,
        resume_context=payload.resume_context,
        focus_skills=payload.focus_skills,
    )
    interview = Interview(
        user_id=user.id,
        role=payload.role,
        difficulty=payload.difficulty,
        interview_type=payload.interview_type,
        company_type=payload.company_type,
        questions=result["questions"],
        transcript=[],
    )
    db.add(interview)
    await db.commit()
    await db.refresh(interview)
    return {"interview_id": interview.id, **result}


@router.post("/answer", response_model=InterviewAnswerResponse)
async def answer_question(payload: InterviewAnswerRequest, current_user: CurrentUser, db: DbSession):
    await ensure_user(db, current_user)
    interview = None
    if payload.interview_id:
        interview = await db.get(Interview, payload.interview_id)
        if not interview or interview.user_id != current_user.id:
            raise HTTPException(status_code=404, detail="Interview not found")
        if interview.status == "completed":
            raise HTTPException(status_code=409, detail="Interview is already completed")
        for turn in interview.transcript or []:
            if turn.get("question") == payload.question and turn.get("answer") == payload.answer:
                existing_feedback = turn.get("feedback")
                if isinstance(existing_feedback, dict):
                    return existing_feedback

    await reserve_ai_quota(db, current_user.id)
    result = await InterviewEngine().evaluate_answer(
        question=payload.question,
        answer=payload.answer,
        role=payload.role,
        difficulty=payload.difficulty,
        transcript=payload.transcript,
    )
    if interview:
        transcript = _append_transcript_turn(
            interview.transcript,
            {
                "question": payload.question,
                "answer": payload.answer,
                "score": result.get("score", 0),
                "feedback": result,
                "created_at": datetime.now(UTC).isoformat(),
            },
        )
        interview.transcript = transcript
        question_count = len(interview.questions or [])
        interview.current_question_index = min(
            max(0, question_count - 1),
            interview.current_question_index + 1,
        )
        if question_count and interview.current_question_index >= question_count - 1:
            interview.status = "awaiting_feedback"
        interview.overall_score = result.get("score", interview.overall_score)
        interview.communication_score = result.get("communication_score", interview.communication_score)
        interview.technical_score = result.get("technical_score", interview.technical_score)
        interview.confidence_score = result.get("confidence_score", interview.confidence_score)
        await db.commit()
    return result


@router.post("/{interview_id}/feedback", response_model=InterviewFeedbackResponse)
async def final_feedback(interview_id: str, current_user: CurrentUser, db: DbSession):
    interview = await db.get(Interview, interview_id)
    if not interview or interview.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Interview not found")
    if interview.status == "completed" and interview.feedback:
        return interview.feedback
    if not interview.transcript:
        raise HTTPException(status_code=400, detail="Submit at least one answer before completing the interview")
    await reserve_ai_quota(db, current_user.id)
    feedback = await InterviewEngine().final_feedback(interview.transcript or [], interview.role)
    interview.feedback = feedback
    interview.status = "completed"
    interview.completed_at = datetime.now(UTC).replace(tzinfo=None)
    interview.overall_score = feedback.get("overall_score", interview.overall_score)
    interview.communication_score = feedback.get("communication_score", interview.communication_score)
    interview.technical_score = feedback.get("technical_score", interview.technical_score)
    interview.confidence_score = feedback.get("confidence_score", interview.confidence_score)
    await db.commit()
    return feedback


@router.get("/history", response_model=list[InterviewHistoryItem])
async def interview_history(current_user: CurrentUser, db: DbSession):
    result = await db.execute(
        select(Interview)
        .where(Interview.user_id == current_user.id)
        .order_by(desc(Interview.created_at))
        .limit(30)
    )
    interviews = result.scalars().all()
    return [
        {
            "id": interview.id,
            "role": interview.role,
            "difficulty": interview.difficulty,
            "interview_type": interview.interview_type,
            "company_type": interview.company_type,
            "status": interview.status,
            "current_question_index": interview.current_question_index,
            "question_count": len(interview.questions or []),
            "overall_score": max(0.0, min(100.0, interview.overall_score or 0.0)),
            "communication_score": max(0.0, min(100.0, interview.communication_score or 0.0)),
            "technical_score": max(0.0, min(100.0, interview.technical_score or 0.0)),
            "confidence_score": max(0.0, min(100.0, interview.confidence_score or 0.0)),
            "feedback": interview.feedback or None,
            "created_at": interview.created_at,
            "completed_at": interview.completed_at,
        }
        for interview in interviews
    ]
