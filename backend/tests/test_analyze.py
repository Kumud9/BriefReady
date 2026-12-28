import asyncio
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_analyze_allows_guest_and_rejects_invalid_bearer() -> None:
    # Public guest request succeeds without Authorization header
    mock_result = {
        "items": [
            {
                "field": "project_type",
                "value": "Website",
                "status": "confirmed",
                "evidence": "Build a modern website",
            }
        ],
        "questions": [],
        "checklist": ["Website"],
    }
    with patch("app.routes.analyze", return_value=mock_result):
        guest_res = client.post(
            "/api/analyze", json={"message": "Build a modern website quickly."}
        )
    assert guest_res.status_code == 200

    # Invalid Bearer token is still rejected strictly (never silently downgraded)
    bad_auth = client.post(
        "/api/analyze",
        json={"message": "Build a modern website quickly."},
        headers={"Authorization": "Bearer invalid.jwt.token"},
    )
    assert bad_auth.status_code == 401
    assert bad_auth.json()["error"]["code"] == "INVALID_TOKEN"


def test_analyze_success() -> None:
    mock_result = {
        "items": [
            {
                "field": "project_type",
                "value": "Website",
                "status": "confirmed",
                "evidence": "Build a modern website",
            },
            {
                "field": "timeline",
                "value": "Quickly",
                "status": "unclear",
                "evidence": "quickly",
            },
            {
                "field": "budget",
                "value": None,
                "status": "missing",
                "evidence": None,
            },
        ],
        "questions": [
            {"priority": 2, "text": "What exact deadline do you mean by 'quickly'?"},
            {"priority": 1, "text": "What is your target budget range?"},
        ],
        "checklist": [
            "Confirm target budget range",
            "Set exact launch date",
        ],
    }

    with patch("app.routes.analyze", return_value=mock_result):
        response = client.post(
            "/api/analyze", json={"message": "Build a modern website quickly."}
        )

    assert response.status_code == 200
    data = response.json()
    assert len(data["items"]) == 3
    assert data["items"][0]["status"] == "confirmed"
    assert data["questions"][0]["priority"] == 1
    assert data["questions"][1]["priority"] == 2
    assert len(data["checklist"]) == 2


def test_analyze_empty_message() -> None:
    response = client.post("/api/analyze", json={"message": "   "})

    assert response.status_code == 422
    data = response.json()
    assert data["error"]["code"] == "VALIDATION_ERROR"


def test_analyze_too_long_message() -> None:
    response = client.post("/api/analyze", json={"message": "a" * 5001})

    assert response.status_code == 422
    data = response.json()
    assert data["error"]["code"] == "VALIDATION_ERROR"


def test_analyze_invented_evidence_is_rejected() -> None:
    mock_result = {
        "items": [
            {
                "field": "project_type",
                "value": "Website",
                "status": "confirmed",
                "evidence": "modern website",
            },
            {
                "field": "budget",
                "value": "$5000",
                "status": "confirmed",
                "evidence": "budget is $5000",
            },
        ],
        "questions": [
            {"priority": 1, "text": "What is your budget?"},
        ],
        "checklist": [
            "Design the Website",
            "Allocate $5000 budget",
        ],
    }

    with patch("app.routes.analyze", return_value=mock_result):
        response = client.post(
            "/api/analyze", json={"message": "Build a modern website quickly."}
        )

    assert response.status_code == 200
    data = response.json()
    budget_item = data["items"][1]
    assert budget_item["field"] == "budget"
    assert budget_item["status"] == "missing"
    assert budget_item["value"] is None
    assert budget_item["evidence"] is None
    assert data["checklist"] == ["Design the Website"]


def test_analyze_broken_ai_output_retries_once_then_502() -> None:
    with patch("app.routes.analyze", return_value={"broken": "output"}) as mock_ai:
        response = client.post(
            "/api/analyze", json={"message": "Build a modern website quickly."}
        )

    assert response.status_code == 502
    assert mock_ai.call_count == 2
    assert response.json()["error"]["code"] == "AI_ERROR"


def test_analyze_timeout_returns_504() -> None:
    with patch("app.routes.analyze", side_effect=asyncio.TimeoutError):
        response = client.post(
            "/api/analyze", json={"message": "Build a modern website quickly."}
        )

    assert response.status_code == 504
    assert response.json()["error"]["code"] == "AI_TIMEOUT"


def test_analyze_hinglish_message() -> None:
    hinglish_msg = (
        "Hume ek simple ecommerce website chahiye next month tak, "
        "budget abhi decide nahi hai."
    )
    mock_result = {
        "items": [
            {
                "field": "project_type",
                "value": "Ecommerce website",
                "status": "confirmed",
                "evidence": "simple ecommerce website",
            },
            {
                "field": "timeline",
                "value": "Next month",
                "status": "unclear",
                "evidence": "next month tak",
            },
            {
                "field": "budget",
                "value": None,
                "status": "missing",
                "evidence": None,
            },
        ],
        "questions": [
            {
                "priority": 1,
                "text": "What is your estimated budget range for this ecommerce website?",
            },
            {
                "priority": 2,
                "text": "What exact launch date next month are you targeting?",
            },
        ],
        "checklist": [
            "Confirm ecommerce website features",
            "Finalize launch date for next month",
        ],
    }

    with patch("app.routes.analyze", return_value=mock_result):
        response = client.post("/api/analyze", json={"message": hinglish_msg})

    assert response.status_code == 200
    data = response.json()
    assert data["items"][0]["status"] == "confirmed"
    assert data["items"][1]["status"] == "unclear"
    assert data["items"][2]["status"] == "missing"
