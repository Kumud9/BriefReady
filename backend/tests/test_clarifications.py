import pytest
from fastapi.testclient import TestClient

from ai.clarifications import default_session_store
from ai.main import app
from ai.schemas import (
    Evidence,
    MissingInformation,
    ProjectAnalysis,
    Requirement,
    UnresolvedDetail,
)


@pytest.fixture(autouse=True)
def reset_clarification_store():
    default_session_store.clear()
    yield
    default_session_store.clear()


def _sample_analysis_for_clarifications() -> ProjectAnalysis:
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
                description="The application should remind students about upcoming deadlines.",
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
                name="Target delivery date",
                description="Client said as soon as possible without a concrete date.",
                category="deadline",
                evidence=[Evidence(quote="as soon as possible")],
                priority="high",
                clarification_question="What is the expected delivery date?",
            )
        ],
    )


def _secondary_analysis_with_extra_question() -> ProjectAnalysis:
    analysis = _sample_analysis_for_clarifications()
    analysis.missing_information.append(
        MissingInformation(
            name="Target audience",
            description="Intended student education level is unspecified.",
            category="audience",
            priority="medium",
            clarification_question="Which student groups (high school, university, or both) will use the app?",
        )
    )
    return analysis


def _start_brief_session(
    client: TestClient,
    analysis: ProjectAnalysis | None = None,
) -> dict:
    payload = analysis or _sample_analysis_for_clarifications()
    resp = client.post(
        "/generate-brief",
        json={"analysis": payload.model_dump()},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["session_id"]
    return body


def test_valid_clarification_answer_resolves_unclear_requirement_and_preserves_evidence():
    client = TestClient(app)
    initial = _start_brief_session(client)
    sid = initial["session_id"]

    reminder_q = next(
        q
        for q in initial["clarification_questions"]
        if q["linked_item_name"] == "Task Reminders"
    )
    original_unclear_id = reminder_q["linked_item_id"]

    ans_resp = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": reminder_q["id"],
            "answer": "Both email and browser notifications.",
        },
    )
    assert ans_resp.status_code == 200
    ans_body = ans_resp.json()
    assert ans_body["session_id"] == sid
    assert ans_body["status"] == "answered"
    assert ans_body["resolved"] is True
    assert ans_body["updated_item_status"] == "confirmed"
    assert ans_body["original_question"] == reminder_q["question"]

    updated_resp = client.post(
        "/generate-brief/updated",
        json={"session_id": sid},
    )
    assert updated_resp.status_code == 200
    updated = updated_resp.json()

    assert all(u["name"] != "Task Reminders" for u in updated["unclear_requirements"])
    confirmed_by_name = {r["name"]: r for r in updated["confirmed_requirements"]}
    assert "Task Reminders" in confirmed_by_name
    task_reminders = confirmed_by_name["Task Reminders"]
    assert task_reminders["id"] == original_unclear_id
    assert [e["quote"] for e in task_reminders["evidence"]] == ["task reminders"]
    assert len(task_reminders["clarification_evidence"]) == 1
    assert task_reminders["clarification_evidence"][0]["answer"] == (
        "Both email and browser notifications."
    )
    assert task_reminders["clarification_evidence"][0]["question_id"] == reminder_q["id"]

    checklist_names = [c["requirement_name"] for c in updated["deliverables_checklist"]]
    assert "Task Reminders" in checklist_names
    checklist_item = next(
        c for c in updated["deliverables_checklist"] if c["requirement_name"] == "Task Reminders"
    )
    assert [e["quote"] for e in checklist_item["evidence"]] == ["task reminders"]
    assert len(checklist_item["clarification_evidence"]) == 1

    inclusion_names = [
        i["name"] for i in updated["scope_boundaries"]["confirmed_inclusions"]
    ]
    assert "Task Reminders" in inclusion_names

    pending_q_ids = {q["id"] for q in updated["clarification_questions"]}
    assert reminder_q["id"] not in pending_q_ids
    pending_scope_names = {
        p["name"] for p in updated["scope_boundaries"]["pending_confirmation"]
    }
    assert "Task Reminders" not in pending_scope_names
    assert len(updated["resolved_clarifications"]) == 1


