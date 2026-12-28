from types import SimpleNamespace

from ai import extraction
from ai.brief import generate_project_brief
from ai.prompts import EXTRACTION_PROMPT
from ai.schemas import (
    Evidence,
    MissingInformation,
    ProjectAnalysis,
    Requirement,
    UnresolvedDetail,
)


def _mock_gemini_client(analysis: ProjectAnalysis):
    payload_json = analysis.model_dump_json()

    class MockModels:
        def generate_content(self, **kwargs):
            return SimpleNamespace(text=payload_json)

    return SimpleNamespace(models=MockModels())


def test_parent_requirement_linked_with_missing_child_details_and_no_duplicate_pending():
    request = "Build a student task management platform with a notification system."
    analysis = ProjectAnalysis(
        project_summary="Student task management platform with a notification system.",
        requirements=[
            Requirement(
                name="Student task management platform",
                description="Platform for students to manage tasks.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="student task management platform")],
                priority="high",
            ),
            Requirement(
                name="Notification system",
                description="Notify students about tasks, though delivery channels are unspecified.",
                category="feature",
                status="unclear",
                evidence=[Evidence(quote="notification system")],
                priority="medium",
                clarification_question="How should notifications work?",
            ),
        ],
        missing_information=[
            MissingInformation(
                name="Notification delivery channels",
                description="Delivery channels such as email, push, or in-app alerts are unspecified.",
                category="feature",
                priority="medium",
                clarification_question=(
                    "Should notifications be sent via email, push notifications, or in-app alerts?"
                ),
            )
        ],
    )

    # Child detail should be linked under Notification system instead of floating unlinked
    assert analysis.missing_information == []
    notif_req = next(r for r in analysis.requirements if r.name == "Notification system")
    assert len(notif_req.unresolved_details) == 1
    assert notif_req.unresolved_details[0].detail == "Notification delivery channels"
    assert notif_req.evidence[0].quote == "notification system"

    brief = generate_project_brief(analysis, original_request=request)

    # Brief links missing detail to Notification system and avoids duplicate pending items
    missing_by_name = {m.field_name: m for m in brief.missing_information}
    assert "Notification delivery channels" in missing_by_name
    assert missing_by_name["Notification delivery channels"].source_requirement == "Notification system"
    assert missing_by_name["Notification delivery channels"].source_requirement_id == "unclear-1"

    pending_names = [p.name for p in brief.scope_boundaries.pending_confirmation]
    assert "Notification delivery channels" in pending_names
    assert "Notification system" not in pending_names
    assert len([q for q in brief.clarification_questions if "notif" in q.question.lower()]) == 1
    assert brief.unclear_requirements[0].original_evidence == [
        Evidence(quote="notification system")
    ]


def test_duplicate_notification_requirements_do_not_repeat_question():
    analysis = ProjectAnalysis(
        project_summary="Task platform with reminders and notification channels.",
        requirements=[
            Requirement(
                name="Notification system",
                description="Send notifications for deadlines.",
                category="feature",
                status="unclear",
                evidence=[Evidence(quote="notification system")],
                priority="medium",
                unresolved_details=[
                    UnresolvedDetail(
                        detail="Notification delivery channels",
                        status="missing",
                        priority="medium",
                        clarification_question=(
                            "Which notification delivery channels should be supported?"
                        ),
                    )
                ],
                clarification_question="Which notification delivery channels are needed?",
            )
        ],
        missing_information=[
            MissingInformation(
                name="Notification delivery channels",
                description="Duplicate missing info entry for channels.",
                category="feature",
                priority="medium",
                clarification_question="Should notifications use email or browser push?",
            )
        ],
    )

    brief = generate_project_brief(analysis)
    notif_questions = [
        q for q in brief.clarification_questions if "notification" in q.question.lower()
    ]
    assert len(notif_questions) == 1
    assert len(brief.missing_information) == 1
    assert len(brief.scope_boundaries.pending_confirmation) == 1


def test_optional_design_preferences_prioritized_low_with_optional_clarity():
    analysis = ProjectAnalysis(
        project_summary="Student task platform with modern visual style.",
        requirements=[
            Requirement(
                name="Student task platform",
                description="Task platform for students.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="student task platform")],
                priority="high",
            ),
            Requirement(
                name="Modern visual design",
                description="Subjective aesthetic preference not essential to functional scope.",
                category="design",
                status="unclear",
                evidence=[Evidence(quote="modern visual style")],
                priority="low",
                clarification_question="Do you have any preferred color palette or visual references?",
            ),
        ],
    )

    brief = generate_project_brief(analysis)
    design_q = next(
        q for q in brief.clarification_questions if q.linked_item_name == "Modern visual design"
    )
    assert design_q.priority == "low"
    assert "optional" in design_q.question.lower()
    assert "non-blocking" in brief.unclear_requirements[0].why_clarification_is_needed.lower() or (
        "optional" in brief.unclear_requirements[0].why_clarification_is_needed.lower()
    )


