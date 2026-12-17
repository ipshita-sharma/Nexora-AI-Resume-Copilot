from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class InterviewStartRequest(BaseModel):
    role: str = Field(min_length=1, max_length=180)
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard|senior)$")
    interview_type: str = Field(default="mixed", max_length=60)
    company_type: str = Field(default="startup", max_length=60)
    resume_context: str | None = Field(default=None, max_length=12_000)
    focus_skills: list[str] = Field(default_factory=list, max_length=30)


class InterviewQuestion(BaseModel):
    id: str
    type: str
    question: str
    rubric: list[str]


class InterviewStartResponse(BaseModel):
    interview_id: str | None = None
    role: str
    difficulty: str
    interview_type: str
    company_type: str
    questions: list[InterviewQuestion]
    current_question: InterviewQuestion


class InterviewAnswerRequest(BaseModel):
    interview_id: str | None = Field(default=None, max_length=255)
    question: str = Field(min_length=1, max_length=4_000)
    answer: str = Field(min_length=1, max_length=12_000)
    role: str = Field(min_length=1, max_length=180)
    difficulty: str = "medium"
    transcript: list[dict] = Field(default_factory=list, max_length=50)


class InterviewAnswerResponse(BaseModel):
    score: float = Field(ge=0, le=100)
    communication_score: float = Field(ge=0, le=100)
    technical_score: float = Field(ge=0, le=100)
    confidence_score: float = Field(ge=0, le=100)
    strengths: list[str]
    improvements: list[str]
    follow_up_question: str


class InterviewFeedbackResponse(BaseModel):
    overall_score: float = Field(ge=0, le=100)
    communication_score: float = Field(ge=0, le=100)
    technical_score: float = Field(ge=0, le=100)
    confidence_score: float = Field(ge=0, le=100)
    weak_areas: list[str]
    strengths: list[str]
    improvement_plan: list[str]
    summary: str


class InterviewHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    difficulty: str
    interview_type: str
    company_type: str
    status: str
    current_question_index: int
    question_count: int
    overall_score: float
    communication_score: float
    technical_score: float
    confidence_score: float
    feedback: InterviewFeedbackResponse | None = None
    created_at: datetime
    completed_at: datetime | None = None
