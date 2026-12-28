from fastapi.testclient import TestClient

from ai import extraction
from ai.brief import generate_project_brief
from ai.main import app
from ai.schemas import (
    Evidence,
    ExplicitExclusion,
    MissingInformation,
    ProjectAnalysis,
    ProjectBrief,
    Requirement,
    UnresolvedDetail,
)
from tests.test_extraction import _make_mock_client


def _rich_analysis() -> ProjectAnalysis:
    return ProjectAnalysis(
        project_summary=(
            "Build a modern mobile-friendly e-commerce website using React "
            "with payment integration and no blog section, as soon as possible."
        ),
        requirements=[
            Requirement(
                name="E-commerce website",
                description="Build an online store for selling products.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="e-commerce website")],
                priority="high",
            ),
            Requirement(
                name="React Frontend",
                description="Use React for the frontend interface.",
                category="technology",
                status="confirmed",
                evidence=[Evidence(quote="React")],
                priority="high",
            ),
            Requirement(
                name="Payment integration",
                description="Integrate online payment processing.",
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
                name="Mobile responsiveness",
                description="Ensure the website works well on mobile devices.",
                category="design",
                status="confirmed",
                evidence=[Evidence(quote="mobile-friendly")],
                priority="medium",
            ),
            Requirement(
                name="Modern visual design",
                description="The meaning of 'modern' visual aesthetic is undefined.",
                category="design",
                status="unclear",
                evidence=[Evidence(quote="modern")],
                priority="medium",
                clarification_question="What visual style or design references do you prefer?",
            ),
        ],
        missing_information=[
            MissingInformation(
                name="Target delivery date",
                description="Requested as soon as possible without a concrete date.",
                category="deadline",
                evidence=[Evidence(quote="as soon as possible")],
                priority="high",
                clarification_question="What is the target delivery date?",
            ),
            MissingInformation(
                name="Brand photography guidelines",
                description="Optional visual asset preferences for later.",
                category="content",
                priority="low",
                clarification_question="Do you have existing brand photography guidelines?",
            ),
        ],
        explicit_exclusions=[
            ExplicitExclusion(
                item="Blog section",
                description="Client explicitly excluded a blog section.",
                evidence=[Evidence(quote="no blog section")],
            )
        ],
    )


def test_generate_brief_from_valid_project_analysis():
    brief = generate_project_brief(_rich_analysis())

    assert isinstance(brief, ProjectBrief)
    assert brief.project_overview.title == "E-commerce website"
    assert [t.name for t in brief.project_overview.confirmed_technologies] == [
        "React Frontend"
    ]
    assert [o.objective for o in brief.project_overview.objectives] == [
        "Provide an online store for selling products supporting external service integrations and responsive user experience."
    ]
    assert [e.quote for e in brief.project_overview.objectives[0].evidence] == [
        "e-commerce website",
        "payment integration",
        "mobile-friendly",
    ]
    assert [r.name for r in brief.confirmed_requirements] == [
        "E-commerce website",
        "React Frontend",
        "Payment integration",
        "Mobile responsiveness",
    ]
    assert len(brief.unclear_requirements) == 1
    assert brief.unclear_requirements[0].name == "Modern visual design"
    assert brief.unclear_requirements[0].original_evidence[0].quote == "modern"
    assert brief.unclear_requirements[0].suggested_question == (
        "What visual style or design references do you prefer?"
    )


def test_checklist_uses_confirmed_requirements_only():
    brief = generate_project_brief(_rich_analysis())

    checklist_names = [item.requirement_name for item in brief.deliverables_checklist]
    assert checklist_names == [
        "E-commerce website",
        "React Frontend",
        "Payment integration",
        "Mobile responsiveness",
    ]
    assert "Modern visual design" not in checklist_names
    assert "Target delivery date" not in checklist_names
    assert "Blog section" not in checklist_names
    assert all(item.status == "pending" for item in brief.deliverables_checklist)
    assert all(item.completed is False for item in brief.deliverables_checklist)
    assert all(item.evidence for item in brief.deliverables_checklist)
    assert "Payment provider" not in checklist_names


