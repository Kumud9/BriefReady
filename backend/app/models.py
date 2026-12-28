from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints, model_validator

from ai.schemas import (
    ClarificationAnswerRecord,
    ProjectAnalysis,
    ProjectBrief,
)


class HealthResponse(BaseModel):
    status: str = "ok"


class AnalyzeRequest(BaseModel):
    message: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=5000),
    ]


class BriefItem(BaseModel):
    field: str
    value: Optional[str] = None
    status: Literal["confirmed", "unclear", "missing"]
    evidence: Optional[str] = None


class Question(BaseModel):
    priority: int = Field(ge=1)
    text: str


class AnalyzeResponse(BaseModel):
    items: list[BriefItem]
    questions: list[Question]
    checklist: list[str]


class GenerateBriefRequest(BaseModel):
    project_request: str | None = Field(
        default=None, min_length=5, max_length=15000
    )
    analysis: ProjectAnalysis | None = None

    @model_validator(mode="after")
    def validate_inputs(self):
        if self.analysis is None and (
            self.project_request is None or not self.project_request.strip()
        ):
            raise ValueError(
                "Either 'project_request' or 'analysis' must be provided."
            )
        return self


class UnifiedProjectBrief(ProjectBrief):
    """ProjectBrief extended with guest/authenticated session metadata."""

    session_type: Literal["guest", "authenticated"] = "guest"
    guest_token: str | None = None
    expires_at: str | None = None


class ClarificationAnswerRequest(BaseModel):
    session_id: str = Field(min_length=1)
    question_id: str = Field(min_length=1)
    answer: str
    guest_token: str | None = None


class UpdateBriefRequest(BaseModel):
    session_id: str = Field(min_length=1)
    guest_token: str | None = None


class SessionSummary(BaseModel):
    session_id: str
    title: str
    summary: str
    pending_questions_count: int
    confirmed_count: int
    created_at: str
    updated_at: str


class SessionDetailResponse(BaseModel):
    session_id: str
    user_id: str | None = None
    original_request: str | None = None
    analysis: ProjectAnalysis
    initial_brief: ProjectBrief
    current_brief: ProjectBrief
    clarification_history: list[ClarificationAnswerRecord] = Field(
        default_factory=list
    )
    created_at: str
    updated_at: str
