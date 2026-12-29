import asyncio
import logging

from fastapi import APIRouter, Depends, Header, Request, Response
from google.genai.errors import APIError
from pydantic import ValidationError

from ai.clarifications import SessionExpiredError
from ai.schemas import ClarificationAnswerResponse
from app.auth.dependencies import get_current_user, get_optional_current_user
from app.auth.schemas import UserPublic
from app.config import AI_TIMEOUT_SECONDS
from app.errors import AppError
from app.models import (
    AnalyzeRequest,
    AnalyzeResponse,
    ClarificationAnswerRequest,
    GenerateBriefRequest,
    HealthResponse,
    SessionDetailResponse,
    SessionSummary,
    UnifiedProjectBrief,
    UpdateBriefRequest,
)
from app.rate_limit import enforce_rate_limit
from app.services.ai import (
    analyze,
    answer_clarification_for_actor,
    generate_brief_for_session,
    get_user_session,
    list_user_sessions,
    regenerate_brief_for_actor,
)
from app.services.evidence import enforce_evidence

router = APIRouter()
logger = logging.getLogger(__name__)


def _raise_value_error(err: ValueError) -> None:
    """Map configuration ValueErrors to 503 AI_CONFIG_ERROR and input ValueErrors to 400 BAD_REQUEST."""
    msg = str(err)
    if any(
        token in msg
        for token in (
            "GEMINI_API_KEY",
            "GEMINI_MODEL",
            "GEMINI_REQUEST_TIMEOUT_SECONDS",
        )
    ):
        raise AppError(
            status_code=503,
            code="AI_CONFIG_ERROR",
            message=msg,
        ) from err
    raise AppError(
        status_code=400,
        code="BAD_REQUEST",
        message=msg,
    ) from err


def _raise_ai_upstream_error(err: Exception, context: str, default_message: str) -> None:
    """Log the upstream AI failure and map rate-limit, timeout, and auth/config errors accurately."""
    if isinstance(err, APIError):
        logger.warning(
            "%s upstream Gemini API error (code=%s, status=%s): %s",
            context,
            err.code,
            err.status,
            err.message,
        )
        if err.code == 429 or getattr(err, "status", None) == "RESOURCE_EXHAUSTED":
            raise AppError(
                status_code=429,
                code="AI_RATE_LIMITED",
                message="Upstream AI service rate limit reached. Please wait a moment and try again.",
            ) from err
        if err.code == 504 or getattr(err, "status", None) == "DEADLINE_EXCEEDED":
            raise AppError(
                status_code=504,
                code="AI_TIMEOUT",
                message=f"AI request timed out after {AI_TIMEOUT_SECONDS} seconds.",
            ) from err
        if err.code in (401, 403):
            raise AppError(
                status_code=503,
                code="AI_CONFIG_ERROR",
                message="AI service authentication failed. Please check the backend GEMINI_API_KEY configuration.",
            ) from err
    else:
        logger.warning("%s failed (%s): %s", context, type(err).__name__, err)

    raise AppError(
        status_code=502,
        code="AI_ERROR",
        message=default_message,
    ) from err


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    return HealthResponse(status="ok")


@router.post("/api/analyze", response_model=AnalyzeResponse)
async def analyze_message(
    http_request: Request,
    request: AnalyzeRequest,
    current_user: UserPublic | None = Depends(get_optional_current_user),
) -> AnalyzeResponse:
    enforce_rate_limit(
        http_request,
        scope="ai",
        user_id=current_user.id if current_user else None,
    )

    # 1. Call the AI adapter with configurable timeout; retry once only on invalid schema output
    validated: AnalyzeResponse | None = None
    for attempt in range(2):
        try:
            raw_result = await asyncio.wait_for(
                analyze(request.message), timeout=AI_TIMEOUT_SECONDS
            )
            validated = AnalyzeResponse.model_validate(raw_result)
            break
        except asyncio.TimeoutError:
            raise AppError(
                status_code=504,
                code="AI_TIMEOUT",
                message=f"AI request timed out after {AI_TIMEOUT_SECONDS} seconds.",
            )
        except ValidationError as err:
            logger.warning(
                "POST /api/analyze schema validation failed on attempt %d: %s",
                attempt + 1,
                err,
            )
            if attempt == 1:
                raise AppError(
                    status_code=502,
                    code="AI_ERROR",
                    message="AI service failed or returned an invalid response.",
                )
        except ValueError as err:
            _raise_value_error(err)
        except Exception as err:
            _raise_ai_upstream_error(
                err,
                "POST /api/analyze",
                "AI service failed or returned an invalid response.",
            )

    assert validated is not None

    # 2. Enforce "no evidence, no confirmation"
    verified = enforce_evidence(validated, request.message)

    # 3. Sort questions by priority (1 = highest)
    sorted_questions = sorted(verified.questions, key=lambda q: q.priority)

    # 4. Return the final response
    return AnalyzeResponse(
        items=verified.items,
        questions=sorted_questions,
        checklist=verified.checklist,
    )


