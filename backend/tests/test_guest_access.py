from datetime import datetime, timedelta, timezone
import sqlite3
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from google.genai import errors as genai_errors

from ai import config as ai_config
from ai import extraction
from ai.clarifications import default_session_store
from ai.schemas import (
    Evidence,
    MissingInformation,
    ProjectAnalysis,
    Requirement,
    UnresolvedDetail,
)
from app.main import app

client = TestClient(app)


def _mock_gemini_client_from_analysis(analysis: ProjectAnalysis):
    payload_json = analysis.model_dump_json()

    class MockModels:
        def generate_content(self, **kwargs):
            return SimpleNamespace(text=payload_json)

    return SimpleNamespace(models=MockModels())


def _sample_analysis() -> ProjectAnalysis:
    return ProjectAnalysis(
        project_summary=(
            "Build a student task app with task reminders, payment integration, "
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


def _register_and_login(email: str, name: str = "Auth User") -> dict[str, str]:
    reg = client.post(
        "/api/auth/register",
        json={"name": name, "email": email, "password": "Password123"},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "Password123"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_complete_guest_workflow_without_login_or_registration(monkeypatch) -> None:
    raw_request = (
        "Build a student task app with task reminders, payment integration, "
        "and delivery as soon as possible."
    )
    mock_client = _mock_gemini_client_from_analysis(_sample_analysis())
    monkeypatch.setattr(extraction, "get_client", lambda: mock_client)

    # 1. Guest /api/analyze works without auth
    analyze_res = client.post("/api/analyze", json={"message": raw_request})
    assert analyze_res.status_code == 200
    assert any(i["field"] == "student_task_app" for i in analyze_res.json()["items"])

    # 2. Guest /api/generate-brief creates unpredictable session_id + hashed guest_token
    brief_res = client.post(
        "/api/generate-brief", json={"project_request": raw_request}
    )
    assert brief_res.status_code == 200
    brief = brief_res.json()
    session_id = brief["session_id"]
    guest_token = brief["guest_token"]
    assert session_id.startswith("gs_")
    assert len(session_id) >= 24
    assert guest_token and len(guest_token) >= 32
    assert brief["session_type"] == "guest"
    assert brief["expires_at"] is not None
    assert brief_res.headers.get("X-Guest-Token") == guest_token

    # Verify SQLite does NOT store plaintext guest_token
    with sqlite3.connect(str(default_session_store._db_path)) as conn:
        row = conn.execute(
            "SELECT owner_type, user_id, guest_token_hash FROM clarification_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
    assert row[0] == "guest"
    assert row[1] is None
    assert row[2] != guest_token and len(row[2]) == 64

    deadline_q = next(
        q for q in brief["clarification_questions"] if "delivery" in q["question"].lower()
    )
    reminder_q = next(
        q for q in brief["clarification_questions"] if "email" in q["question"].lower()
    )

    # 3. Guest answers via X-Guest-Token header (vague -> needs_follow_up, concrete -> answered)
    vague = client.post(
        "/api/clarifications/answer",
        json={
            "session_id": session_id,
            "question_id": deadline_q["id"],
            "answer": "As soon as possible",
        },
        headers={"X-Guest-Token": guest_token},
    )
    assert vague.status_code == 200
    assert vague.json()["status"] == "needs_follow_up"

    concrete = client.post(
        "/api/clarifications/answer",
        json={
            "session_id": session_id,
            "question_id": deadline_q["id"],
            "answer": "Within 6 weeks",
        },
        headers={"X-Guest-Token": guest_token},
    )
    assert concrete.status_code == 200
    assert concrete.json()["resolved"] is True

    # Also test passing guest_token inside JSON body (ergonomic for Swagger UI)
    reminder = client.post(
        "/api/clarifications/answer",
        json={
            "session_id": session_id,
            "question_id": reminder_q["id"],
            "answer": "Both email and browser notifications",
            "guest_token": guest_token,
        },
    )
    assert reminder.status_code == 200
    assert reminder.json()["resolved"] is True

    # 4. Guest regenerates updated brief (after simulated server restart)
    default_session_store._sessions.clear()
    with TestClient(app) as restarted_client:
        updated_res = restarted_client.post(
            "/api/generate-brief/updated",
            json={"session_id": session_id},
            headers={"X-Guest-Token": guest_token},
        )
    assert updated_res.status_code == 200
    updated = updated_res.json()
    assert updated["project_timeline"]["delivery_timeframe"] == "Within 6 weeks"
    confirmed = {r["name"]: r for r in updated["confirmed_requirements"]}
    assert confirmed["Task Reminders"]["evidence"] == [{"quote": "task reminders"}]
    assert len(confirmed["Task Reminders"]["clarification_evidence"]) == 1


def test_guest_and_authenticated_session_isolation(monkeypatch) -> None:
    raw_request = (
        "Build a student task app with task reminders, payment integration, "
        "and delivery as soon as possible."
    )
    mock_client = _mock_gemini_client_from_analysis(_sample_analysis())
    monkeypatch.setattr(extraction, "get_client", lambda: mock_client)

    # Create Guest A session
    guest_brief = client.post(
        "/api/generate-brief", json={"project_request": raw_request}
    ).json()
    guest_sid = guest_brief["session_id"]
    guest_token = guest_brief["guest_token"]
    q_id = guest_brief["clarification_questions"][0]["id"]

    # Create Authenticated User session
    auth_headers = _register_and_login("auth.owner@example.com")
    auth_brief = client.post(
        "/api/generate-brief",
        json={"project_request": raw_request},
        headers=auth_headers,
    ).json()
    auth_sid = auth_brief["session_id"]
    auth_qid = auth_brief["clarification_questions"][0]["id"]

    # Guest B without token or with wrong token cannot touch Guest A's session
    for bad_token in (None, "wrong-guest-token"):
        headers = {"X-Guest-Token": bad_token} if bad_token else {}
        assert (
            client.post(
                "/api/clarifications/answer",
                json={"session_id": guest_sid, "question_id": q_id, "answer": "Stripe"},
                headers=headers,
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/generate-brief/updated",
                json={"session_id": guest_sid},
                headers=headers,
            ).status_code
            == 403
        )

    # Guest cannot touch authenticated user's session even with a token
    assert (
        client.post(
            "/api/clarifications/answer",
            json={"session_id": auth_sid, "question_id": auth_qid, "answer": "Stripe"},
            headers={"X-Guest-Token": guest_token},
        ).status_code
        == 403
    )

    # Authenticated user cannot hijack Guest A's session
    assert (
        client.post(
            "/api/clarifications/answer",
            json={"session_id": guest_sid, "question_id": q_id, "answer": "Stripe"},
            headers=auth_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/generate-brief/updated",
            json={"session_id": guest_sid},
            headers=auth_headers,
        ).status_code
        == 403
    )

    # Protected session history endpoints reject guests & hide guest sessions from auth user
    assert client.get("/api/sessions").status_code == 401
    assert client.get(f"/api/sessions/{guest_sid}").status_code == 401
    assert client.get(f"/api/sessions/{guest_sid}", headers=auth_headers).status_code == 403
    listed = client.get("/api/sessions", headers=auth_headers).json()
    assert [item["session_id"] for item in listed] == [auth_sid]


def test_guest_session_expiration_and_purge(monkeypatch) -> None:
    raw_request = (
        "Build a student task app with task reminders, payment integration, "
        "and delivery as soon as possible."
    )
    mock_client = _mock_gemini_client_from_analysis(_sample_analysis())
    monkeypatch.setattr(extraction, "get_client", lambda: mock_client)

    auth_headers = _register_and_login("stay.alive@example.com")
    auth_sid = client.post(
        "/api/generate-brief",
        json={"project_request": raw_request},
        headers=auth_headers,
    ).json()["session_id"]

    guest_brief = client.post(
        "/api/generate-brief", json={"project_request": raw_request}
    ).json()
    guest_sid = guest_brief["session_id"]
    guest_token = guest_brief["guest_token"]
    q_id = guest_brief["clarification_questions"][0]["id"]

    # Force guest session expiration in the past
    session = default_session_store.get_session(guest_sid)
    session.expires_at = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()

    # Unauthorized caller still gets 403 (does not leak expiration)
    assert (
        client.post(
            "/api/generate-brief/updated",
            json={"session_id": guest_sid},
            headers={"X-Guest-Token": "wrong-token"},
        ).status_code
        == 403
    )

    # Authorized owner gets 410 SESSION_EXPIRED
    expired_res = client.post(
        "/api/clarifications/answer",
        json={"session_id": guest_sid, "question_id": q_id, "answer": "Stripe"},
        headers={"X-Guest-Token": guest_token},
    )
    assert expired_res.status_code == 410
    assert expired_res.json()["error"]["code"] == "SESSION_EXPIRED"

    # Authenticated user's session was NOT purged
    assert (
        client.get(f"/api/sessions/{auth_sid}", headers=auth_headers).status_code
        == 200
    )


def test_guest_rate_limiting_enforced(monkeypatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_AI_PER_MINUTE", "2")

    mock_result = {"items": [], "questions": [], "checklist": []}
    with patch("app.routes.analyze", return_value=mock_result):
        assert (
            client.post("/api/analyze", json={"message": "Build a site"}).status_code
            == 200
        )
        assert (
            client.post("/api/analyze", json={"message": "Build an app"}).status_code
            == 200
        )
        limited = client.post("/api/analyze", json={"message": "Build a tool"})

    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    assert int(limited.headers.get("Retry-After", "0")) >= 1


def test_generate_brief_error_mappings(monkeypatch) -> None:
    # 1. Invalid short request -> 422 VALIDATION_ERROR
    short_res = client.post("/api/generate-brief", json={"project_request": "hi"})
    assert short_res.status_code == 422
    assert short_res.json()["error"]["code"] == "VALIDATION_ERROR"

    # 2. Missing GEMINI_API_KEY -> 503 AI_CONFIG_ERROR
    monkeypatch.setattr(extraction, "client", None)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(ai_config.settings, "GEMINI_API_KEY", None)
    missing_cfg = client.post(
        "/api/generate-brief",
        json={"project_request": "Build a modern website quickly."},
    )
    assert missing_cfg.status_code == 503
    assert missing_cfg.json()["error"]["code"] == "AI_CONFIG_ERROR"
    assert "GEMINI_API_KEY" in missing_cfg.json()["error"]["message"]

    # 3. Gemini timeout -> 504 AI_TIMEOUT
    class TimeoutModels:
        def generate_content(self, **kwargs):
            raise TimeoutError("Timed out")

    monkeypatch.setattr(extraction, "get_client", lambda: SimpleNamespace(models=TimeoutModels()))
    timeout_res = client.post(
        "/api/generate-brief",
        json={"project_request": "Build a modern website quickly."},
    )
    assert timeout_res.status_code == 504
    assert timeout_res.json()["error"]["code"] == "AI_TIMEOUT"

    # 4. Gemini 429 rate limit -> 429 AI_RATE_LIMITED
    class RateLimitModels:
        def generate_content(self, **kwargs):
            raise genai_errors.APIError(
                429,
                {"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
            )

    monkeypatch.setattr(extraction, "get_client", lambda: SimpleNamespace(models=RateLimitModels()))
    rl_res = client.post(
        "/api/generate-brief",
        json={"project_request": "Build a modern website quickly."},
    )
    assert rl_res.status_code == 429
    assert rl_res.json()["error"]["code"] == "AI_RATE_LIMITED"

    # 5. Gemini 401 auth failure -> 503 AI_CONFIG_ERROR
    class AuthFailModels:
        def generate_content(self, **kwargs):
            raise genai_errors.APIError(
                401,
                {"error": {"code": 401, "message": "Invalid API key", "status": "UNAUTHENTICATED"}},
            )

    monkeypatch.setattr(extraction, "get_client", lambda: SimpleNamespace(models=AuthFailModels()))
    auth_fail = client.post(
        "/api/generate-brief",
        json={"project_request": "Build a modern website quickly."},
    )
    assert auth_fail.status_code == 503
    assert auth_fail.json()["error"]["code"] == "AI_CONFIG_ERROR"

    # 6. Unexpected backend failure -> 502 AI_ERROR
    class BrokenModels:
        def generate_content(self, **kwargs):
            raise RuntimeError("Unexpected upstream error")

    monkeypatch.setattr(extraction, "get_client", lambda: SimpleNamespace(models=BrokenModels()))
    broken_res = client.post(
        "/api/generate-brief",
        json={"project_request": "Build a modern website quickly."},
    )
    assert broken_res.status_code == 502
    assert broken_res.json()["error"]["code"] == "AI_ERROR"


def test_payment_integration_clarification_traceability_and_evidence_separation(monkeypatch) -> None:
    raw_request = "Build an online store with payment integration and fast checkout."
    analysis = ProjectAnalysis(
        project_summary="Build an online store with payment integration and fast checkout.",
        requirements=[
            Requirement(
                name="Payment integration",
                description="Support online payment processing during checkout.",
                category="integration",
                status="unclear",
                evidence=[Evidence(quote="payment integration")],
                priority="high",
                clarification_question="Which payment provider should be used?",
            ),
        ],
    )
    mock_client = _mock_gemini_client_from_analysis(analysis)
    monkeypatch.setattr(extraction, "get_client", lambda: mock_client)

    gen_res = client.post("/api/generate-brief", json={"project_request": raw_request})
    assert gen_res.status_code == 200
    initial = gen_res.json()
    sid = initial["session_id"]
    token = initial["guest_token"]

    assert len(initial["unclear_requirements"]) == 1
    assert initial["unclear_requirements"][0]["original_evidence"] == [{"quote": "payment integration"}]
    assert len(initial["clarification_questions"]) == 1
    q = initial["clarification_questions"][0]
    assert q["question"] == "Which payment provider should be used?"

    # Vague answer must NOT resolve or promote the requirement
    vague = client.post(
        "/api/clarifications/answer",
        json={"session_id": sid, "question_id": q["id"], "answer": "any provider"},
        headers={"X-Guest-Token": token},
    )
    assert vague.status_code == 200
    assert vague.json()["status"] == "needs_follow_up"
    assert vague.json()["resolved"] is False

    still_unclear = client.post(
        "/api/generate-brief/updated",
        json={"session_id": sid},
        headers={"X-Guest-Token": token},
    ).json()
    assert len(still_unclear["confirmed_requirements"]) == 0
    assert len(still_unclear["unclear_requirements"]) == 1

    # Concrete answer "Use Stripe." resolves and promotes per backend evidence rules
    concrete = client.post(
        "/api/clarifications/answer",
        json={"session_id": sid, "question_id": q["id"], "answer": "Use Stripe."},
        headers={"X-Guest-Token": token},
    )
    assert concrete.status_code == 200
    ans_data = concrete.json()
    assert ans_data["status"] == "answered"
    assert ans_data["resolved"] is True
    assert ans_data["answer"] == "Use Stripe."

    updated = client.post(
        "/api/generate-brief/updated",
        json={"session_id": sid},
        headers={"X-Guest-Token": token},
    ).json()

    # Resolved question removed from pending list, retained in history
    assert updated["clarification_questions"] == []
    assert len(updated["resolved_clarifications"]) == 1
    assert updated["resolved_clarifications"][0]["question_id"] == q["id"]
    assert updated["resolved_clarifications"][0]["answer"] == "Use Stripe."
    assert len(updated["clarification_history"]) == 2

    # Original quotation preserved separately from clarification evidence
    assert len(updated["confirmed_requirements"]) == 1
    payment_req = updated["confirmed_requirements"][0]
    assert payment_req["name"] == "Payment integration"
    assert payment_req["evidence"] == [{"quote": "payment integration"}]
    assert len(payment_req["clarification_evidence"]) == 1
    assert payment_req["clarification_evidence"][0]["question_id"] == q["id"]
    assert payment_req["clarification_evidence"][0]["question"] == vague.json()["follow_up_question"]
    assert payment_req["clarification_evidence"][0]["answer"] == "Use Stripe."
    assert updated["clarification_history"][0]["original_question"] == "Which payment provider should be used?"
