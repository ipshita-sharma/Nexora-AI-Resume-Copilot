from pydantic import BaseModel, Field


class JobMatchRequest(BaseModel):
    resume_text: str = Field(min_length=1, max_length=50_000)
    job_description: str = Field(min_length=1, max_length=30_000)
    title: str | None = Field(default=None, max_length=255)
    resume_id: str | None = Field(default=None, max_length=255)


class RoadmapStep(BaseModel):
    topic: str
    reason: str
    actions: list[str]
    priority: int


class JobMatchResponse(BaseModel):
    match_id: str | None = None
    title: str | None = None
    match_score: float
    semantic_score: float
    keyword_score: float
    missing_skills: list[str]
    suggested_keywords: list[str]
    roadmap: list[RoadmapStep]
    summary: str