@router.post("/api/generate-brief", response_model=UnifiedProjectBrief)
async def generate_brief_endpoint(
    http_request: Request,
    response: Response,
    request: GenerateBriefRequest,
    current_user: UserPublic | None = Depends(get_optional_current_user),
) -> UnifiedProjectBrief:
    enforce_rate_limit(
        http_request,
        scope="ai",
        user_id=current_user.id if current_user else None,
    )

    try:
        brief = await asyncio.wait_for(
            generate_brief_for_session(
                user_id=current_user.id if current_user else None,
                project_request=request.project_request,
                analysis=request.analysis,
            ),
            timeout=AI_TIMEOUT_SECONDS,
        )
        if brief.guest_token:
            response.headers["X-Guest-Token"] = brief.guest_token
        return brief
    except asyncio.TimeoutError as err:
        raise AppError(
            status_code=504,
            code="AI_TIMEOUT",
            message=f"AI request timed out after {AI_TIMEOUT_SECONDS} seconds.",
        ) from err
    except ValueError as err:
        _raise_value_error(err)
    except Exception as err:
        _raise_ai_upstream_error(
            err,
            "POST /api/generate-brief",
            "Brief generation failed due to an upstream AI error.",
        )


@router.post(
    "/api/clarifications/answer", response_model=ClarificationAnswerResponse
)
def answer_clarification_endpoint(
    http_request: Request,
    request: ClarificationAnswerRequest,
    current_user: UserPublic | None = Depends(get_optional_current_user),
    x_guest_token: str | None = Header(default=None, alias="X-Guest-Token"),
) -> ClarificationAnswerResponse:
    enforce_rate_limit(
        http_request,
        scope="clarification",
        user_id=current_user.id if current_user else None,
    )

    guest_token = (
        x_guest_token.strip()
        if x_guest_token and x_guest_token.strip()
        else request.guest_token
    )
    try:
        return answer_clarification_for_actor(
            session_id=request.session_id,
            question_id=request.question_id,
            answer=request.answer,
            user_id=current_user.id if current_user else None,
            guest_token=guest_token,
        )
    except SessionExpiredError as err:
        raise AppError(
            status_code=410,
            code="SESSION_EXPIRED",
            message=str(err),
        ) from err
    except PermissionError as err:
        raise AppError(
            status_code=403,
            code="SESSION_FORBIDDEN",
            message=str(err),
        ) from err
    except KeyError as err:
        raise AppError(
            status_code=404,
            code="NOT_FOUND",
            message=err.args[0] if err.args else "Requested resource was not found.",
        ) from err
    except ValueError as err:
        _raise_value_error(err)


@router.post("/api/generate-brief/updated", response_model=UnifiedProjectBrief)
def generate_updated_brief_endpoint(
    http_request: Request,
    request: UpdateBriefRequest,
    current_user: UserPublic | None = Depends(get_optional_current_user),
    x_guest_token: str | None = Header(default=None, alias="X-Guest-Token"),
) -> UnifiedProjectBrief:
    enforce_rate_limit(
        http_request,
        scope="clarification",
        user_id=current_user.id if current_user else None,
    )

    guest_token = (
        x_guest_token.strip()
        if x_guest_token and x_guest_token.strip()
        else request.guest_token
    )
    try:
        return regenerate_brief_for_actor(
            session_id=request.session_id,
            user_id=current_user.id if current_user else None,
            guest_token=guest_token,
        )
    except SessionExpiredError as err:
        raise AppError(
            status_code=410,
            code="SESSION_EXPIRED",
            message=str(err),
        ) from err
    except PermissionError as err:
        raise AppError(
            status_code=403,
            code="SESSION_FORBIDDEN",
            message=str(err),
        ) from err
    except KeyError as err:
        raise AppError(
            status_code=404,
            code="SESSION_NOT_FOUND",
            message=err.args[0] if err.args else "Clarification session not found.",
        ) from err
    except ValueError as err:
        _raise_value_error(err)


@router.get("/api/sessions", response_model=list[SessionSummary])
def list_sessions_endpoint(
    current_user: UserPublic = Depends(get_current_user),
) -> list[SessionSummary]:
    return list_user_sessions(user_id=current_user.id)


@router.get("/api/sessions/{session_id}", response_model=SessionDetailResponse)
def get_session_endpoint(
    session_id: str,
    current_user: UserPublic = Depends(get_current_user),
) -> SessionDetailResponse:
    try:
        return get_user_session(user_id=current_user.id, session_id=session_id)
    except PermissionError as err:
        raise AppError(
            status_code=403,
            code="SESSION_FORBIDDEN",
            message=str(err),
        ) from err
    except KeyError as err:
        raise AppError(
            status_code=404,
            code="SESSION_NOT_FOUND",
            message=err.args[0] if err.args else "Clarification session not found.",
        ) from err
    except ValueError as err:
        _raise_value_error(err)
