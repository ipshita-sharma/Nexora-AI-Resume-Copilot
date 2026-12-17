from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ScoreBreakdown, Suggestion


class ResumeAnalyzeResponse(BaseModel):
    resume_id: str | None = None
    filename: str | None = None
    target_role: str | None = None

    resume_text: str | None = None

    sections: dict[str, str]
    extracted_skills: list[str]
    missing_skills: list[str]
    missing_keywords: list[str]
    weak_sections: list[str]
    scores: ScoreBreakdown
    suggestions: list[Suggestion]
    summary: str


class ResumeGenerateRequest(BaseModel):
    resume_text: str = Field(min_length=1, max_length=50_000)
    target_role: str = Field(default="", max_length=180)
    industry: str = Field(default="", max_length=180)
    experience_level: str = Field(default="", max_length=80)
    company_types: list[str] = Field(default_factory=list, max_length=20)
    priorities: list[str] = Field(default_factory=list, max_length=20)
    job_description: str = Field(default="", max_length=30_000)


class ResumeExportRequest(BaseModel):
    resume: str = Field(min_length=1, max_length=50_000)


class ResumeHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str | None = None
    target_role: str | None = None
    ats_score: float
    semantic_score: float
    keyword_score: float
    formatting_score: float
    grammar_score: float
    extracted_skills: list[str]
    missing_skills: list[str]
    created_at: datetime
