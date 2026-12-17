import json
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import desc, select
from starlette.background import BackgroundTask

from app.api.deps import CurrentUser, DbSession
from app.models.resume import Resume
from app.schemas.resume import (
    ResumeAnalyzeResponse,
    ResumeExportRequest,
    ResumeGenerateRequest,
    ResumeHistoryItem,
)
from app.services.ai.quota import reserve_ai_quota
from app.services.ai.resume_analyzer import ResumeAnalyzer
from app.services.ai.resume_engine import ResumeEngine
from app.services.ai.resume_parser import parse_resume_file
from app.services.docx_exporter import export_resume_docx
from app.services.security.users import ensure_user
from app.services.storage.provider import StorageProvider

router = APIRouter()

@router.post("/extract")
async def extract_resume(_current_user: CurrentUser, file: UploadFile = File(...)):  # noqa: B008 - FastAPI dependency marker.
    text, _, _ = await parse_resume_file(file)
    return {"text": text}

@router.post("/generate")
async def generate_resume(payload: ResumeGenerateRequest, current_user: CurrentUser, db: DbSession):
    await reserve_ai_quota(db, current_user.id)
    return await ResumeEngine().generate_resume(
        resume_text=payload.resume_text,
        target_role=payload.target_role,
        industry=payload.industry,
        experience_level=payload.experience_level,
        company_types=payload.company_types,
        priorities=payload.priorities,
        job_description=payload.job_description,
    )

@router.post("/export")
async def export_resume(payload: ResumeExportRequest, _current_user: CurrentUser):
    content = payload.resume

    try:
        parsed = json.loads(content)
        if isinstance(parsed, dict):
            content = parsed.get("improved_resume", content)
    except (TypeError, json.JSONDecodeError):
        pass

    if not isinstance(content, str) or not content.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Resume content is required",
        )
    export_dir = Path("exports")
    export_dir.mkdir(parents=True, exist_ok=True)
    file_path = export_dir / f"{uuid4()}_resume.docx"
    try:
        export_resume_docx(content, str(file_path))
    except Exception:
        file_path.unlink(missing_ok=True)
        raise
    return FileResponse(
        file_path,
        filename="AI_Optimized_Resume.docx",
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        background=BackgroundTask(file_path.unlink, missing_ok=True),
    )

@router.post("/analyze", response_model=ResumeAnalyzeResponse)
async def analyze_resume(
    current_user: CurrentUser,
    db: DbSession,
    file: UploadFile | None = File(default=None),  # noqa: B008 - FastAPI dependency marker.
    resume_text: str | None = Form(default=None, max_length=50_000),
    target_role: str | None = Form(default=None, max_length=180),
    job_description: str | None = Form(default=None, max_length=30_000),
):
    user = await ensure_user(db, current_user)
    text, filename, content = await parse_resume_file(file, resume_text)
    if not text:
        raise HTTPException(status_code=400, detail="Upload a readable PDF or provide resume_text.")

    await reserve_ai_quota(db, user.id)
    analysis = await ResumeAnalyzer().analyze(text, target_role=target_role, job_description=job_description)

    # Persist the upload only after AI parsing/validation succeeds so failed
    # analyses cannot leave an unreferenced storage artifact behind.
    storage_url = None
    if content and filename:
        storage_url = await StorageProvider().save_bytes(content, filename)

    resume = Resume(
        user_id=user.id,
        filename=filename,
        storage_url=storage_url,
        target_role=target_role or user.target_role,
        raw_text=text,
        parsed_sections=analysis["sections"],
        extracted_skills=analysis["extracted_skills"],
        missing_skills=analysis["missing_skills"],
        missing_keywords=analysis["missing_keywords"],
        weak_sections=analysis["weak_sections"],
        suggestions=analysis["suggestions"],
        ats_score=analysis["scores"]["ats"],
        semantic_score=analysis["scores"]["semantic"],
        keyword_score=analysis["scores"]["keyword"],
        formatting_score=analysis["scores"]["formatting"],
        grammar_score=analysis["scores"]["grammar"],
    )
    db.add(resume)
    await db.commit()
    await db.refresh(resume)

    return {
    "resume_id": resume.id,
    "filename": filename,
    "target_role": resume.target_role,
    "resume_text": text,
    **analysis,
}


@router.get("/history", response_model=list[ResumeHistoryItem])
async def history(current_user: CurrentUser, db: DbSession):
    await ensure_user(db, current_user)
    result = await db.execute(
        select(Resume).where(Resume.user_id == current_user.id).order_by(desc(Resume.created_at)).limit(30)
    )
    return result.scalars().all()


@router.get("/{resume_id}", response_model=ResumeAnalyzeResponse)
async def get_resume(resume_id: str, current_user: CurrentUser, db: DbSession):
    resume = await db.get(Resume, resume_id)
    if not resume or resume.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Resume not found")
    return {
        "resume_id": resume.id,
        "filename": resume.filename,
        "target_role": resume.target_role,
        "resume_text": resume.raw_text,
        "sections": resume.parsed_sections,
        "extracted_skills": resume.extracted_skills,
        "missing_skills": resume.missing_skills,
        "missing_keywords": resume.missing_keywords,
        "weak_sections": resume.weak_sections,
        "scores": {
            "ats": resume.ats_score,
            "semantic": resume.semantic_score,
            "keyword": resume.keyword_score,
            "formatting": resume.formatting_score,
            "grammar": resume.grammar_score,
        },
        "suggestions": resume.suggestions,
        "summary": "Stored resume analysis.",
    }
