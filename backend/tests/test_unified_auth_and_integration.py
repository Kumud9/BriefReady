from datetime import timedelta
import sqlite3
from types import SimpleNamespace

from fastapi.testclient import TestClient

from ai import extraction
from ai.clarifications import ClarificationSessionStore, default_session_store
from ai.schemas import (
    Evidence,
    MissingInformation,
    ProjectAnalysis,
    Requirement,
    UnresolvedDetail,
)
from app.auth.schemas import UserPublic
from app.auth.security import (
    create_access_token,
    default_user_store,
    hash_password,
    verify_password,
)
from app.config import get_allowed_origins
from app.main import app

client = TestClient(app)


def _register_and_login(
    email: str, name: str = "Test User", password: str = "StrongPass123"
) -> tuple[dict, dict[str, str]]:
    reg = client.post(
        "/api/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    payload = login.json()
    return payload["user"], {"Authorization": f"Bearer {payload['access_token']}"}


def _mock_gemini_client_from_analysis(analysis: ProjectAnalysis):
    payload_json = analysis.model_dump_json()

    class MockModels:
        def generate_content(self, **kwargs):
            return SimpleNamespace(text=payload_json)

    return SimpleNamespace(models=MockModels())


def _sample_analysis() -> ProjectAnalysis:
    return ProjectAnalysis(
        project_summary=(
            "Build a modern student task app with task reminders, payment integration, "
            "and delivery as soon as possible."
        ),
        requirements=[
            Requirement(
                name="Student Task App",
                description="Application for students to manage academic tasks.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="student task app")],
                priority="high",
            ),
            Requirement(
                name="Payment integration",
                description="Support online payment processing.",
                category="integration",
                status="confirmed",
                evidence=[Evidence(quote="payment integration")],
                priority="high",
                unresolved_details=[
                    UnresolvedDetail(
                        detail="Payment provider",
                        status="missing",
                        priority="high",
                        clarification_question="Which payment provider should be integrated?",
                    )
                ],
            ),
            Requirement(
                name="Task Reminders",
                description="Send reminders for upcoming deadlines.",
                category="feature",
                status="unclear",
                evidence=[Evidence(quote="task reminders")],
                priority="medium",
                clarification_question=(
                    "Should reminders be sent through email, browser notifications, or both?"
                ),
            ),
            Requirement(
                name="Invented Crypto Wallet",
                description="Should be stripped by evidence verifier.",
                category="feature",
                status="confirmed",
                evidence=[Evidence(quote="built-in crypto wallet")],
                priority="low",
            ),
        ],
        missing_information=[
            MissingInformation(
                name="Delivery deadline",
                description="No concrete delivery date was provided.",
                category="deadline",
                status="missing",
                evidence=[Evidence(quote="as soon as possible")],
                priority="high",
                clarification_question="What is the expected delivery date?",
            ),
        ],
    )


def test_argon2_password_hashing_and_verification() -> None:
    hashed = hash_password("SecurePass99")
    assert hashed.startswith("$argon2")
    assert "SecurePass99" not in hashed
    assert verify_password("SecurePass99", hashed) is True
    assert verify_password("WrongPass99", hashed) is False


def test_register_login_me_and_logout_lifecycle() -> None:
    reg = client.post(
        "/api/auth/register",
        json={
            "name": "  Alice Johnson  ",
            "email": "Alice.Johnson@Example.com",
            "password": "Password123",
        },
    )
    assert reg.status_code == 201
    user_data = reg.json()
    assert user_data["name"] == "Alice Johnson"
    assert user_data["email"] == "alice.johnson@example.com"
    assert "password" not in user_data
    assert "password_hash" not in user_data

    # Duplicate email (even with different casing) rejected with 409
    dup = client.post(
        "/api/auth/register",
        json={
            "name": "Alice Duplicate",
            "email": "alice.johnson@example.com",
            "password": "Password123",
        },
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"

    # Weak password rejected
    weak = client.post(
        "/api/auth/register",
        json={
            "name": "Bob",
            "email": "bob@example.com",
            "password": "onlyletters",
        },
    )
    assert weak.status_code == 422

    # Wrong password & unknown email return identical 401 message
    bad_pw = client.post(
        "/api/auth/login",
        json={"email": "alice.johnson@example.com", "password": "WrongPassword1"},
    )
    bad_email = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "Password123"},
    )
    assert bad_pw.status_code == 401
    assert bad_email.status_code == 401
    assert bad_pw.json() == bad_email.json()
    assert bad_pw.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # Valid login
    login = client.post(
        "/api/auth/login",
        json={"email": "alice.johnson@example.com", "password": "Password123"},
    )
    assert login.status_code == 200
    token_data = login.json()
    assert token_data["token_type"] == "bearer"
    assert token_data["expires_in"] > 0
    assert "password_hash" not in token_data["user"]
    headers = {"Authorization": f"Bearer {token_data['access_token']}"}

    # /api/auth/me
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["id"] == user_data["id"]
    assert me.json()["email"] == "alice.johnson@example.com"
    assert "password_hash" not in me.json()

    # /api/auth/logout documents stateless client-discard strategy truthfully
    logout = client.post("/api/auth/logout", headers=headers)
    assert logout.status_code == 200
    assert logout.json()["strategy"] == "client_discard"
    assert logout.json()["token_revoked_server_side"] is False