def test_missing_and_invalid_session_id_rejected():
    client = TestClient(app)
    initial = _start_brief_session(client)
    sid = initial["session_id"]

    # Missing session_id on /clarifications/answer -> 422
    missing_sid_answer = client.post(
        "/clarifications/answer",
        json={"question_id": "q-1", "answer": "Stripe"},
    )
    assert missing_sid_answer.status_code == 422

    # Missing session_id or body on /generate-brief/updated -> 422
    missing_sid_update = client.post("/generate-brief/updated", json={})
    assert missing_sid_update.status_code == 422
    no_body_update = client.post("/generate-brief/updated")
    assert no_body_update.status_code == 422

    # Whitespace-only session_id -> 400
    blank_sid_answer = client.post(
        "/clarifications/answer",
        json={"session_id": "   ", "question_id": "q-1", "answer": "Stripe"},
    )
    assert blank_sid_answer.status_code == 400
    blank_sid_update = client.post(
        "/generate-brief/updated",
        json={"session_id": "   "},
    )
    assert blank_sid_update.status_code == 400

    # Invalid / unknown session_id -> 404
    bad_sid_answer = client.post(
        "/clarifications/answer",
        json={"session_id": "nonexistent-session", "question_id": "q-1", "answer": "Stripe"},
    )
    assert bad_sid_answer.status_code == 404
    bad_sid_update = client.post(
        "/generate-brief/updated",
        json={"session_id": "nonexistent-session"},
    )
    assert bad_sid_update.status_code == 404

    # Unknown question_id within valid session -> 404
    unknown_q = client.post(
        "/clarifications/answer",
        json={"session_id": sid, "question_id": "q-999", "answer": "Stripe"},
    )
    assert unknown_q.status_code == 404

    # Empty answer -> 400
    empty_ans = client.post(
        "/clarifications/answer",
        json={"session_id": sid, "question_id": "q-1", "answer": "   "},
    )
    assert empty_ans.status_code == 400


def test_session_isolation_across_overlapping_and_foreign_question_ids():
    client = TestClient(app)

    session_a = _start_brief_session(client, _sample_analysis_for_clarifications())
    session_b = _start_brief_session(client, _secondary_analysis_with_extra_question())
    sid_a = session_a["session_id"]
    sid_b = session_b["session_id"]
    assert sid_a != sid_b

    # Both sessions independently use overlapping IDs like q-1, q-2, q-3
    ids_a = {q["id"] for q in session_a["clarification_questions"]}
    ids_b = {q["id"] for q in session_b["clarification_questions"]}
    assert ids_a.issubset(ids_b)

    # Question ID belonging only to session_b (the 4th question) must return 404 in session_a
    extra_q_b = next(
        q
        for q in session_b["clarification_questions"]
        if q["linked_item_name"] == "Target audience"
    )
    assert extra_q_b["id"] not in ids_a
    cross_session_resp = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid_a,
            "question_id": extra_q_b["id"],
            "answer": "University students",
        },
    )
    assert cross_session_resp.status_code == 404

    # Answer overlapping question q-1 in session_a ONLY
    q1_a = next(q for q in session_a["clarification_questions"] if q["id"] == "q-1")
    ans_a = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid_a,
            "question_id": q1_a["id"],
            "answer": "Stripe",
        },
    )
    assert ans_a.status_code == 200
    assert ans_a.json()["resolved"] is True

    # Regenerate both briefs and verify session_b was NOT modified
    updated_a = client.post(
        "/generate-brief/updated",
        json={"session_id": sid_a},
    ).json()
    updated_b = client.post(
        "/generate-brief/updated",
        json={"session_id": sid_b},
    ).json()

    assert all(q["id"] != "q-1" for q in updated_a["clarification_questions"])
    assert len(updated_a["resolved_clarifications"]) == 1

    assert any(q["id"] == "q-1" for q in updated_b["clarification_questions"])
    assert updated_b["resolved_clarifications"] == []
    assert any(
        m["field_name"] == "Payment provider" for m in updated_b["missing_information"]
    )
    payment_b = next(
        r for r in updated_b["confirmed_requirements"] if r["name"] == "Payment integration"
    )
    assert payment_b["clarification_evidence"] == []


