from pydantic import BaseModel, Field


class LearningRoadmapRequest(BaseModel):
    target_role: str = Field(min_length=1, max_length=180)
    timeline: str = Field(default="1 Month", max_length=60)

    resume_context: str | None = Field(default=None, max_length=12_000)

    resume_skills: list[str] = Field(default_factory=list, max_length=50)
    missing_skills: list[str] = Field(default_factory=list, max_length=50)
    jd_missing_skills: list[str] = Field(default_factory=list, max_length=50)

    interview_weak_areas: list[str] = Field(default_factory=list, max_length=50)
    resume_weak_sections: list[str] = Field(default_factory=list, max_length=50)

    job_match_score: float | None = None


class LearningAction(BaseModel):
    label: str
    type: str
    effort: str


class LearningRecommendationOut(BaseModel):
    topic: str
    priority: int
    reason: str
    actions: list[LearningAction]


class LearningRoadmapResponse(BaseModel):
    target_role: str
    recommendations: list[LearningRecommendationOut]
    weekly_plan: list[dict]
