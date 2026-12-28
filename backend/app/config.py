import os

from ai.config import settings

GEMINI_API_KEY = settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = settings.GEMINI_MODEL or os.getenv("GEMINI_MODEL", "")
AI_TIMEOUT_SECONDS = int(
    os.getenv(
        "AI_TIMEOUT_SECONDS",
        str(max(1, int(settings.GEMINI_REQUEST_TIMEOUT_SECONDS))),
    )
)

_ALLOWED_JWT_ALGORITHMS = {"HS256", "HS384", "HS512"}


def get_guest_session_ttl_hours() -> float:
    raw = os.getenv("GUEST_SESSION_TTL_HOURS", "24.0")
    val = float(raw)
    if val <= 0:
        raise ValueError("GUEST_SESSION_TTL_HOURS must be greater than 0.")
    return val


def get_rate_limit_settings() -> tuple[bool, int, int]:
    """Return (enabled, ai_requests_per_min, clarification_requests_per_min)."""
    enabled = os.getenv("RATE_LIMIT_ENABLED", "true").strip().lower() not in {
        "0",
        "false",
        "no",
        "off",
    }
    ai_rpm = max(1, int(os.getenv("RATE_LIMIT_AI_PER_MINUTE", "20")))
    clarify_rpm = max(
        1, int(os.getenv("RATE_LIMIT_CLARIFICATION_PER_MINUTE", "60"))
    )
    return enabled, ai_rpm, clarify_rpm


def get_allowed_origins() -> list[str]:
    """Parse allowed CORS origins from FRONTEND_ORIGIN without permitting wildcard + credentials."""
    raw = os.getenv("FRONTEND_ORIGIN", settings.FRONTEND_ORIGIN)
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    if "*" in origins:
        raise ValueError(
            "Wildcard '*' cannot be used in FRONTEND_ORIGIN with credentialed CORS requests."
        )
    return origins or ["http://localhost:5173"]


FRONTEND_ORIGIN = settings.FRONTEND_ORIGIN
ALLOWED_ORIGINS = get_allowed_origins()


def get_jwt_settings() -> tuple[str, str, int]:
    """Return validated (secret_key, algorithm, expire_minutes) from environment."""
    secret = (
        os.getenv("JWT_SECRET_KEY") or settings.JWT_SECRET_KEY or ""
    ).strip()
    if len(secret.encode("utf-8")) < 32:
        raise ValueError(
            "JWT_SECRET_KEY must be set in the environment and be at least 32 bytes long."
        )

    algorithm = (
        os.getenv("JWT_ALGORITHM") or settings.JWT_ALGORITHM or "HS256"
    ).strip()
    if algorithm not in _ALLOWED_JWT_ALGORITHMS:
        raise ValueError(
            f"Unsupported JWT_ALGORITHM '{algorithm}'. Allowed: {sorted(_ALLOWED_JWT_ALGORITHMS)}."
        )

    raw_expire = os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES")
    expire_minutes = (
        int(raw_expire)
        if raw_expire is not None
        else settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES
    )
    if expire_minutes <= 0:
        raise ValueError("JWT_ACCESS_TOKEN_EXPIRE_MINUTES must be positive.")

    return secret, algorithm, expire_minutes