def test_neutral_security_and_privacy_replaces_unrequested_region_specific_laws(
    monkeypatch,
):
    raw_request = (
        "Build a student task management platform with login, task reminders, "
        "and deliver it within 6 weeks."
    )
    llm_analysis = ProjectAnalysis(
        project_summary="Student task management platform with login and task reminders.",
        requirements=[
            Requirement(
                name="Student task management platform",
                description="Task platform for students.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="student task management platform")],
                priority="high",
            ),
            Requirement(
                name="User login",
                description="Support user login.",
                category="feature",
                status="confirmed",
                evidence=[Evidence(quote="login")],
                priority="high",
            ),
        ],
        missing_information=[
            MissingInformation(
                name="FERPA compliance requirements",
                description="Determine whether the student platform must follow US FERPA rules.",
                category="constraint",
                priority="high",
                clarification_question="Does the platform need to comply with FERPA regulations?",
            )
        ],
    )
    monkeypatch.setattr(
        extraction, "get_client", lambda: _mock_gemini_client(llm_analysis)
    )

    verified = extraction.extract_requirements(raw_request)
    brief = generate_project_brief(verified, original_request=raw_request)

    combined_text = " ".join(
        [m.field_name + " " + m.description for m in brief.missing_information]
        + [q.question for q in brief.clarification_questions]
    ).lower()
    assert "ferpa" not in combined_text
    assert any(
        term in combined_text for term in ("security", "privacy", "regulatory")
    )


def test_multiple_missing_details_under_one_confirmed_requirement_preserve_links():
    raw_request = (
        "Build a student task management platform with a task dashboard and user authentication."
    )
    analysis = ProjectAnalysis(
        project_summary="Student task management platform with dashboard and auth.",
        requirements=[
            Requirement(
                name="Task dashboard",
                description="Provide a centralized task dashboard for students.",
                category="feature",
                status="confirmed",
                evidence=[Evidence(quote="task dashboard")],
                priority="high",
                unresolved_details=[
                    UnresolvedDetail(
                        detail="Dashboard metrics and widgets",
                        status="missing",
                        priority="high",
                        clarification_question="Which task metrics and widgets should appear on the dashboard?",
                    ),
                    UnresolvedDetail(
                        detail="Dashboard visual theme preference",
                        status="missing",
                        priority="low",
                        clarification_question="Do you prefer a light theme, dark theme, or toggle?",
                    ),
                ],
            )
        ],
    )

    brief = generate_project_brief(analysis, original_request=raw_request)

    assert [r.name for r in brief.confirmed_requirements] == ["Task dashboard"]
    assert brief.confirmed_requirements[0].evidence == [Evidence(quote="task dashboard")]
    assert len(brief.missing_information) == 2
    for m in brief.missing_information:
        assert m.source_requirement == "Task dashboard"
        assert m.source_requirement_id == "req-1"
    # Priority ordering preserved: high before low
    assert [m.priority for m in brief.missing_information] == ["high", "low"]


def test_prompts_and_evidence_grounding_preserved():
    lower = EXTRACTION_PROMPT.lower()
    assert "ferpa" in lower
    assert "jurisdiction-neutral" in lower or "region-specific" in lower
    assert "optional visual" in lower or "low" in lower
    assert "unresolved_details" in lower

    # Ensure ungrounded items are never confirmed even with child details
    raw_request = "Build a student task management platform."
    analysis = ProjectAnalysis(
        project_summary="Student task management platform.",
        requirements=[
            Requirement(
                name="Student task management platform",
                description="Core platform.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="student task management platform")],
                priority="high",
            ),
            Requirement(
                name="AI Tutor",
                description="Hallucinated feature.",
                category="feature",
                status="confirmed",
                evidence=[Evidence(quote="AI-powered tutor chatbot")],
                priority="high",
            ),
        ],
    )
    verified = extraction.verify_evidence_with_report(raw_request, analysis)
    assert [r.name for r in verified.analysis.requirements] == [
        "Student task management platform"
    ]
    assert len(verified.rejected_evidence) == 1


def test_partial_child_resolution_updates_what_remains_unclear_without_auto_confirming_parent():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    raw_request = "Build a task app with a notification system."
    analysis = ProjectAnalysis(
        project_summary="Task app with a notification system.",
        requirements=[
            Requirement(
                name="Notification system",
                description="Send task notifications, though channels and timing are unspecified.",
                category="feature",
                status="unclear",
                evidence=[Evidence(quote="notification system")],
                priority="medium",
                unresolved_details=[
                    UnresolvedDetail(
                        detail="Notification delivery channels",
                        status="missing",
                        priority="medium",
                        clarification_question="Which notification delivery channels should be supported?",
                    ),
                    UnresolvedDetail(
                        detail="Notification lead time",
                        status="missing",
                        priority="low",
                        clarification_question="Optional preference: How far in advance should reminders fire?",
                    ),
                ],
            )
        ],
    )

    gen = client.post(
        "/api/generate-brief",
        json={"project_request": raw_request, "analysis": analysis.model_dump()},
    )
    assert gen.status_code == 200
    brief = gen.json()
    sid = brief["session_id"]
    gtok = brief["guest_token"]
    ch_q = next(q for q in brief["clarification_questions"] if "channels" in q["question"].lower())

    ans = client.post(
        "/api/clarifications/answer",
        json={"session_id": sid, "question_id": ch_q["id"], "answer": "Email and in-app alerts"},
        headers={"X-Guest-Token": gtok},
    )
    assert ans.status_code == 200
    assert ans.json()["resolved"] is True

    upd = client.post(
        "/api/generate-brief/updated",
        json={"session_id": sid},
        headers={"X-Guest-Token": gtok},
    )
    assert upd.status_code == 200
    upd_body = upd.json()
    # Parent remains unclear because Notification lead time is still pending
    assert len(upd_body["unclear_requirements"]) == 1
    assert upd_body["confirmed_requirements"] == []
    assert "Notification delivery channels" not in upd_body["unclear_requirements"][0]["what_remains_unclear"]
    assert "Notification lead time" in upd_body["unclear_requirements"][0]["what_remains_unclear"]
