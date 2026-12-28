from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import secrets
import sqlite3
from threading import Lock
from uuid import uuid4

from ai.brief import generate_project_brief
from ai.config import settings
from ai.schemas import (
    ClarificationAnswerRecord,
    ClarificationAnswerResponse,
    ClarificationAnswerStatus,
    ClarificationEvidence,
    ClarificationQuestionItem,
    MissingInformation,
    ProjectAnalysis,
    ProjectBrief,
    Requirement,
    UnresolvedDetail,
)

_NON_INFORMATIVE_ANSWERS = {
    "i don't know",
    "i do not know",
    "don't know",
    "dont know",
    "not sure",
    "unsure",
    "undecided",
    "tbd",
    "to be decided",
    "to be determined",
    "unknown",
    "n/a",
    "na",
    "no idea",
    "haven't decided",
    "havent decided",
    "will decide later",
    "skip",
}

_VAGUE_ANSWERS = {
    "soon",
    "asap",
    "as soon as possible",
    "urgently",
    "quickly",
    "fast",
    "later",
    "eventually",
    "shortly",
    "modern",
    "nice",
    "good",
    "standard",
    "normal",
    "default",
    "whatever",
    "whatever works",
    "up to you",
    "anything",
    "any",
    "maybe",
    "possibly",
    "probably",
    "ok",
    "okay",
    "fine",
}

_DATE_OR_TIMEFRAME_PATTERNS = [
    re.compile(r"\b\d{4}-\d{1,2}-\d{1,2}\b"),
    re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b"),
    re.compile(
        r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
        r"nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b\d{1,2}(?:st|nd|rd|th)?\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|"
        r"apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
        r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?:,?\s+\d{4})?\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bq[1-4]\s*\d{4}\b", re.IGNORECASE),
    re.compile(
        r"\b\d+\s+(?:business\s+)?(?:day|days|week|weeks|month|months|year|years)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:end\s+of\s+(?:this|next)\s+(?:week|month|quarter|year)|"
        r"end\s+of\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
        r"jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
        r"nov(?:ember)?|dec(?:ember)?))\b",
        re.IGNORECASE,
    ),
]


def _normalize(text: str) -> str:
    return " ".join(text.lower().split()).strip(" .!")


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_deadline_question(question_text: str, target_name: str, category: str) -> bool:
    if category == "deadline":
        return True
    combined = f"{question_text} {target_name}".lower()
    return any(
        token in combined
        for token in ("delivery date", "deadline", "launch date", "target date")
    )


def _is_provider_or_tech_question(question_text: str, target_name: str) -> bool:
    combined = f"{question_text} {target_name}".lower()
    return any(
        token in combined
        for token in ("provider", "gateway", "technology", "framework", "database", "platform")
    )


