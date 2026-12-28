import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

_BASE_DIR = Path(__file__).resolve().parent.parent


class Settings:
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL")
    SESSION_DB_PATH = os.getenv(
        "BRIEFREADY_DB_PATH",
        str(_BASE_DIR / "data" / "briefready_sessions.db"),
    )

    # HTTP request timeout in seconds for each live Gemini API call (default 60s).
    GEMINI_REQUEST_TIMEOUT_SECONDS = float(
        os.getenv("GEMINI_REQUEST_TIMEOUT_SECONDS", "60.0")
    )

    # CORS & authentication configuration
    FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")
    JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES = int(
        os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "60")
    )

    # Configurable live evaluation pacing & retry settings.
    # Note: actual RPM/TPM quotas vary by Gemini project, model, and account tier.
    EVALUATION_REQUEST_INTERVAL_SECONDS = float(
        os.getenv("EVALUATION_REQUEST_INTERVAL_SECONDS", "4.5")
    )
    EVALUATION_MAX_RETRIES = int(os.getenv("EVALUATION_MAX_RETRIES", "3"))
    EVALUATION_BASE_BACKOFF_SECONDS = float(
        os.getenv("EVALUATION_BASE_BACKOFF_SECONDS", "5.0")
    )
    EVALUATION_MAX_BACKOFF_SECONDS = float(
        os.getenv("EVALUATION_MAX_BACKOFF_SECONDS", "60.0")
    )

    def validate(self):
        api_key = self.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError(
                "GEMINI_API_KEY is missing from the .env file."
            )
        model = self.GEMINI_MODEL or os.getenv("GEMINI_MODEL")
        if not model:
            raise ValueError(
                "GEMINI_MODEL is missing from the .env file."
            )
        if self.GEMINI_REQUEST_TIMEOUT_SECONDS <= 0:
            raise ValueError(
                "GEMINI_REQUEST_TIMEOUT_SECONDS must be greater than 0."
            )
        self.GEMINI_API_KEY = api_key
        self.GEMINI_MODEL = model


settings = Settings()
