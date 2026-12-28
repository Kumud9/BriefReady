from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
from threading import Lock
from typing import Any
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
import jwt

from ai.config import settings
from app.auth.schemas import UserPublic
from app.config import get_jwt_settings
from app.errors import AppError

_PASSWORD_HASHER = PasswordHasher()
# Precomputed Argon2 hash used to equalize verification work when email is unknown.
_DUMMY_PASSWORD_HASH = _PASSWORD_HASHER.hash("briefready-dummy-verification-secret")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2 hash."""
    try:
        return _PASSWORD_HASHER.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def create_access_token(
    user: UserPublic,
    expires_delta: timedelta | None = None,
) -> tuple[str, int, str]:
    """Create a signed JWT access token and return (token, expires_in_seconds, expires_at_iso)."""
    try:
        secret, algorithm, default_minutes = get_jwt_settings()
    except ValueError as exc:
        raise AppError(
            status_code=500,
            code="AUTH_CONFIG_ERROR",
            message=str(exc),
        ) from exc

    delta = expires_delta or timedelta(minutes=default_minutes)
    now = _utc_now()
    expires_at = now + delta
    payload: dict[str, Any] = {
        "sub": user.id,
        "email": str(user.email),
        "name": user.name,
        "type": "access",
        "jti": uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, secret, algorithm=algorithm)
    expires_in = max(1, int(delta.total_seconds()))
    return token, expires_in, expires_at.isoformat()


def decode_access_token(token: str) -> dict[str, Any]:
    """Validate and decode a signed JWT access token."""
    try:
        secret, algorithm, _ = get_jwt_settings()
    except ValueError as exc:
        raise AppError(
            status_code=500,
            code="AUTH_CONFIG_ERROR",
            message=str(exc),
        ) from exc

    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[algorithm],
            options={"require": ["sub", "exp", "iat"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AppError(
            status_code=401,
            code="TOKEN_EXPIRED",
            message="Authentication token has expired.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise AppError(
            status_code=401,
            code="INVALID_TOKEN",
            message="Authentication token is invalid.",
        ) from exc

    if payload.get("type") != "access" or not payload.get("sub"):
        raise AppError(
            status_code=401,
            code="INVALID_TOKEN",
            message="Authentication token payload is invalid.",
        )
    return payload


class UserStore:
    """Thread-safe SQLite repository for user accounts."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._lock = Lock()
        self._db_path = Path(db_path or settings.SESSION_DB_PATH)
        self._init_db()

    def set_db_path(self, db_path: str | Path) -> None:
        """Switch the backing SQLite database path and ensure schema exists."""
        with self._lock:
            self._db_path = Path(db_path)
            self._init_db_unlocked()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_db(self) -> None:
        with self._lock:
            self._init_db_unlocked()

    def _init_db_unlocked(self) -> None:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_users_email
                ON users (email)
                """
            )

    def ensure_initialized(self) -> None:
        self._init_db()

    @staticmethod
    def _row_to_user(row: sqlite3.Row) -> UserPublic:
        return UserPublic(
            id=row["id"],
            name=row["name"],
            email=row["email"],
            created_at=row["created_at"],
        )

    def create_user(
        self,
        name: str,
        email: str,
        password: str,
    ) -> UserPublic:
        normalized_email = email.strip().lower()
        cleaned_name = " ".join(name.split()).strip()
        user_id = f"usr_{uuid4().hex[:16]}"
        created_at = _utc_now().isoformat()
        pw_hash = hash_password(password)

        with self._lock:
            self._init_db_unlocked()
            try:
                with self._connect() as conn:
                    existing = conn.execute(
                        "SELECT id FROM users WHERE email = ?",
                        (normalized_email,),
                    ).fetchone()
                    if existing is not None:
                        raise AppError(
                            status_code=409,
                            code="EMAIL_ALREADY_REGISTERED",
                            message="An account with this email already exists.",
                        )
                    conn.execute(
                        """
                        INSERT INTO users (id, name, email, password_hash, created_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            user_id,
                            cleaned_name,
                            normalized_email,
                            pw_hash,
                            created_at,
                        ),
                    )
            except sqlite3.IntegrityError as exc:
                raise AppError(
                    status_code=409,
                    code="EMAIL_ALREADY_REGISTERED",
                    message="An account with this email already exists.",
                ) from exc

        return UserPublic(
            id=user_id,
            name=cleaned_name,
            email=normalized_email,
            created_at=created_at,
        )

    def authenticate_user(
        self, email: str, password: str
    ) -> UserPublic | None:
        normalized_email = email.strip().lower()
        with self._lock:
            self._init_db_unlocked()
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT * FROM users WHERE email = ?",
                    (normalized_email,),
                ).fetchone()

        if row is None:
            verify_password(password, _DUMMY_PASSWORD_HASH)
            return None

        if not verify_password(password, row["password_hash"]):
            return None

        return self._row_to_user(row)

    def get_user_by_id(self, user_id: str) -> UserPublic | None:
        if not user_id or not user_id.strip():
            return None
        with self._lock:
            self._init_db_unlocked()
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT id, name, email, created_at FROM users WHERE id = ?",
                    (user_id.strip(),),
                ).fetchone()
        return self._row_to_user(row) if row is not None else None

    def clear(self) -> None:
        with self._lock:
            self._init_db_unlocked()
            with self._connect() as conn:
                conn.execute("DELETE FROM users")


default_user_store = UserStore()