def validate_clarification_answer(
    question_text: str,
    answer: str,
    target_name: str = "",
    category: str = "other",
) -> tuple[ClarificationAnswerStatus, str, str | None]:
    """Validate whether a clarification answer sufficiently resolves the question."""

    cleaned = answer.strip()
    if not cleaned:
        raise ValueError("Clarification answer cannot be empty.")

    normalized = _normalize(cleaned)

    if normalized in _NON_INFORMATIVE_ANSWERS or any(
        phrase in normalized
        for phrase in (
            "don't know",
            "do not know",
            "not sure yet",
            "haven't decided",
            "will decide later",
        )
    ):
        return (
            "unresolved",
            "The client indicated the answer is not yet decided.",
            question_text,
        )

    if _is_deadline_question(question_text, target_name, category):
        has_concrete_timeframe = any(
            pattern.search(cleaned) for pattern in _DATE_OR_TIMEFRAME_PATTERNS
        )
        if has_concrete_timeframe:
            return (
                "answered",
                "Provided a concrete target date or measurable delivery timeframe.",
                None,
            )
        return (
            "needs_follow_up",
            "The answer does not specify a concrete date or measurable timeframe.",
            (
                "Please provide a specific target date or measurable timeframe "
                "(for example, November 30, 2026 or within 6 weeks)."
            ),
        )

    if normalized in _VAGUE_ANSWERS:
        if _is_provider_or_tech_question(question_text, target_name):
            return (
                "needs_follow_up",
                "The answer is too vague to identify a concrete provider or technology.",
                (
                    "Please specify the exact provider, service, or technology "
                    "to use (for example, Stripe or PayPal)."
                ),
            )
        return (
            "needs_follow_up",
            "The answer is too vague to resolve the original question.",
            (
                f"Could you provide specific details to clarify '{target_name or 'this requirement'}'?"
                if target_name
                else "Could you provide more specific details to resolve this question?"
            ),
        )

    q_lower = question_text.lower()
    has_alternatives = " or " in q_lower or q_lower.startswith(("which ", "what "))
    if normalized in {"yes", "no", "yeah", "nope"} and has_alternatives:
        return (
            "needs_follow_up",
            "A yes/no response does not select among the options in the question.",
            f"Please specify which option you prefer: {question_text}",
        )

    if len(cleaned) < 2:
        return (
            "needs_follow_up",
            "The answer is too brief to be actionable.",
            question_text,
        )

    if _is_provider_or_tech_question(question_text, target_name) and any(
        vague in normalized
        for vague in ("any provider", "popular one", "best one", "up to you", "you choose")
    ):
        return (
            "needs_follow_up",
            "The answer defers the provider decision without selecting a concrete option.",
            "Please name the specific provider or integration you want supported.",
        )

    return (
        "answered",
        "The answer provides specific, actionable clarification resolving the question.",
        None,
    )


def _bind_ids_to_analysis(
    analysis: ProjectAnalysis,
    brief: ProjectBrief,
) -> None:
    """Persist generated brief IDs and question IDs onto the analysis model."""

    confirmed_by_name = {
        _normalize(r.name): r.id for r in brief.confirmed_requirements
    }
    unclear_by_name = {
        _normalize(u.name): u.id for u in brief.unclear_requirements
    }
    missing_by_name = {
        _normalize(m.field_name): m.id for m in brief.missing_information
    }
    question_by_linked_id = {
        q.linked_item_id: q.id for q in brief.clarification_questions
    }

    for req in analysis.requirements:
        key = _normalize(req.name)
        if req.status == "confirmed":
            if req.id is None and key in confirmed_by_name:
                req.id = confirmed_by_name[key]
        else:
            if req.id is None and key in unclear_by_name:
                req.id = unclear_by_name[key]
            if req.question_id is None and req.id in question_by_linked_id:
                req.question_id = question_by_linked_id[req.id]

        for detail in req.unresolved_details:
            if detail.status == "unclear":
                d_key = _normalize(f"{req.name}: {detail.detail}")
                if detail.id is None and d_key in unclear_by_name:
                    detail.id = unclear_by_name[d_key]
            else:
                d_key = _normalize(detail.detail)
                if detail.id is None and d_key in missing_by_name:
                    detail.id = missing_by_name[d_key]
            if (
                detail.question_id is None
                and detail.id in question_by_linked_id
            ):
                detail.question_id = question_by_linked_id[detail.id]

    for item in analysis.missing_information:
        m_key = _normalize(item.name)
        if item.id is None and m_key in missing_by_name:
            item.id = missing_by_name[m_key]
        if item.question_id is None and item.id in question_by_linked_id:
            item.question_id = question_by_linked_id[item.id]


class SessionExpiredError(Exception):
    """Raised when a guest clarification session has passed its expiration timestamp."""