def test_scope_boundaries_and_no_invented_exclusions():
    # Without explicit exclusions in analysis, explicit_exclusions must remain empty
    analysis = _rich_analysis()
    analysis.explicit_exclusions = []
    brief_without_exclusions = generate_project_brief(analysis)
    assert brief_without_exclusions.scope_boundaries.explicit_exclusions == []

    # With explicit exclusion, it appears only in explicit_exclusions
    brief_with_exclusion = generate_project_brief(_rich_analysis())
    assert [
        e.item for e in brief_with_exclusion.scope_boundaries.explicit_exclusions
    ] == ["Blog section"]
    assert [
        i.name for i in brief_with_exclusion.scope_boundaries.confirmed_inclusions
    ] == [
        "E-commerce website",
        "React Frontend",
        "Payment integration",
        "Mobile responsiveness",
    ]
    pending_names = [
        p.name for p in brief_with_exclusion.scope_boundaries.pending_confirmation
    ]
    assert "Payment provider" in pending_names
    assert "Target delivery date" in pending_names
    assert "Modern visual design" in pending_names


def test_clarification_questions_deduplicated_grouped_and_sorted_by_priority():
    analysis = _rich_analysis()
    # Add a duplicate question (differing only in casing/punctuation) in missing_information
    analysis.missing_information.append(
        MissingInformation(
            name="Duplicate delivery timing",
            description="Duplicate question entry",
            category="deadline",
            priority="high",
            clarification_question="what is the target delivery date",
        )
    )

    brief = generate_project_brief(analysis)

    questions = brief.clarification_questions
    assert [q.priority for q in questions] == ["high", "high", "medium", "low"]
    normalized = [" ".join(q.question.lower().split()).rstrip("?.! ") for q in questions]
    assert len(normalized) == len(set(normalized))
    assert all(q.linked_item_id and q.linked_item_name for q in questions)

    # Grouped by topic, highest-priority topics first
    assert len(brief.clarification_questions_by_topic) >= 3
    assert brief.clarification_questions_by_topic[0].highest_priority == "high"


def test_missing_information_has_no_fabricated_evidence():
    brief = generate_project_brief(_rich_analysis())

    by_name = {m.field_name: m for m in brief.missing_information}
    assert by_name["Payment provider"].evidence == []
    assert by_name["Brand photography guidelines"].evidence == []
    # Verbatim urgency phrase preserved when explicitly present
    assert [e.quote for e in by_name["Target delivery date"].evidence] == [
        "as soon as possible"
    ]


def test_evidence_preserved_across_editable_fields_and_fabricated_items_rejected():
    original_request = (
        "Build a mobile-friendly e-commerce website using React with payment integration."
    )
    analysis = ProjectAnalysis(
        project_summary="React e-commerce website with payment integration.",
        requirements=[
            Requirement(
                name="E-commerce website",
                description="Online store",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="e-commerce website")],
                priority="high",
            ),
            Requirement(
                name="Fabricated AI chatbot",
                description="Invented chatbot not in request",
                category="feature",
                status="confirmed",
                evidence=[Evidence(quote="Include an AI support chatbot")],
                priority="high",
            ),
        ],
        explicit_exclusions=[
            ExplicitExclusion(
                item="Invented exclusion",
                description="Not actually excluded by client",
                evidence=[Evidence(quote="No admin dashboard")],
            )
        ],
    )

    brief = generate_project_brief(analysis, original_request=original_request)

    assert [r.name for r in brief.confirmed_requirements] == ["E-commerce website"]
    assert brief.scope_boundaries.explicit_exclusions == []

    # Simulate frontend editing summary, description, checklist title, and question
    brief.project_overview.summary = "Edited client-approved summary."
    brief.confirmed_requirements[0].description = "Edited storefront description."
    brief.deliverables_checklist[0].title = "Edited checklist deliverable."

    assert brief.confirmed_requirements[0].evidence[0].quote == "e-commerce website"
    assert brief.deliverables_checklist[0].evidence[0].quote == "e-commerce website"