def test_insufficient_answer_needs_follow_up_then_concrete_date_resolves():
    client = TestClient(app)
    initial = _start_brief_session(client)
    sid = initial["session_id"]

    deadline_q = next(
        q
        for q in initial["clarification_questions"]
        if q["linked_item_name"] == "Target delivery date"
    )

    vague_resp = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": deadline_q["id"],
            "answer": "Soon.",
        },
    )
    assert vague_resp.status_code == 200
    vague_body = vague_resp.json()
    assert vague_body["status"] == "needs_follow_up"
    assert vague_body["resolved"] is False
    assert vague_body["follow_up_question"] is not None

    mid_brief = client.post(
        "/generate-brief/updated",
        json={"session_id": sid},
    ).json()
    assert any(
        m["field_name"] == "Target delivery date"
        for m in mid_brief["missing_information"]
    )
    q_after = next(
        q
        for q in mid_brief["clarification_questions"]
        if q["id"] == deadline_q["id"]
    )
    assert q_after["question"] == vague_body["follow_up_question"]

    concrete_resp = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": deadline_q["id"],
            "answer": "November 30, 2026",
        },
    )
    assert concrete_resp.status_code == 200
    assert concrete_resp.json()["status"] == "answered"
    assert concrete_resp.json()["resolved"] is True

    final_brief = client.post(
        "/generate-brief/updated",
        json={"session_id": sid},
    ).json()
    assert all(
        m["field_name"] != "Target delivery date"
        for m in final_brief["missing_information"]
    )
    assert all(
        q["id"] != deadline_q["id"] for q in final_brief["clarification_questions"]
    )


def test_unresolved_answer_keeps_question_and_item_pending():
    client = TestClient(app)
    initial = _start_brief_session(client)
    sid = initial["session_id"]

    provider_q = next(
        q
        for q in initial["clarification_questions"]
        if "Payment provider" in q["linked_item_name"]
    )

    resp = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": provider_q["id"],
            "answer": "I don't know yet.",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "unresolved"
    assert body["resolved"] is False

    updated = client.post(
        "/generate-brief/updated",
        json={"session_id": sid},
    ).json()
    assert any(
        q["id"] == provider_q["id"] for q in updated["clarification_questions"]
    )
    assert any(
        m["field_name"] == "Payment provider" for m in updated["missing_information"]
    )


def test_multiple_clarification_answers_and_unresolved_detail_resolution():
    client = TestClient(app)
    initial = _start_brief_session(client)
    sid = initial["session_id"]

    q_by_name = {q["linked_item_name"]: q for q in initial["clarification_questions"]}
    provider_q = q_by_name["Payment integration: Payment provider"]
    deadline_q = q_by_name["Target delivery date"]
    reminder_q = q_by_name["Task Reminders"]

    r1 = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": provider_q["id"],
            "answer": "Stripe",
        },
    )
    r2 = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": deadline_q["id"],
            "answer": "Within 6 weeks",
        },
    )
    assert r1.status_code == 200 and r1.json()["resolved"] is True
    assert r2.status_code == 200 and r2.json()["resolved"] is True

    updated = client.post(
        "/generate-brief/updated",
        json={"session_id": sid},
    ).json()

    assert [q["id"] for q in updated["clarification_questions"]] == [reminder_q["id"]]
    assert updated["missing_information"] == []

    payment_req = next(
        r
        for r in updated["confirmed_requirements"]
        if r["name"] == "Payment integration"
    )
    assert [e["quote"] for e in payment_req["evidence"]] == ["payment integration"]
    assert [ce["answer"] for ce in payment_req["clarification_evidence"]] == ["Stripe"]
    assert len(updated["resolved_clarifications"]) == 2


def test_duplicate_answer_submission_does_not_duplicate_evidence():
    client = TestClient(app)
    initial = _start_brief_session(client)
    sid = initial["session_id"]

    reminder_q = next(
        q
        for q in initial["clarification_questions"]
        if q["linked_item_name"] == "Task Reminders"
    )

    first = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": reminder_q["id"],
            "answer": "Both email and browser notifications.",
        },
    )
    second = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": reminder_q["id"],
            "answer": "  both email and browser notifications  ",
        },
    )

    assert first.status_code == 200
    assert first.json()["duplicate_submission"] is False
    assert second.status_code == 200
    assert second.json()["duplicate_submission"] is True

    updated = client.post(
        "/generate-brief/updated",
        json={"session_id": sid},
    ).json()
    task_reminders = next(
        r for r in updated["confirmed_requirements"] if r["name"] == "Task Reminders"
    )
    assert len(task_reminders["clarification_evidence"]) == 1
    assert len(updated["resolved_clarifications"]) == 1