def hash_guest_token(token: str) -> str:
    """Return SHA-256 hex digest of a guest session token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _is_expired_timestamp(expires_at: str | None) -> bool:
    if not expires_at:
        return False
    try:
        dt = datetime.fromisoformat(expires_at)
    except ValueError:
        return True
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) >= dt


class ClarificationSession:
    """Clarification session holding original request, analysis, brief, and answer history."""

    def __init__(
        self,
        session_id: str,
        analysis: ProjectAnalysis,
        brief: ProjectBrief,
        original_request: str | None = None,
        user_id: str | None = None,
        owner_type: str | None = None,
        guest_token_hash: str | None = None,
        expires_at: str | None = None,
        created_at: str | None = None,
        updated_at: str | None = None,
    ) -> None:
        self.session_id = session_id
        self.user_id = user_id
        self.owner_type = owner_type or (
            "authenticated" if user_id is not None else "guest"
        )
        self.guest_token_hash = guest_token_hash
        self.expires_at = expires_at
        self.original_request = original_request
        self.analysis = analysis.model_copy(deep=True)
        _bind_ids_to_analysis(self.analysis, brief)
        self.initial_brief = brief.model_copy(
            deep=True, update={"session_id": session_id}
        )
        self.current_brief = self.initial_brief.model_copy(deep=True)
        self.answer_history: list[ClarificationAnswerRecord] = []
        self.question_registry: dict[str, ClarificationQuestionItem] = {
            q.id: q.model_copy(deep=True)
            for q in self.initial_brief.clarification_questions
        }
        now = _utc_timestamp()
        self.created_at = created_at or now
        self.updated_at = updated_at or now

    @classmethod
    def from_persisted(
        cls,
        session_id: str,
        original_request: str | None,
        analysis: ProjectAnalysis,
        initial_brief: ProjectBrief,
        current_brief: ProjectBrief,
        question_registry: dict[str, ClarificationQuestionItem],
        answer_history: list[ClarificationAnswerRecord],
        user_id: str | None = None,
        owner_type: str | None = None,
        guest_token_hash: str | None = None,
        expires_at: str | None = None,
        created_at: str | None = None,
        updated_at: str | None = None,
    ) -> "ClarificationSession":
        instance = cls.__new__(cls)
        instance.session_id = session_id
        instance.user_id = user_id
        instance.owner_type = owner_type or (
            "authenticated" if user_id is not None else "guest"
        )
        instance.guest_token_hash = guest_token_hash
        instance.expires_at = expires_at
        instance.original_request = original_request
        instance.analysis = analysis
        instance.initial_brief = initial_brief
        instance.current_brief = current_brief
        instance.question_registry = question_registry
        instance.answer_history = answer_history
        instance.created_at = created_at or ""
        instance.updated_at = updated_at or ""
        return instance

    def find_target(
        self, question: ClarificationQuestionItem
    ) -> tuple[str, Requirement | UnresolvedDetail | MissingInformation, Requirement | None]:
        """Locate the target item in session.analysis corresponding to a question."""

        for req in self.analysis.requirements:
            if (
                question.linked_item_type == "unclear_requirement"
                and req.id == question.linked_item_id
            ):
                return ("requirement", req, None)

            for detail in req.unresolved_details:
                if detail.id == question.linked_item_id:
                    return ("unresolved_detail", detail, req)

        for item in self.analysis.missing_information:
            if item.id == question.linked_item_id:
                return ("missing_information", item, None)

        raise KeyError(
            f"Linked target '{question.linked_item_id}' for question '{question.id}' was not found."
        )

    def regenerate_brief(self) -> ProjectBrief:
        resolved_records = [
            record.model_copy(deep=True)
            for record in self.answer_history
            if record.resolved
        ]
        all_history = [
            record.model_copy(deep=True)
            for record in self.answer_history
        ]
        updated = generate_project_brief(
            self.analysis,
            resolved_clarifications=resolved_records,
            clarification_history=all_history,
            session_id=self.session_id,
        )
        self.current_brief = updated
        for q in updated.clarification_questions:
            self.question_registry[q.id] = q.model_copy(deep=True)
        return updated


class ClarificationSessionStore:
    """Thread-safe SQLite-backed store for isolated clarification sessions."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._lock = Lock()
        self._sessions: dict[str, ClarificationSession] = {}
        self._db_path = Path(db_path or settings.SESSION_DB_PATH)
        self._init_db()
        self.load_all_sessions()

    def set_db_path(self, db_path: str | Path) -> None:
        """Switch the backing SQLite database path and load its sessions."""
        with self._lock:
            self._db_path = Path(db_path)
            self._sessions.clear()
            self._init_db_unlocked()
            self._load_all_sessions_unlocked()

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
                CREATE TABLE IF NOT EXISTS clarification_sessions (
                    session_id TEXT PRIMARY KEY,
                    user_id TEXT,
                    owner_type TEXT NOT NULL DEFAULT 'guest',
                    guest_token_hash TEXT,
                    expires_at TEXT,
                    original_request TEXT,
                    analysis_json TEXT NOT NULL,
                    initial_brief_json TEXT NOT NULL,
                    current_brief_json TEXT NOT NULL,
                    question_registry_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            existing_cols = {
                row["name"]
                for row in conn.execute(
                    "PRAGMA table_info(clarification_sessions)"
                ).fetchall()
            }
            if "user_id" not in existing_cols:
                conn.execute(
                    "ALTER TABLE clarification_sessions ADD COLUMN user_id TEXT"
                )
            if "owner_type" not in existing_cols:
                conn.execute(
                    "ALTER TABLE clarification_sessions ADD COLUMN owner_type TEXT NOT NULL DEFAULT 'guest'"
                )
                conn.execute(
                    "UPDATE clarification_sessions SET owner_type = 'authenticated' WHERE user_id IS NOT NULL"
                )
            if "guest_token_hash" not in existing_cols:
                conn.execute(
                    "ALTER TABLE clarification_sessions ADD COLUMN guest_token_hash TEXT"
                )
            if "expires_at" not in existing_cols:
                conn.execute(
                    "ALTER TABLE clarification_sessions ADD COLUMN expires_at TEXT"
                )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_clarification_sessions_user_id
                ON clarification_sessions (user_id)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS clarification_answers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    question_id TEXT NOT NULL,
                    original_question TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    status TEXT NOT NULL,
                    resolved INTEGER NOT NULL,
                    linked_item_type TEXT NOT NULL,
                    linked_item_id TEXT NOT NULL,
                    linked_item_name TEXT NOT NULL,
                    source_requirement_id TEXT,
                    source_requirement TEXT,
                    follow_up_question TEXT,
                    reason TEXT NOT NULL,
                    answered_at TEXT NOT NULL,
                    FOREIGN KEY (session_id)
                        REFERENCES clarification_sessions (session_id)
                        ON DELETE CASCADE
                )
                """
            )

    @staticmethod
    def _serialize_registry(
        registry: dict[str, ClarificationQuestionItem],
    ) -> str:
        return json.dumps(
            {qid: item.model_dump() for qid, item in registry.items()}
        )

    @staticmethod
    def _hydrate_session(
        row: sqlite3.Row,
        answer_rows: list[sqlite3.Row],
    ) -> ClarificationSession:
        analysis = ProjectAnalysis.model_validate_json(row["analysis_json"])
        initial_brief = ProjectBrief.model_validate_json(
            row["initial_brief_json"]
        )
        current_brief = ProjectBrief.model_validate_json(
            row["current_brief_json"]
        )
        raw_registry = json.loads(row["question_registry_json"])
        question_registry = {
            qid: ClarificationQuestionItem.model_validate(item_data)
            for qid, item_data in raw_registry.items()
        }
        answer_history = [
            ClarificationAnswerRecord(
                question_id=ans["question_id"],
                original_question=ans["original_question"],
                answer=ans["answer"],
                status=ans["status"],
                resolved=bool(ans["resolved"]),
                linked_item_type=ans["linked_item_type"],
                linked_item_id=ans["linked_item_id"],
                linked_item_name=ans["linked_item_name"],
                source_requirement_id=ans["source_requirement_id"],
                source_requirement=ans["source_requirement"],
                follow_up_question=ans["follow_up_question"],
                reason=ans["reason"],
                answered_at=ans["answered_at"],
            )
            for ans in answer_rows
        ]
        row_keys = set(row.keys())
        resolved_user_id = row["user_id"] if "user_id" in row_keys else None
        return ClarificationSession.from_persisted(
            session_id=row["session_id"],
            user_id=resolved_user_id,
            owner_type=(
                row["owner_type"]
                if "owner_type" in row_keys and row["owner_type"]
                else ("authenticated" if resolved_user_id is not None else "guest")
            ),
            guest_token_hash=(
                row["guest_token_hash"] if "guest_token_hash" in row_keys else None
            ),
            expires_at=row["expires_at"] if "expires_at" in row_keys else None,
            original_request=row["original_request"],
            analysis=analysis,
            initial_brief=initial_brief,
            current_brief=current_brief,
            question_registry=question_registry,
            answer_history=answer_history,
            created_at=row["created_at"] if "created_at" in row_keys else None,
            updated_at=row["updated_at"] if "updated_at" in row_keys else None,
        )

    def _load_all_sessions_unlocked(self) -> int:
        with self._connect() as conn:
            session_rows = conn.execute(
                "SELECT * FROM clarification_sessions"
            ).fetchall()
            answer_rows = conn.execute(
                "SELECT * FROM clarification_answers ORDER BY id ASC"
            ).fetchall()

        answers_by_session: dict[str, list[sqlite3.Row]] = {}
        for ans_row in answer_rows:
            answers_by_session.setdefault(ans_row["session_id"], []).append(
                ans_row
            )

        restored: dict[str, ClarificationSession] = {}
        for s_row in session_rows:
            sid = s_row["session_id"]
            restored[sid] = self._hydrate_session(
                s_row, answers_by_session.get(sid, [])
            )

        self._sessions = restored
        return len(restored)

    def load_all_sessions(self) -> int:
        """Restore all persisted sessions from SQLite into memory."""
        with self._lock:
            self._init_db_unlocked()
            return self._load_all_sessions_unlocked()

    def create_session(
        self,
        analysis: ProjectAnalysis,
        brief: ProjectBrief,
        original_request: str | None = None,
        user_id: str | None = None,
        owner_type: str | None = None,
        guest_token_hash: str | None = None,
        expires_at: str | None = None,
        session_id: str | None = None,
    ) -> ClarificationSession:
        resolved_session_id = session_id or (
            f"gs_{secrets.token_urlsafe(18)}"
            if guest_token_hash is not None
            else uuid4().hex[:12]
        )
        resolved_owner_type = owner_type or (
            "authenticated" if user_id is not None else "guest"
        )
        now = _utc_timestamp()
        session = ClarificationSession(
            session_id=resolved_session_id,
            analysis=analysis,
            brief=brief,
            original_request=original_request,
            user_id=user_id,
            owner_type=resolved_owner_type,
            guest_token_hash=guest_token_hash,
            expires_at=expires_at,
            created_at=now,
            updated_at=now,
        )
        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO clarification_sessions (
                        session_id,
                        user_id,
                        owner_type,
                        guest_token_hash,
                        expires_at,
                        original_request,
                        analysis_json,
                        initial_brief_json,
                        current_brief_json,
                        question_registry_json,
                        created_at,
                        updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        session.session_id,
                        session.user_id,
                        session.owner_type,
                        session.guest_token_hash,
                        session.expires_at,
                        session.original_request,
                        session.analysis.model_dump_json(),
                        session.initial_brief.model_dump_json(),
                        session.current_brief.model_dump_json(),
                        self._serialize_registry(session.question_registry),
                        now,
                        now,
                    ),
                )
            self._sessions[resolved_session_id] = session
        return session

    def save_session(
        self,
        session: ClarificationSession,
        new_answer: ClarificationAnswerRecord | None = None,
    ) -> None:
        """Persist updated session analysis, brief, registry, and optional answer."""
        now = _utc_timestamp()
        session.updated_at = now
        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    """
                    UPDATE clarification_sessions
                    SET analysis_json = ?,
                        current_brief_json = ?,
                        question_registry_json = ?,
                        updated_at = ?
                    WHERE session_id = ?
                    """,
                    (
                        session.analysis.model_dump_json(),
                        session.current_brief.model_dump_json(),
                        self._serialize_registry(session.question_registry),
                        now,
                        session.session_id,
                    ),
                )
                if new_answer is not None:
                    conn.execute(
                        """
                        INSERT INTO clarification_answers (
                            session_id,
                            question_id,
                            original_question,
                            answer,
                            status,
                            resolved,
                            linked_item_type,
                            linked_item_id,
                            linked_item_name,
                            source_requirement_id,
                            source_requirement,
                            follow_up_question,
                            reason,
                            answered_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            session.session_id,
                            new_answer.question_id,
                            new_answer.original_question,
                            new_answer.answer,
                            new_answer.status,
                            1 if new_answer.resolved else 0,
                            new_answer.linked_item_type,
                            new_answer.linked_item_id,
                            new_answer.linked_item_name,
                            new_answer.source_requirement_id,
                            new_answer.source_requirement,
                            new_answer.follow_up_question,
                            new_answer.reason,
                            new_answer.answered_at,
                        ),
                    )

    def get_session(self, session_id: str) -> ClarificationSession:
        if not session_id or not session_id.strip():
            raise ValueError("session_id is required and cannot be empty.")
        cleaned_id = session_id.strip()
        with self._lock:
            if cleaned_id in self._sessions:
                return self._sessions[cleaned_id]

            with self._connect() as conn:
                s_row = conn.execute(
                    "SELECT * FROM clarification_sessions WHERE session_id = ?",
                    (cleaned_id,),
                ).fetchone()
                if s_row is None:
                    raise KeyError(
                        f"Clarification session '{cleaned_id}' was not found."
                    )
                ans_rows = conn.execute(
                    "SELECT * FROM clarification_answers WHERE session_id = ? ORDER BY id ASC",
                    (cleaned_id,),
                ).fetchall()

            hydrated = self._hydrate_session(s_row, ans_rows)
            self._sessions[cleaned_id] = hydrated
            return hydrated

    def get_session_for_user(
        self, session_id: str, user_id: str
    ) -> ClarificationSession:
        """Retrieve a session and enforce that it is owned by user_id."""
        if not user_id or not user_id.strip():
            raise PermissionError("Authenticated user ID is required.")
        session = self.get_session(session_id)
        if session.owner_type != "authenticated" or session.user_id != user_id:
            raise PermissionError(
                f"You do not have permission to access session '{session.session_id}'."
            )
        return session

    def _delete_session_by_id(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)
            with self._connect() as conn:
                conn.execute(
                    "DELETE FROM clarification_sessions WHERE session_id = ?",
                    (session_id,),
                )

    def get_session_for_guest(
        self, session_id: str, guest_token: str | None
    ) -> ClarificationSession:
        """Retrieve a guest session after verifying guest token ownership and expiration."""
        session = self.get_session(session_id)
        if (
            session.owner_type != "guest"
            or session.user_id is not None
            or not session.guest_token_hash
        ):
            raise PermissionError(
                f"You do not have permission to access session '{session.session_id}'."
            )
        cleaned_token = (guest_token or "").strip()
        if not cleaned_token or not secrets.compare_digest(
            hash_guest_token(cleaned_token), session.guest_token_hash
        ):
            raise PermissionError(
                "Valid guest session token is required to access this session."
            )
        if _is_expired_timestamp(session.expires_at):
            self._delete_session_by_id(session.session_id)
            raise SessionExpiredError(
                "Guest clarification session has expired. Please start a new project brief."
            )
        return session

    def purge_expired_guest_sessions(self) -> int:
        """Delete expired guest sessions without disturbing authenticated or non-expiring sessions."""
        expired_ids: list[str] = []
        with self._lock:
            for sid, session in list(self._sessions.items()):
                if session.owner_type == "guest" and _is_expired_timestamp(
                    session.expires_at
                ):
                    expired_ids.append(sid)
            if expired_ids:
                with self._connect() as conn:
                    for sid in expired_ids:
                        conn.execute(
                            "DELETE FROM clarification_sessions WHERE session_id = ?",
                            (sid,),
                        )
                        self._sessions.pop(sid, None)
        return len(expired_ids)

    def list_sessions_for_user(self, user_id: str) -> list[ClarificationSession]:
        """List all persisted authenticated sessions owned by user_id, newest first."""
        if not user_id or not user_id.strip():
            return []
        with self._lock:
            owned = [
                s
                for s in self._sessions.values()
                if s.owner_type == "authenticated" and s.user_id == user_id
            ]
        owned.sort(key=lambda s: s.updated_at or "", reverse=True)
        return owned

    def clear(self) -> None:
        with self._lock:
            self._sessions.clear()
            with self._connect() as conn:
                conn.execute("DELETE FROM clarification_answers")
                conn.execute("DELETE FROM clarification_sessions")