def test_underspecified_request_brief_avoids_fabricated_deliverables():
    request = "Build a website."
    analysis = ProjectAnalysis(
        project_summary="Build a website.",
        requirements=[
            Requirement(
                name="Website",
                description="Build a website.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="Build a website")],
                priority="high",
            )
        ],
        missing_information=[
            MissingInformation(
                name="Pages and core features",
                description="Functional scope and required pages are unspecified.",
                category="scope",
                priority="high",
                clarification_question="What pages and features should the website include?",
            ),
            MissingInformation(
                name="Target delivery date",
                description="No deadline specified.",
                category="deadline",
                priority="high",
                clarification_question="What is the target delivery date?",
            ),
        ],
    )

    brief = generate_project_brief(analysis, original_request=request)

    assert [c.requirement_name for c in brief.deliverables_checklist] == ["Website"]
    assert len(brief.missing_information) == 2
    assert brief.scope_boundaries.explicit_exclusions == []


def test_generate_brief_endpoint_accepts_analysis_and_raw_request(monkeypatch):
    api_client = TestClient(app)

    # 1. Generate brief directly from ProjectAnalysis (no LLM call needed)
    resp_from_analysis = api_client.post(
        "/generate-brief",
        json={"analysis": _rich_analysis().model_dump()},
    )
    assert resp_from_analysis.status_code == 200
    body = resp_from_analysis.json()
    assert body["project_overview"]["title"] == "E-commerce website"
    assert len(body["deliverables_checklist"]) == 4
    assert body["scope_boundaries"]["explicit_exclusions"][0]["item"] == "Blog section"
    assert "project_overview.summary" in body["editable_fields"]

    # 2. Generate brief from raw project_request (mocked Gemini extraction)
    raw_request = (
        "Build a modern mobile-friendly e-commerce website using React "
        "with payment integration and no blog section, as soon as possible."
    )
    monkeypatch.setattr(
        extraction, "client", _make_mock_client(_rich_analysis().model_dump_json())
    )
    resp_from_request = api_client.post(
        "/generate-brief",
        json={"project_request": raw_request},
    )
    assert resp_from_request.status_code == 200
    assert resp_from_request.json()["project_overview"]["title"] == "E-commerce website"

    # 3. Empty/invalid requests return consistent validation errors
    empty_resp = api_client.post("/generate-brief", json={})
    assert empty_resp.status_code == 422

    blank_analysis_resp = api_client.post(
        "/generate-brief",
        json={"analysis": {"project_summary": "   ", "requirements": []}},
    )
    assert blank_analysis_resp.status_code == 400


def test_empty_checklist_when_no_confirmed_requirements_exist():
    analysis = ProjectAnalysis(
        project_summary="Vague platform request with no confirmed deliverables.",
        requirements=[
            Requirement(
                name="Modern platform",
                description="Requested 'modern platform' without defining scope.",
                category="design",
                status="unclear",
                evidence=[Evidence(quote="modern platform")],
                priority="medium",
                clarification_question="What type of platform and core features do you need?",
            )
        ],
        missing_information=[
            MissingInformation(
                name="Target delivery date",
                description="No delivery timeline provided.",
                category="deadline",
                priority="high",
                clarification_question="What is the target delivery date?",
            )
        ],
    )

    brief = generate_project_brief(analysis)

    assert brief.confirmed_requirements == []
    assert brief.deliverables_checklist == []
    assert brief.scope_boundaries.confirmed_inclusions == []
    assert brief.scope_boundaries.explicit_exclusions == []
    assert len(brief.scope_boundaries.pending_confirmation) == 2