def test_technology_clarification_propagates_to_confirmed_technologies():
    analysis = ProjectAnalysis(
        project_summary="Build a React student planner with unclear tech stack.",
        requirements=[
            Requirement(
                name="React Frontend",
                description="Use React for the frontend.",
                category="technology",
                status="confirmed",
                evidence=[Evidence(quote="React")],
                priority="high",
            ),
            Requirement(
                name="Task Reminders",
                description="Send reminders for upcoming deadlines.",
                category="feature",
                status="unclear",
                evidence=[Evidence(quote="reminders")],
                priority="medium",
                clarification_question=(
                    "Should reminders be sent through email, browser notifications, or both?"
                ),
            ),
        ],
        missing_information=[
            MissingInformation(
                name="Technology Stack",
                description="Backend and database technologies are not specified.",
                category="technology",
                priority="high",
                clarification_question="Which backend and database technologies should be used?",
            )
        ],
    )

    client = TestClient(app)
    initial = _start_brief_session(client, analysis)
    sid = initial["session_id"]

    tech_q = next(
        q
        for q in initial["clarification_questions"]
        if q["linked_item_name"] == "Technology Stack"
    )
    reminder_q = next(
        q
        for q in initial["clarification_questions"]
        if q["linked_item_name"] == "Task Reminders"
    )

    # Answer technology clarification
    tech_resp = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": tech_q["id"],
            "answer": "Use FastAPI for the backend and PostgreSQL for the database.",
        },
    )
    assert tech_resp.status_code == 200
    assert tech_resp.json()["resolved"] is True

    # Answer unrelated feature clarification mentioning email/browser (must NOT infer tech)
    rem_resp = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": reminder_q["id"],
            "answer": "Send reminders through both email and browser notifications.",
        },
    )
    assert rem_resp.status_code == 200

    updated = client.post(
        "/generate-brief/updated",
        json={"session_id": sid},
    ).json()

    techs = {
        t["name"]: t for t in updated["project_overview"]["confirmed_technologies"]
    }
    assert set(techs.keys()) == {"React Frontend", "FastAPI", "PostgreSQL"}

    assert techs["React Frontend"]["confirmation_source"] == "original_request"
    assert techs["React Frontend"]["role"] == "frontend"
    assert [e["quote"] for e in techs["React Frontend"]["evidence"]] == ["React"]
    assert techs["React Frontend"]["clarification_evidence"] == []

    assert techs["FastAPI"]["confirmation_source"] == "clarification"
    assert techs["FastAPI"]["role"] == "backend"
    assert techs["FastAPI"]["clarification_question_id"] == tech_q["id"]
    assert techs["FastAPI"]["evidence"] == []
    assert len(techs["FastAPI"]["clarification_evidence"]) == 1

    assert techs["PostgreSQL"]["confirmation_source"] == "clarification"
    assert techs["PostgreSQL"]["role"] == "database"
    assert techs["PostgreSQL"]["clarification_question_id"] == tech_q["id"]
    assert techs["PostgreSQL"]["evidence"] == []
    assert len(techs["PostgreSQL"]["clarification_evidence"]) == 1


def test_unconfirmed_technology_answer_not_promoted_to_confirmed_technologies():
    analysis = ProjectAnalysis(
        project_summary="Web application missing technology stack.",
        requirements=[
            Requirement(
                name="Web App",
                description="Build a web application.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="web application")],
                priority="high",
            )
        ],
        missing_information=[
            MissingInformation(
                name="Technology Stack",
                description="Backend and database technologies not specified.",
                category="technology",
                priority="high",
                clarification_question="Which backend and database technologies should be used?",
            )
        ],
    )

    client = TestClient(app)
    initial = _start_brief_session(client, analysis)
    sid = initial["session_id"]

    tech_q = initial["clarification_questions"][0]
    resp = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": tech_q["id"],
            "answer": "Up to you.",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "needs_follow_up"
    assert resp.json()["resolved"] is False

    updated = client.post(
        "/generate-brief/updated",
        json={"session_id": sid},
    ).json()
    assert updated["project_overview"]["confirmed_technologies"] == []