default_session_store = ClarificationSessionStore()


def _append_unique_clarification_evidence(
    target_list: list[ClarificationEvidence],
    entry: ClarificationEvidence,
) -> None:
    entry_norm = (_normalize(entry.question_id), _normalize(entry.answer))
    for existing in target_list:
        if (_normalize(existing.question_id), _normalize(existing.answer)) == entry_norm:
            return
    target_list.append(entry)


def submit_clarification_answer(
    question_id: str,
    answer: str,
    session_id: str,
    store: ClarificationSessionStore | None = None,
    user_id: str | None = None,
    guest_token: str | None = None,
    require_guest_token: bool = False,
) -> ClarificationAnswerResponse:
    """Validate and apply a client clarification answer within an explicit session."""

    if not session_id or not session_id.strip():
        raise ValueError("session_id is required and cannot be empty.")

    if not question_id or not question_id.strip():
        raise ValueError("Question ID cannot be empty.")

    cleaned_answer = answer.strip()
    if not cleaned_answer:
        raise ValueError("Clarification answer cannot be empty.")

    active_store = store or default_session_store
    if user_id is not None:
        session = active_store.get_session_for_user(session_id, user_id)
    elif require_guest_token or guest_token is not None:
        session = active_store.get_session_for_guest(session_id, guest_token)
    else:
        session = active_store.get_session(session_id)

    cleaned_qid = question_id.strip()
    if cleaned_qid not in session.question_registry:
        raise KeyError(
            f"Unknown clarification question ID '{cleaned_qid}' for session '{session.session_id}'."
        )

    question_item = session.question_registry[cleaned_qid]
    target_kind, target_obj, parent_req = session.find_target(question_item)

    # Check duplicate submission of the exact same normalized answer for this question
    normalized_answer = _normalize(cleaned_answer)
    for past in reversed(session.answer_history):
        if (
            past.question_id == cleaned_qid
            and _normalize(past.answer) == normalized_answer
        ):
            updated_status = (
                target_obj.status
                if isinstance(target_obj, Requirement)
                else ("resolved" if target_obj.resolved else target_obj.status)
            )
            return ClarificationAnswerResponse(
                session_id=session.session_id,
                question_id=past.question_id,
                original_question=past.original_question,
                answer=past.answer,
                status=past.status,
                resolved=past.resolved,
                linked_item_type=past.linked_item_type,
                linked_item_id=past.linked_item_id,
                linked_item_name=past.linked_item_name,
                source_requirement_id=past.source_requirement_id,
                source_requirement=past.source_requirement,
                updated_item_status=updated_status,
                follow_up_question=past.follow_up_question,
                duplicate_submission=True,
                reason="Duplicate clarification answer ignored; existing record preserved.",
                answered_at=past.answered_at,
            )

    category = (
        target_obj.category
        if hasattr(target_obj, "category")
        else (parent_req.category if parent_req else "other")
    )
    status, reason, follow_up = validate_clarification_answer(
        question_text=question_item.question,
        answer=cleaned_answer,
        target_name=question_item.linked_item_name,
        category=category,
    )

    answered_at = _utc_timestamp()
    resolved = status == "answered"

    if resolved:
        clarification_entry = ClarificationEvidence(
            question_id=cleaned_qid,
            question=question_item.question,
            answer=cleaned_answer,
            answered_at=answered_at,
        )
        if target_kind == "requirement":
            assert isinstance(target_obj, Requirement)
            target_obj.status = "confirmed"
            target_obj.clarification_question = None
            _append_unique_clarification_evidence(
                target_obj.clarification_evidence, clarification_entry
            )
            updated_item_status = "confirmed"
        elif target_kind == "unresolved_detail":
            assert isinstance(target_obj, UnresolvedDetail)
            target_obj.resolved = True
            target_obj.clarification_question = None
            _append_unique_clarification_evidence(
                target_obj.clarification_evidence, clarification_entry
            )
            if parent_req is not None:
                _append_unique_clarification_evidence(
                    parent_req.clarification_evidence, clarification_entry
                )
                if (
                    parent_req.status == "unclear"
                    and parent_req.clarification_question is None
                    and all(d.resolved for d in parent_req.unresolved_details)
                ):
                    parent_req.status = "confirmed"
            updated_item_status = "resolved"
        else:
            assert isinstance(target_obj, MissingInformation)
            target_obj.resolved = True
            target_obj.clarification_question = None
            _append_unique_clarification_evidence(
                target_obj.clarification_evidence, clarification_entry
            )
            updated_item_status = "resolved"
    else:
        if target_kind == "requirement":
            assert isinstance(target_obj, Requirement)
            if follow_up and status == "needs_follow_up":
                target_obj.clarification_question = follow_up
                session.question_registry[cleaned_qid] = question_item.model_copy(
                    update={"question": follow_up}
                )
            updated_item_status = target_obj.status
        elif target_kind == "unresolved_detail":
            assert isinstance(target_obj, UnresolvedDetail)
            if follow_up and status == "needs_follow_up":
                target_obj.clarification_question = follow_up
                session.question_registry[cleaned_qid] = question_item.model_copy(
                    update={"question": follow_up}
                )
            updated_item_status = target_obj.status
        else:
            assert isinstance(target_obj, MissingInformation)
            if follow_up and status == "needs_follow_up":
                target_obj.clarification_question = follow_up
                session.question_registry[cleaned_qid] = question_item.model_copy(
                    update={"question": follow_up}
                )
            updated_item_status = target_obj.status

    record = ClarificationAnswerRecord(
        question_id=cleaned_qid,
        original_question=question_item.question,
        answer=cleaned_answer,
        status=status,
        resolved=resolved,
        linked_item_type=question_item.linked_item_type,
        linked_item_id=question_item.linked_item_id,
        linked_item_name=question_item.linked_item_name,
        source_requirement_id=question_item.source_requirement_id,
        source_requirement=question_item.source_requirement,
        follow_up_question=follow_up,
        reason=reason,
        answered_at=answered_at,
    )
    session.answer_history.append(record)
    active_store.save_session(session, new_answer=record)

    return ClarificationAnswerResponse(
        session_id=session.session_id,
        question_id=record.question_id,
        original_question=record.original_question,
        answer=record.answer,
        status=record.status,
        resolved=record.resolved,
        linked_item_type=record.linked_item_type,
        linked_item_id=record.linked_item_id,
        linked_item_name=record.linked_item_name,
        source_requirement_id=record.source_requirement_id,
        source_requirement=record.source_requirement,
        updated_item_status=updated_item_status,
        follow_up_question=record.follow_up_question,
        duplicate_submission=False,
        reason=record.reason,
        answered_at=record.answered_at,
    )


def regenerate_updated_brief(
    session_id: str,
    store: ClarificationSessionStore | None = None,
    user_id: str | None = None,
    guest_token: str | None = None,
    require_guest_token: bool = False,
) -> ProjectBrief:
    """Regenerate the ProjectBrief from the specified session's updated analysis."""

    if not session_id or not session_id.strip():
        raise ValueError("session_id is required and cannot be empty.")

    active_store = store or default_session_store
    if user_id is not None:
        session = active_store.get_session_for_user(session_id, user_id)
    elif require_guest_token or guest_token is not None:
        session = active_store.get_session_for_guest(session_id, guest_token)
    else:
        session = active_store.get_session(session_id)
    updated_brief = session.regenerate_brief()
    active_store.save_session(session)
    return updated_brief