def test_jwt_validation_rejects_expired_tampered_and_missing_tokens() -> None:
    user, _ = _register_and_login("jwt.tester@example.com", "JWT Tester")
    user_model = UserPublic(**user)

    # Expired token
    expired_token, _, _ = create_access_token(
        user_model, expires_delta=timedelta(seconds=-10)
    )
    res_exp = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert res_exp.status_code == 401
    assert res_exp.json()["error"]["code"] == "TOKEN_EXPIRED"

    # Invalid / tampered token
    res_bad = client.get(
        "/api/auth/me",
        headers={"Authorization": "Bearer invalid.jwt.token"},
    )
    assert res_bad.status_code == 401
    assert res_bad.json()["error"]["code"] == "INVALID_TOKEN"

    # Missing header
    res_missing = client.get("/api/auth/me")
    assert res_missing.status_code == 401
    assert res_missing.json()["error"]["code"] == "AUTH_REQUIRED"


def test_analyze_adapter_calls_ai_pipeline_and_enforces_evidence(monkeypatch) -> None:
    _, headers = _register_and_login("adapter@example.com", "Adapter Tester")
    raw_request = (
        "Build a student task app with task reminders, payment integration, "
        "and delivery as soon as possible."
    )
    mock_client = _mock_gemini_client_from_analysis(_sample_analysis())
    monkeypatch.setattr(extraction, "get_client", lambda: mock_client)

    res = client.post(
        "/api/analyze",
        json={"message": raw_request},
        headers=headers,
    )
    assert res.status_code == 200
    data = res.json()

    fields = {item["field"]: item for item in data["items"]}
    assert fields["student_task_app"]["status"] == "confirmed"
    assert fields["student_task_app"]["evidence"] == "student task app"
    assert fields["payment_integration"]["status"] == "confirmed"
    assert fields["task_reminders"]["status"] == "unclear"
    assert fields["delivery_deadline"]["status"] == "missing"
    # Fabricated crypto wallet quote was stripped by Backend B verify_evidence_with_report
    assert "invented_crypto_wallet" not in fields
    # Checklist contains only confirmed requirements (not unclear or invented)
    assert any("student task app" in c.lower() for c in data["checklist"])
    assert not any("crypto" in c.lower() for c in data["checklist"])
    assert data["questions"][0]["priority"] == 1