def test_clarified_requirement_updates_description_checklist_and_scope_consistently():
    analysis = ProjectAnalysis(
        project_summary="Student task app with deadline reminders.",
        requirements=[
            Requirement(
                name="Task Reminders",
                description="Send reminders for upcoming deadlines.",
                category="feature",
                status="unclear",
                evidence=[Evidence(quote="reminders for upcoming deadlines")],
                priority="medium",
                clarification_question=(
                    "Should reminders be sent through email, browser notifications, or both?"
                ),
            )
        ],
    )

    client = TestClient(app)
    initial = _start_brief_session(client, analysis)
    sid = initial["session_id"]
    q_id = initial["clarification_questions"][0]["id"]

    client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": q_id,
            "answer": "Send reminders through both email and browser notifications.",
        },
    )

    updated = client.post(
        "/generate-brief/updated",
        json={"session_id": sid},
    ).json()

    expected_desc = (
        "The application should send reminders for upcoming deadlines "
        "through both email and browser notifications."
    )
    req = updated["confirmed_requirements"][0]
    chk = updated["deliverables_checklist"][0]
    inc = updated["scope_boundaries"]["confirmed_inclusions"][0]

    assert req["description"] == expected_desc
    assert expected_desc in chk["title"]
    assert inc["description"] == expected_desc

    # Original evidence strictly preserved; clarification answer kept separate
    assert [e["quote"] for e in req["evidence"]] == [
        "reminders for upcoming deadlines"
    ]
    assert [ce["answer"] for ce in req["clarification_evidence"]] == [
        "Send reminders through both email and browser notifications."
    ]
    assert [e["quote"] for e in chk["evidence"]] == [
        "reminders for upcoming deadlines"
    ]
    assert [e["quote"] for e in inc["evidence"]] == [
        "reminders for upcoming deadlines"
    ]


def test_as_soon_as_possible_answer_remains_unresolved_then_resolves_with_date():
    client = TestClient(app)
    initial = _start_brief_session(client)
    sid = initial["session_id"]

    deadline_q = next(
        q
        for q in initial["clarification_questions"]
        if q["linked_item_name"] == "Target delivery date"
    )

    vague = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": deadline_q["id"],
            "answer": "As soon as possible",
        },
    )
    assert vague.status_code == 200
    vague_body = vague.json()
    assert vague_body["status"] == "needs_follow_up"
    assert vague_body["resolved"] is False
    assert vague_body["original_question"] == deadline_q["question"]
    assert vague_body["answer"] == "As soon as possible"
    assert vague_body["follow_up_question"] is not None

    mid = client.post(
        "/generate-brief/updated",
        json={"session_id": sid},
    ).json()
    assert any(
        m["field_name"] == "Target delivery date" for m in mid["missing_information"]
    )
    assert len(mid["clarification_history"]) == 1
    assert mid["clarification_history"][0]["status"] == "needs_follow_up"
    assert mid["clarification_history"][0]["answer"] == "As soon as possible"

    # Provide concrete deadline afterward
    concrete = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": deadline_q["id"],
            "answer": "December 15, 2026",
        },
    )
    assert concrete.status_code == 200
    assert concrete.json()["status"] == "answered"
    assert concrete.json()["resolved"] is True

    final = client.post(
        "/generate-brief/updated",
        json={"session_id": sid},
    ).json()
    assert all(
        m["field_name"] != "Target delivery date" for m in final["missing_information"]
    )
    assert all(
        q["id"] != deadline_q["id"] for q in final["clarification_questions"]
    )
    assert len(final["clarification_history"]) == 2
    assert final["clarification_history"][0]["status"] == "needs_follow_up"
    assert final["clarification_history"][1]["status"] == "answered"