def test_independent_priorities_for_requirements_and_unresolved_details():
    analysis = ProjectAnalysis(
        project_summary="E-commerce website with product catalogue and notifications.",
        requirements=[
            Requirement(
                name="E-commerce website",
                description="Build an online storefront.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="e-commerce website")],
                priority="high",
                unresolved_details=[
                    UnresolvedDetail(
                        detail="Footer copyright notice wording",
                        status="missing",
                        priority="low",
                        clarification_question="What wording should appear in the footer copyright notice?",
                    )
                ],
            ),
            Requirement(
                name="Order notifications",
                description="Send notifications when orders are placed.",
                category="feature",
                status="confirmed",
                evidence=[Evidence(quote="order notifications")],
                priority="medium",
                unresolved_details=[
                    UnresolvedDetail(
                        detail="Notification delivery channels (email, SMS, or push)",
                        status="missing",
                        priority="high",
                        clarification_question="Which notification channels are required for order updates?",
                    )
                ],
            ),
        ],
        missing_information=[
            MissingInformation(
                name="Target audience",
                description="Intended shopper demographic shapes storefront UX and messaging.",
                category="audience",
                priority="medium",
                clarification_question="Who is the primary target audience for this store?",
            )
        ],
    )

    brief = generate_project_brief(analysis)

    req_priorities = {r.name: r.priority for r in brief.confirmed_requirements}
    assert req_priorities["E-commerce website"] == "high"
    assert req_priorities["Order notifications"] == "medium"

    missing_priorities = {m.field_name: m.priority for m in brief.missing_information}
    assert missing_priorities["Footer copyright notice wording"] == "low"
    assert (
        missing_priorities["Notification delivery channels (email, SMS, or push)"]
        == "high"
    )
    assert missing_priorities["Target audience"] == "medium"

    # Question priorities reflect individual detail/missing priority, not parent requirement priority
    q_by_target = {
        q.linked_item_name: q.priority for q in brief.clarification_questions
    }
    assert q_by_target["E-commerce website: Footer copyright notice wording"] == "low"
    assert (
        q_by_target[
            "Order notifications: Notification delivery channels (email, SMS, or push)"
        ]
        == "high"
    )


def test_duplicate_checklist_items_are_prevented():
    analysis = ProjectAnalysis(
        project_summary="E-commerce website with duplicate requirement entries.",
        requirements=[
            Requirement(
                name="E-commerce website",
                description="Build an online storefront.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="e-commerce website")],
                priority="high",
            ),
            Requirement(
                name="e-commerce   website",
                description="Duplicate entry for online storefront.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="e-commerce website")],
                priority="high",
            ),
        ],
    )

    brief = generate_project_brief(analysis)

    assert len(brief.confirmed_requirements) == 1
    assert len(brief.deliverables_checklist) == 1
    assert brief.deliverables_checklist[0].requirement_id == brief.confirmed_requirements[0].id


def test_brief_validates_checklist_and_inclusion_requirement_references():
    import pytest
    from pydantic import ValidationError

    from ai.schemas import ChecklistItem, ScopeInclusionItem

    brief = generate_project_brief(_rich_analysis())
    bad_checklist_item = ChecklistItem(
        id="chk-bad",
        title="Unbacked deliverable.",
        requirement_id="req-999",
        requirement_name="Ghost feature",
        category="feature",
        priority="high",
        evidence=[Evidence(quote="e-commerce website")],
    )

    with pytest.raises(ValidationError, match="unknown requirement"):
        ProjectBrief(
            project_overview=brief.project_overview,
            confirmed_requirements=brief.confirmed_requirements,
            deliverables_checklist=[bad_checklist_item],
            scope_boundaries=brief.scope_boundaries,
        )

    bad_inclusion = ScopeInclusionItem(
        id="req-999",
        name="Ghost inclusion",
        description="Not tied to confirmed requirement",
        category="feature",
        evidence=[Evidence(quote="e-commerce website")],
    )
    bad_scope = brief.scope_boundaries.model_copy(
        update={"confirmed_inclusions": [bad_inclusion]}
    )

    with pytest.raises(ValidationError, match="unknown requirement"):
        ProjectBrief(
            project_overview=brief.project_overview,
            confirmed_requirements=brief.confirmed_requirements,
            deliverables_checklist=brief.deliverables_checklist,
            scope_boundaries=bad_scope,
        )


def test_unclear_requirement_identifies_unresolved_aspect_not_restatement():
    analysis = ProjectAnalysis(
        project_summary="Student task management app with reminders.",
        requirements=[
            Requirement(
                name="Task Reminders",
                description="The application should remind students about upcoming deadlines.",
                category="feature",
                status="unclear",
                evidence=[Evidence(quote="remind students about upcoming deadlines")],
                priority="medium",
                clarification_question=(
                    "Which notification delivery channel and notification behavior should be used?"
                ),
            )
        ],
    )

    brief = generate_project_brief(analysis)

    assert len(brief.unclear_requirements) == 1
    unclear = brief.unclear_requirements[0]
    assert unclear.what_remains_unclear != (
        "The application should remind students about upcoming deadlines."
    )
    assert "notification delivery channel and notification behavior" in (
        unclear.what_remains_unclear.lower()
    )
    assert [e.quote for e in unclear.original_evidence] == [
        "remind students about upcoming deadlines"
    ]


def test_pending_confirmation_and_questions_preserve_source_references():
    analysis = ProjectAnalysis(
        project_summary="Student app with task reminders and payment integration.",
        requirements=[
            Requirement(
                name="Payment integration",
                description="Support online payments.",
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
                evidence=[Evidence(quote="remind students about upcoming deadlines")],
                priority="medium",
                clarification_question=(
                    "Which notification delivery channel and timing should be used?"
                ),
            ),
        ],
        missing_information=[
            MissingInformation(
                name="Target delivery date",
                description="No target deadline provided.",
                category="deadline",
                priority="high",
                clarification_question="What is the target delivery date?",
            )
        ],
    )

    brief = generate_project_brief(analysis)

    pending_by_name = {
        p.name: p for p in brief.scope_boundaries.pending_confirmation
    }
    assert pending_by_name["Task Reminders"].source_requirement_id == "unclear-1"
    assert pending_by_name["Task Reminders"].source_requirement == "Task Reminders"
    assert pending_by_name["Payment provider"].source_requirement_id == "req-1"
    assert pending_by_name["Payment provider"].source_requirement == "Payment integration"
    assert pending_by_name["Target delivery date"].source_requirement_id is None
    assert pending_by_name["Target delivery date"].source_requirement is None

    missing_by_name = {m.field_name: m for m in brief.missing_information}
    assert missing_by_name["Target delivery date"].source_requirement_id is None
    assert missing_by_name["Target delivery date"].source_requirement is None
    assert missing_by_name["Payment provider"].source_requirement_id == "req-1"

    q_by_target = {
        q.linked_item_name: q for q in brief.clarification_questions
    }
    assert q_by_target["Task Reminders"].linked_item_type == "unclear_requirement"
    assert q_by_target["Task Reminders"].linked_item_id == "unclear-1"
    assert q_by_target["Task Reminders"].source_requirement_id is None
    assert q_by_target["Payment integration: Payment provider"].linked_item_type == "missing_information"
    assert q_by_target["Payment integration: Payment provider"].linked_item_id == "missing-1"
    assert q_by_target["Payment integration: Payment provider"].source_requirement_id == "req-1"
    assert q_by_target["Target delivery date"].linked_item_type == "missing_information"
    assert q_by_target["Target delivery date"].linked_item_id == "missing-2"
    assert q_by_target["Target delivery date"].source_requirement_id is None


def test_invented_source_requirement_id_rejected_by_brief_schema():
    import pytest
    from pydantic import ValidationError

    from ai.schemas import PendingScopeItem

    brief = generate_project_brief(_rich_analysis())
    bad_pending = PendingScopeItem(
        name="Unlinked pending item",
        status="missing",
        priority="medium",
        description="Points to nonexistent requirement ID",
        source_requirement_id="req-999",
    )
    bad_scope = brief.scope_boundaries.model_copy(
        update={"pending_confirmation": [bad_pending]}
    )

    with pytest.raises(ValidationError, match="unknown requirement"):
        ProjectBrief(
            project_overview=brief.project_overview,
            confirmed_requirements=brief.confirmed_requirements,
            unclear_requirements=brief.unclear_requirements,
            deliverables_checklist=brief.deliverables_checklist,
            scope_boundaries=bad_scope,
        )


def test_objectives_are_not_duplicates_of_individual_features():
    analysis = ProjectAnalysis(
        project_summary="Customer portal with registration, PDF invoices, notifications, and Stripe.",
        requirements=[
            Requirement(
                name="Customer portal",
                description="Web portal for customers.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="customer portal")],
                priority="high",
            ),
            Requirement(
                name="User registration",
                description="Allow users to sign up and manage accounts.",
                category="feature",
                status="confirmed",
                evidence=[Evidence(quote="user registration")],
                priority="high",
            ),
            Requirement(
                name="Invoice PDF downloads",
                description="Allow customers to download invoice PDFs.",
                category="feature",
                status="confirmed",
                evidence=[Evidence(quote="invoice PDF downloads")],
                priority="medium",
            ),
            Requirement(
                name="Stripe payment integration",
                description="Process payments through Stripe.",
                category="integration",
                status="confirmed",
                evidence=[Evidence(quote="Stripe payment integration")],
                priority="high",
            ),
        ],
    )

    brief = generate_project_brief(analysis)

    assert len(brief.confirmed_requirements) == 4
    assert len(brief.project_overview.objectives) == 1
    objective_text = brief.project_overview.objectives[0].objective
    req_descriptions = {r.description for r in brief.confirmed_requirements}
    assert objective_text not in req_descriptions
    assert "web portal for customers" in objective_text.lower()
    assert "User registration" not in objective_text
    assert "Invoice PDF downloads" not in objective_text


def test_technologies_not_inferred_from_summary_text():
    import pytest
    from pydantic import ValidationError

    from ai.schemas import ConfirmedTechnology

    analysis = ProjectAnalysis(
        project_summary="Build a React and PostgreSQL website for a local bakery.",
        requirements=[
            Requirement(
                name="Bakery website",
                description="Website for a local bakery.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="bakery")],
                priority="high",
            )
        ],
    )

    brief = generate_project_brief(analysis)
    assert brief.project_overview.confirmed_technologies == []

    bad_overview = brief.project_overview.model_copy(
        update={
            "confirmed_technologies": [
                ConfirmedTechnology(
                    name="React",
                    description="Inferred from summary only",
                    evidence=[Evidence(quote="React")],
                )
            ]
        }
    )
    with pytest.raises(ValidationError, match="not backed by a confirmed technology"):
        ProjectBrief(
            project_overview=bad_overview,
            confirmed_requirements=brief.confirmed_requirements,
            deliverables_checklist=brief.deliverables_checklist,
            scope_boundaries=brief.scope_boundaries,
        )


def test_unclear_what_remains_unclear_does_not_repeat_should_question():
    question = (
        "Should reminders be sent through email, browser notifications, or both?"
    )
    analysis = ProjectAnalysis(
        project_summary="Student task planner with reminders.",
        requirements=[
            Requirement(
                name="Task Reminders",
                description="The application should remind students about upcoming deadlines.",
                category="feature",
                status="unclear",
                evidence=[Evidence(quote="remind students about upcoming deadlines")],
                priority="medium",
                clarification_question=question,
            )
        ],
    )

    brief = generate_project_brief(analysis)
    unclear = brief.unclear_requirements[0]

    assert unclear.what_remains_unclear != question
    assert not unclear.what_remains_unclear.startswith("Clarification needed:")
    assert "notification delivery channel" in unclear.what_remains_unclear.lower()
    assert unclear.suggested_question == question
    assert unclear.why_clarification_is_needed != unclear.what_remains_unclear


def test_invalid_linked_item_id_for_linked_item_type_rejected():
    import pytest
    from pydantic import ValidationError

    from ai.schemas import ClarificationQuestionItem

    brief = generate_project_brief(_rich_analysis())
    bad_question = ClarificationQuestionItem(
        id="q-bad",
        topic="General",
        question="Which unclear requirement?",
        priority="high",
        linked_item_type="unclear_requirement",
        linked_item_id="missing-1",
        linked_item_name="Mismatched ID",
    )

    with pytest.raises(ValidationError, match="unknown unclear requirement"):
        ProjectBrief(
            project_overview=brief.project_overview,
            confirmed_requirements=brief.confirmed_requirements,
            unclear_requirements=brief.unclear_requirements,
            missing_information=brief.missing_information,
            clarification_questions=[bad_question],
            deliverables_checklist=brief.deliverables_checklist,
            scope_boundaries=brief.scope_boundaries,
        )


def test_objectives_describe_broader_purpose_without_combining_feature_names():
    analysis = ProjectAnalysis(
        project_summary="Centralized application for students to organize and manage academic tasks.",
        requirements=[
            Requirement(
                name="Student Task App",
                description="Provide students with a centralized application to organize and manage their academic tasks.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="centralized application")],
                priority="high",
            ),
            Requirement(
                name="Course Filtering",
                description="Filter assignments by course.",
                category="feature",
                status="confirmed",
                evidence=[Evidence(quote="filter assignments")],
                priority="medium",
            ),
            Requirement(
                name="Calendar Export",
                description="Export tasks to external calendar.",
                category="integration",
                status="confirmed",
                evidence=[Evidence(quote="calendar export")],
                priority="low",
            ),
        ],
    )

    brief = generate_project_brief(analysis)
    objective_text = brief.project_overview.objectives[0].objective
    assert "students with a centralized application to organize and manage their academic tasks" in objective_text.lower()
    assert "Course Filtering" not in objective_text
    assert "Calendar Export" not in objective_text


def test_planning_sections_for_vague_website_mobile_app_and_ecommerce_requests():
    import pytest
    from pydantic import ValidationError
    from ai.schemas import AcceptanceCriterionItem

    # 1. Vague website request: does not invent exclusions, deadlines, or features
    vague_req = "Build a modern website quickly."
    vague_analysis = ProjectAnalysis(
        project_summary="Build a modern website quickly.",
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
                name="Modern visual design",
                description="Subjective visual style.",
                category="design",
                status="unclear",
                evidence=[Evidence(quote="modern")],
                priority="low",
                clarification_question="What visual references define 'modern' for you?",
            ),
        ],
        missing_information=[
            MissingInformation(
                name="Target delivery date",
                description="Requested quickly without a concrete date.",
                category="deadline",
                evidence=[Evidence(quote="quickly")],
                priority="high",
                clarification_question="What is the exact target launch date?",
            ),
            MissingInformation(
                name="Budget",
                description="No budget stated.",
                category="budget",
                priority="high",
                clarification_question="What is your target budget range?",
            ),
        ],
    )
    vague_brief = generate_project_brief(vague_analysis, original_request=vague_req)
    assert vague_brief.scope_boundaries.explicit_exclusions == []
    assert vague_brief.project_timeline.confirmation_source == "unspecified"
    assert [c.checklist_section for c in vague_brief.deliverables_checklist] == ["deliverables"]
    assert all(ac.confirmation_status == "proposed" and not ac.is_confirmed_requirement for ac in vague_brief.proposed_acceptance_criteria)
    assert any(ar.kind == "risk" and "deadline" in ar.supporting_source_or_reason.lower() or "quickly" in ar.supporting_source_or_reason.lower() for ar in vague_brief.assumptions_and_risks)
    p1_q = next(q for q in vague_brief.clarification_questions if q.priority == "high")
    p3_q = next(q for q in vague_brief.clarification_questions if q.priority == "low")
    assert p1_q.priority_label == "P1: Blocks important project decisions or development."
    assert p1_q.priority_reason
    assert p3_q.priority_label == "P3: Optional preferences or lower-impact details."

    # 2. Mobile application request: separates deliverables, functional requirements, constraints & acceptance criteria
    mobile_req = "Build a mobile app for booking appointments with push notifications and offline support."
    mobile_analysis = ProjectAnalysis(
        project_summary=mobile_req,
        requirements=[
            Requirement(
                name="Mobile App",
                description="Cross-platform mobile application.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="mobile app")],
                priority="high",
            ),
            Requirement(
                name="Appointment booking",
                description="Allow users to book appointments.",
                category="feature",
                status="confirmed",
                evidence=[Evidence(quote="booking appointments")],
                priority="high",
            ),
            Requirement(
                name="Push notifications",
                description="Send push notifications for bookings.",
                category="feature",
                status="unclear",
                evidence=[Evidence(quote="push notifications")],
                priority="medium",
                clarification_question="Which appointment events should trigger push notifications?",
            ),
            Requirement(
                name="Offline support",
                description="App must support offline usage.",
                category="constraint",
                status="confirmed",
                evidence=[Evidence(quote="offline support")],
                priority="medium",
            ),
        ],
    )
    mobile_brief = generate_project_brief(mobile_analysis, original_request=mobile_req)
    sections_by_name = {
        c.requirement_name: c.checklist_section for c in mobile_brief.deliverables_checklist
    }
    assert sections_by_name == {
        "Mobile App": "deliverables",
        "Appointment booking": "functional_requirements",
        "Offline support": "technical_constraints",
    }
    # Unclear push notifications must NOT produce confirmed checklist or acceptance criteria
    assert all(ac.requirement_name != "Push notifications" for ac in mobile_brief.proposed_acceptance_criteria)
    assert any("double-booking" in ac.criterion.lower() for ac in mobile_brief.proposed_acceptance_criteria)
    p2_q = mobile_brief.clarification_questions[0]
    assert p2_q.priority_label == "P2: Influences implementation, scope or delivery."

    # 3. E-commerce request with contact form, React, payment integration, and explicit exclusion
    ecom_req = (
        "Build an online store using React with a contact form, payment integration, "
        "and no blog section."
    )
    ecom_analysis = ProjectAnalysis(
        project_summary=ecom_req,
        requirements=[
            Requirement(
                name="Online store",
                description="E-commerce storefront.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="online store")],
                priority="high",
            ),
            Requirement(
                name="React",
                description="Use React for frontend.",
                category="technology",
                status="confirmed",
                evidence=[Evidence(quote="React")],
                priority="high",
            ),
            Requirement(
                name="Contact form",
                description="Provide a customer contact form.",
                category="feature",
                status="confirmed",
                evidence=[Evidence(quote="contact form")],
                priority="medium",
            ),
            Requirement(
                name="Payment integration",
                description="Support online payments.",
                category="integration",
                status="confirmed",
                evidence=[Evidence(quote="payment integration")],
                priority="high",
            ),
        ],
        explicit_exclusions=[
            ExplicitExclusion(
                item="Blog section",
                description="Explicitly excluded by client.",
                evidence=[Evidence(quote="no blog section")],
            )
        ],
    )
    ecom_brief = generate_project_brief(ecom_analysis, original_request=ecom_req)
    ecom_sections = {
        c.requirement_name: c.checklist_section for c in ecom_brief.deliverables_checklist
    }
    assert ecom_sections == {
        "Online store": "deliverables",
        "React": "technical_constraints",
        "Contact form": "functional_requirements",
        "Payment integration": "functional_requirements",
    }
    ac_texts = [ac.criterion.lower() for ac in ecom_brief.proposed_acceptance_criteria]
    assert any("required fields" in t for t in ac_texts)
    assert any("invalid email" in t for t in ac_texts)
    assert any("confirmation message" in t for t in ac_texts)
    assert [ex.item for ex in ecom_brief.scope_boundaries.explicit_exclusions] == ["Blog section"]

    # Proposed acceptance criteria cannot reference unconfirmed requirements or claim to be confirmed
    bad_ac = AcceptanceCriterionItem(
        id="ac-bad",
        criterion="Something untested",
        requirement_id="unclear-999",
        requirement_name="Unknown",
        category="feature",
        evidence=[Evidence(quote="contact form")],
        confirmation_status="proposed",
        is_confirmed_requirement=False,
    )
    with pytest.raises(ValidationError, match="unknown or unconfirmed requirement"):
        ProjectBrief(
            project_overview=ecom_brief.project_overview,
            confirmed_requirements=ecom_brief.confirmed_requirements,
            deliverables_checklist=ecom_brief.deliverables_checklist,
            proposed_acceptance_criteria=[bad_ac],
            scope_boundaries=ecom_brief.scope_boundaries,
        )

    # Design reference like 'stripe.com' must not trigger payment checkout acceptance criteria
    design_ref_analysis = ProjectAnalysis(
        project_summary="Modern website with stripe.com visual inspiration.",
        requirements=[
            Requirement(
                name="Modern visual design",
                description="Use minimalist layout inspired by stripe.com.",
                category="design",
                status="confirmed",
                evidence=[Evidence(quote="stripe.com")],
                priority="medium",
            )
        ],
    )
    design_ref_brief = generate_project_brief(design_ref_analysis)
    assert all(
        "checkout" not in ac.criterion.lower() and "payment" not in ac.criterion.lower()
        for ac in design_ref_brief.proposed_acceptance_criteria
    )