def test_authenticated_brief_clarification_ownership_and_restart_persistence(
    monkeypatch,
) -> None:
    user_a, headers_a = _register_and_login("owner.a@example.com", "Owner A")
    _, headers_b = _register_and_login("owner.b@example.com", "Owner B")

    raw_request = (
        "Build a student task app with task reminders, payment integration, "
        "and delivery as soon as possible."
    )
    mock_client = _mock_gemini_client_from_analysis(_sample_analysis())
    monkeypatch.setattr(extraction, "get_client", lambda: mock_client)

    # 1. User A generates a brief
    gen_res = client.post(
        "/api/generate-brief",
        json={"project_request": raw_request},
        headers=headers_a,
    )
    assert gen_res.status_code == 200
    brief = gen_res.json()
    session_id = brief["session_id"]
    assert session_id

    deadline_q = next(
        q for q in brief["clarification_questions"] if "delivery" in q["question"].lower()
    )
    reminder_q = next(
        q for q in brief["clarification_questions"] if "email" in q["question"].lower()
    )

    # 2. User B cannot access, list, answer, or regenerate User A's session
    assert (
        client.get(f"/api/sessions/{session_id}", headers=headers_b).status_code == 403
    )
    assert (
        client.post(
            "/api/clarifications/answer",
            json={
                "session_id": session_id,
                "question_id": deadline_q["id"],
                "answer": "Within 6 weeks",
            },
            headers=headers_b,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/generate-brief/updated",
            json={"session_id": session_id},
            headers=headers_b,
        ).status_code
        == 403
    )
    assert client.get("/api/sessions", headers=headers_b).json() == []

    # 3. User A submits vague answer first (needs_follow_up), then concrete answer
    vague_res = client.post(
        "/api/clarifications/answer",
        json={
            "session_id": session_id,
            "question_id": deadline_q["id"],
            "answer": "As soon as possible",
        },
        headers=headers_a,
    )
    assert vague_res.status_code == 200
    assert vague_res.json()["status"] == "needs_follow_up"
    assert vague_res.json()["resolved"] is False

    concrete_res = client.post(
        "/api/clarifications/answer",
        json={
            "session_id": session_id,
            "question_id": deadline_q["id"],
            "answer": "The project must be delivered within 6 weeks.",
        },
        headers=headers_a,
    )
    assert concrete_res.status_code == 200
    assert concrete_res.json()["status"] == "answered"
    assert concrete_res.json()["resolved"] is True

    reminder_res = client.post(
        "/api/clarifications/answer",
        json={
            "session_id": session_id,
            "question_id": reminder_q["id"],
            "answer": "Send reminders through both email and browser notifications.",
        },
        headers=headers_a,
    )
    assert reminder_res.status_code == 200
    assert reminder_res.json()["resolved"] is True

    # 4. Simulate application restart (wipe in-memory caches and re-enter FastAPI lifespan)
    default_session_store._sessions.clear()
    with TestClient(app) as restarted_client:
        updated_res = restarted_client.post(
            "/api/generate-brief/updated",
            json={"session_id": session_id},
            headers=headers_a,
        )
        assert updated_res.status_code == 200
        updated_brief = updated_res.json()

        assert updated_brief["project_timeline"]["delivery_timeframe"] == "Within 6 weeks"
        assert updated_brief["project_timeline"]["confirmation_source"] == "clarification"

        confirmed_by_name = {
            r["name"]: r for r in updated_brief["confirmed_requirements"]
        }
        assert "Task Reminders" in confirmed_by_name
        assert confirmed_by_name["Task Reminders"]["evidence"] == [
            {"quote": "task reminders"}
        ]
        assert len(confirmed_by_name["Task Reminders"]["clarification_evidence"]) == 1

        detail_res = restarted_client.get(
            f"/api/sessions/{session_id}", headers=headers_a
        )
        assert detail_res.status_code == 200
        assert detail_res.json()["user_id"] == user_a["id"]
        assert len(detail_res.json()["clarification_history"]) == 3

        # User B still blocked after restart
        assert (
            restarted_client.get(
                f"/api/sessions/{session_id}", headers=headers_b
            ).status_code
            == 403
        )

    # Nonexistent session returns 404
    missing_res = client.get("/api/sessions/doesnotexist", headers=headers_a)
    assert missing_res.status_code == 404


def test_non_destructive_sqlite_migration_preserves_legacy_sessions(tmp_path) -> None:
    legacy_db = tmp_path / "legacy.db"
    with sqlite3.connect(str(legacy_db)) as conn:
        conn.execute(
            """
            CREATE TABLE clarification_sessions (
                session_id TEXT PRIMARY KEY,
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

    migrated_store = ClarificationSessionStore(db_path=legacy_db)
    with sqlite3.connect(str(legacy_db)) as conn:
        cols = [
            row[1]
            for row in conn.execute("PRAGMA table_info(clarification_sessions)").fetchall()
        ]
    assert "user_id" in cols
    assert migrated_store.load_all_sessions() == 0


def test_cors_allows_configured_origin_and_rejects_wildcard(monkeypatch) -> None:
    monkeypatch.setenv("FRONTEND_ORIGIN", "http://localhost:5173,https://briefready.example.com")
    assert get_allowed_origins() == [
        "http://localhost:5173",
        "https://briefready.example.com",
    ]

    preflight = client.options(
        "/api/auth/login",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization,Content-Type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == "http://localhost:5173"

    monkeypatch.setenv("FRONTEND_ORIGIN", "*")
    try:
        get_allowed_origins()
        assert False, "Expected ValueError when wildcard origin is configured."
    except ValueError as err:
        assert "Wildcard" in str(err)