def test_session_persists_and_restores_across_application_restart(tmp_path):
    from ai.brief import generate_project_brief
    from ai.clarifications import (
        ClarificationSessionStore,
        regenerate_updated_brief,
        submit_clarification_answer,
    )

    db_file = tmp_path / "persisted_restart.db"
    original_request = (
        "Build a student task app with task reminders, payment integration, "
        "and delivery as soon as possible."
    )

    # 1. Initial store/process creates two independent sessions and submits answers
    store_before_restart = ClarificationSessionStore(db_path=db_file)
    analysis_a = _sample_analysis_for_clarifications()
    brief_a = generate_project_brief(analysis_a)
    session_a = store_before_restart.create_session(
        analysis=analysis_a,
        brief=brief_a,
        original_request=original_request,
    )

    analysis_b = _secondary_analysis_with_extra_question()
    brief_b = generate_project_brief(analysis_b)
    session_b = store_before_restart.create_session(
        analysis=analysis_b,
        brief=brief_b,
        original_request=original_request,
    )

    reminder_q = next(
        q
        for q in brief_a.clarification_questions
        if q.linked_item_name == "Task Reminders"
    )
    deadline_q = next(
        q
        for q in brief_a.clarification_questions
        if q.linked_item_name == "Target delivery date"
    )

    submit_clarification_answer(
        question_id=reminder_q.id,
        answer="Send reminders through both email and browser notifications.",
        session_id=session_a.session_id,
        store=store_before_restart,
    )
    submit_clarification_answer(
        question_id=deadline_q.id,
        answer="As soon as possible",
        session_id=session_a.session_id,
        store=store_before_restart,
    )

    # 2. Simulate process restart by discarding store_before_restart and opening a new store
    del store_before_restart
    store_after_restart = ClarificationSessionStore(db_path=db_file)

    restored_a = store_after_restart.get_session(session_a.session_id)
    restored_b = store_after_restart.get_session(session_b.session_id)

    assert restored_a.original_request == original_request
    assert len(restored_a.answer_history) == 2
    assert restored_a.answer_history[0].resolved is True
    assert restored_a.answer_history[1].status == "needs_follow_up"
    assert restored_b.answer_history == []

    # Generate updated brief for session A after restart
    updated_a = regenerate_updated_brief(
        session_id=session_a.session_id,
        store=store_after_restart,
    )
    confirmed_names_a = {r.name for r in updated_a.confirmed_requirements}
    assert "Task Reminders" in confirmed_names_a
    assert all(q.id != reminder_q.id for q in updated_a.clarification_questions)
    assert any(q.id == deadline_q.id for q in updated_a.clarification_questions)
    assert len(updated_a.clarification_history) == 2

    # Session B remained completely isolated across restart
    updated_b = regenerate_updated_brief(
        session_id=session_b.session_id,
        store=store_after_restart,
    )
    assert updated_b.clarification_history == []
    assert any(u.name == "Task Reminders" for u in updated_b.unclear_requirements)


def test_fastapi_lifespan_restores_persisted_sessions_after_memory_wipe():
    original_request = (
        "Build a student task app with task reminders, payment integration, "
        "and delivery as soon as possible."
    )

    with TestClient(app) as client_before:
        initial = client_before.post(
            "/generate-brief",
            json={
                "project_request": original_request,
                "analysis": _sample_analysis_for_clarifications().model_dump(),
            },
        ).json()
        sid = initial["session_id"]
        provider_q = next(
            q
            for q in initial["clarification_questions"]
            if "Payment provider" in q["linked_item_name"]
        )
        ans = client_before.post(
            "/clarifications/answer",
            json={
                "session_id": sid,
                "question_id": provider_q["id"],
                "answer": "Stripe",
            },
        )
        assert ans.status_code == 200

    # Wipe in-memory cache without touching SQLite to simulate Uvicorn worker restart
    default_session_store._sessions.clear()

    # Re-enter FastAPI lifespan startup
    with TestClient(app) as client_after:
        updated_resp = client_after.post(
            "/generate-brief/updated",
            json={"session_id": sid},
        )
        assert updated_resp.status_code == 200
        updated = updated_resp.json()

        assert updated["session_id"] == sid
        assert len(updated["resolved_clarifications"]) == 1
        assert updated["resolved_clarifications"][0]["answer"] == "Stripe"
        assert all(
            q["id"] != provider_q["id"] for q in updated["clarification_questions"]
        )

        # Unknown session still returns 404 after restart
        missing_resp = client_after.post(
            "/generate-brief/updated",
            json={"session_id": "does-not-exist"},
        )
        assert missing_resp.status_code == 404


def test_delivery_timeframe_clarification_propagates_to_project_timeline_without_fabricating_date():
    analysis = ProjectAnalysis(
        project_summary=(
            "Build a student task app with task reminders, unspecified tech stack, "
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
                name="Delivery Deadline",
                description="Requested as soon as possible without a concrete timeframe.",
                category="deadline",
                evidence=[Evidence(quote="as soon as possible")],
                priority="high",
                clarification_question="What is the expected delivery date?",
            ),
            MissingInformation(
                name="Technology Stack",
                description="Backend and database technologies are not specified.",
                category="technology",
                priority="high",
                clarification_question="Which backend and database technologies should be used?",
            ),
        ],
    )

    client = TestClient(app)
    initial = _start_brief_session(client, analysis)
    sid = initial["session_id"]

    # Initially timeline is unspecified, preserving original urgency quote separately
    assert initial["project_timeline"]["delivery_timeframe"] is None
    assert initial["project_timeline"]["confirmation_source"] == "unspecified"
    assert [e["quote"] for e in initial["project_timeline"]["evidence"]] == [
        "as soon as possible"
    ]
    assert initial["project_timeline"]["clarification_evidence"] == []

    q_by_name = {q["linked_item_name"]: q for q in initial["clarification_questions"]}
    deadline_q = q_by_name["Delivery Deadline"]
    tech_q = q_by_name["Technology Stack"]
    reminder_q = q_by_name["Task Reminders"]

    # Resolve all three questions
    r_deadline = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": deadline_q["id"],
            "answer": "The project must be delivered within 6 weeks.",
        },
    )
    r_tech = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": tech_q["id"],
            "answer": "Use FastAPI for the backend and PostgreSQL for the database.",
        },
    )
    r_rem = client.post(
        "/clarifications/answer",
        json={
            "session_id": sid,
            "question_id": reminder_q["id"],
            "answer": "Send reminders through both email and browser notifications.",
        },
    )
    assert r_deadline.status_code == 200 and r_deadline.json()["resolved"] is True
    assert r_tech.status_code == 200 and r_tech.json()["resolved"] is True
    assert r_rem.status_code == 200 and r_rem.json()["resolved"] is True

    updated = client.post(
        "/generate-brief/updated",
        json={"session_id": sid},
    ).json()

    # 1, 2, 3, 4: Timeline captures relative timeframe without inventing a calendar date
    tl = updated["project_timeline"]
    assert tl["delivery_timeframe"] == "Within 6 weeks"
    assert tl["confirmation_source"] == "clarification"
    assert tl["clarification_question_id"] == deadline_q["id"]
    assert [e["quote"] for e in tl["evidence"]] == ["as soon as possible"]
    assert len(tl["clarification_evidence"]) == 1
    assert tl["clarification_evidence"][0]["answer"] == (
        "The project must be delivered within 6 weeks."
    )
    assert not any(char.isdigit() and len(tl["delivery_timeframe"]) == 10 for char in tl["delivery_timeframe"])

    # 5 & 6: No pending questions or missing fields remain, and all other clarified fields match
    assert updated["missing_information"] == []
    assert updated["clarification_questions"] == []
    assert updated["scope_boundaries"]["pending_confirmation"] == []
    assert len(updated["resolved_clarifications"]) == 3

    techs = {
        t["name"]: t for t in updated["project_overview"]["confirmed_technologies"]
    }
    assert techs["FastAPI"]["role"] == "backend"
    assert techs["PostgreSQL"]["role"] == "database"

    task_reminders = next(
        r for r in updated["confirmed_requirements"] if r["name"] == "Task Reminders"
    )
    assert (
        task_reminders["description"]
        == "The application should send reminders for upcoming deadlines through both email and browser notifications."
    )


def test_explicit_original_deadline_sets_project_timeline_from_original_request():
    analysis = ProjectAnalysis(
        project_summary="Launch website by November 30, 2026.",
        requirements=[
            Requirement(
                name="Website",
                description="Build a website.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="website")],
                priority="high",
            ),
            Requirement(
                name="Delivery Deadline",
                description="Launch by November 30, 2026.",
                category="deadline",
                status="confirmed",
                evidence=[Evidence(quote="November 30, 2026")],
                priority="high",
            ),
        ],
    )

    client = TestClient(app)
    initial = _start_brief_session(client, analysis)

    tl = initial["project_timeline"]
    assert tl["delivery_timeframe"] == "November 30, 2026"
    assert tl["confirmation_source"] == "original_request"
    assert tl["clarification_question_id"] is None
    assert [e["quote"] for e in tl["evidence"]] == ["November 30, 2026"]
    assert tl["clarification_evidence"] == []



