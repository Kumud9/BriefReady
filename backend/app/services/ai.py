import asyncio
from datetime import datetime, timedelta, timezone
import re
import secrets

from ai.brief import generate_project_brief
from ai.clarifications import (
    default_session_store,
    hash_guest_token,
    regenerate_updated_brief,
    submit_clarification_answer,
)
from ai.evidence import verify_evidence
from ai.extraction import extract_requirements
from ai.schemas import (
    ClarificationAnswerResponse,
    ProjectAnalysis,
)
from app.config import get_guest_session_ttl_hours
from app.models import SessionDetailResponse, SessionSummary, UnifiedProjectBrief

_PRIORITY_INT: dict[str, int] = {
    "high": 1,
    "medium": 2,
    "low": 3,
}


def _to_field_slug(text: str, fallback: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug or fallback


def analysis_to_legacy_dict(analysis: ProjectAnalysis) -> dict:
    """Adapt Backend B ProjectAnalysis + ProjectBrief into Backend A's AnalyzeResponse dict."""
    items: list[dict] = []

    for req in analysis.requirements:
        items.append(
            {
                "field": _to_field_slug(req.name, req.category),
                "value": req.name if req.status == "confirmed" else req.description,
                "status": req.status,
                "evidence": req.evidence[0].quote if req.evidence else None,
            }
        )
        for detail in req.unresolved_details:
            items.append(
                {
                    "field": _to_field_slug(detail.detail, req.category),
                    "value": detail.detail if detail.status == "unclear" else None,
                    "status": detail.status,
                    "evidence": (
                        req.evidence[0].quote
                        if detail.status == "unclear" and req.evidence
                        else None
                    ),
                }
            )

    for missing in analysis.missing_information:
        items.append(
            {
                "field": _to_field_slug(missing.name, missing.category),
                "value": None,
                "status": "missing",
                "evidence": None,
            }
        )

    questions = [
        {
            "priority": _PRIORITY_INT.get(q["priority"], 2),
            "text": q["question"],
        }
        for q in analysis.get_clarification_questions()
    ]

    brief = generate_project_brief(analysis)
    checklist = [entry.title for entry in brief.deliverables_checklist]

    return {
        "items": items,
        "questions": questions,
        "checklist": checklist,
    }


async def analyze(message: str) -> dict:
    """Run the production Gemini extraction + evidence verification pipeline."""
    try:
        analysis = await asyncio.to_thread(extract_requirements, message)
    except TimeoutError as exc:
        raise asyncio.TimeoutError(str(exc)) from exc

    return analysis_to_legacy_dict(analysis)


async def generate_brief_for_session(
    user_id: str | None = None,
    project_request: str | None = None,
    analysis: ProjectAnalysis | None = None,
) -> UnifiedProjectBrief:
    """Analyze or verify input, generate a ProjectBrief, and persist an owned (user or guest) session."""
    if analysis is not None:
        if project_request is not None:
            if not project_request.strip():
                raise ValueError("Project request cannot be empty.")
            verified_analysis = verify_evidence(project_request, analysis)
        else:
            verified_analysis = analysis
        brief = generate_project_brief(verified_analysis)
    else:
        try:
            verified_analysis = await asyncio.to_thread(
                extract_requirements, project_request or ""
            )
        except TimeoutError as exc:
            raise asyncio.TimeoutError(str(exc)) from exc
        brief = generate_project_brief(verified_analysis)

    if user_id is not None:
        session = default_session_store.create_session(
            analysis=verified_analysis,
            brief=brief,
            original_request=project_request,
            user_id=user_id,
            owner_type="authenticated",
        )
        return UnifiedProjectBrief(
            **session.current_brief.model_dump(),
            session_type="authenticated",
            guest_token=None,
            expires_at=None,
        )

    guest_token = secrets.token_urlsafe(32)
    ttl_hours = get_guest_session_ttl_hours()
    expires_at = (
        datetime.now(timezone.utc) + timedelta(hours=ttl_hours)
    ).isoformat()
    session = default_session_store.create_session(
        analysis=verified_analysis,
        brief=brief,
        original_request=project_request,
        user_id=None,
        owner_type="guest",
        guest_token_hash=hash_guest_token(guest_token),
        expires_at=expires_at,
    )
    return UnifiedProjectBrief(
        **session.current_brief.model_dump(),
        session_type="guest",
        guest_token=guest_token,
        expires_at=expires_at,
    )


async def generate_brief_for_user(
    user_id: str,
    project_request: str | None = None,
    analysis: ProjectAnalysis | None = None,
) -> UnifiedProjectBrief:
    return await generate_brief_for_session(
        user_id=user_id,
        project_request=project_request,
        analysis=analysis,
    )


def answer_clarification_for_actor(
    session_id: str,
    question_id: str,
    answer: str,
    user_id: str | None = None,
    guest_token: str | None = None,
) -> ClarificationAnswerResponse:
    """Validate and apply a clarification answer after enforcing user or guest ownership."""
    if user_id is not None:
        return submit_clarification_answer(
            question_id=question_id,
            answer=answer,
            session_id=session_id,
            user_id=user_id,
        )
    return submit_clarification_answer(
        question_id=question_id,
        answer=answer,
        session_id=session_id,
        guest_token=guest_token,
        require_guest_token=True,
    )


def regenerate_brief_for_actor(
    session_id: str,
    user_id: str | None = None,
    guest_token: str | None = None,
) -> UnifiedProjectBrief:
    """Regenerate the ProjectBrief after enforcing user or guest ownership."""
    if user_id is not None:
        updated = regenerate_updated_brief(
            session_id=session_id,
            user_id=user_id,
        )
        session_type = "authenticated"
        expires_at = None
    else:
        updated = regenerate_updated_brief(
            session_id=session_id,
            guest_token=guest_token,
            require_guest_token=True,
        )
        session = default_session_store.get_session(session_id)
        session_type = "guest"
        expires_at = session.expires_at

    return UnifiedProjectBrief(
        **updated.model_dump(),
        session_type=session_type,
        guest_token=None,
        expires_at=expires_at,
    )


def list_user_sessions(user_id: str) -> list[SessionSummary]:
    """List persisted authenticated sessions owned by the authenticated user."""
    sessions = default_session_store.list_sessions_for_user(user_id)
    return [
        SessionSummary(
            session_id=s.session_id,
            title=s.current_brief.project_overview.title,
            summary=s.current_brief.project_overview.summary,
            pending_questions_count=len(s.current_brief.clarification_questions),
            confirmed_count=len(s.current_brief.confirmed_requirements),
            created_at=s.created_at,
            updated_at=s.updated_at,
        )
        for s in sessions
    ]


def get_user_session(user_id: str, session_id: str) -> SessionDetailResponse:
    """Retrieve a full owned authenticated session and verify ownership."""
    session = default_session_store.get_session_for_user(session_id, user_id)
    return SessionDetailResponse(
        session_id=session.session_id,
        user_id=session.user_id,
        original_request=session.original_request,
        analysis=session.analysis,
        initial_brief=session.initial_brief,
        current_brief=session.current_brief,
        clarification_history=session.answer_history,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )
