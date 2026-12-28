from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ai import extraction
from ai.main import app
from ai.prompts import EXTRACTION_PROMPT
from ai.schemas import (
    Evidence,
    MissingInformation,
    ProjectAnalysis,
    Requirement,
    UnresolvedDetail,
)

SAMPLE_REQUEST = (
    "Build a modern e-commerce website with payment integration. "
    "Make it mobile-friendly and deliver it as soon as possible."
)


def _make_mock_client(payload_json: str):
    class MockModels:
        def __init__(self, text: str):
            self._text = text
            self.calls = []

        def generate_content(self, **kwargs):
            self.calls.append(kwargs)
            return SimpleNamespace(text=self._text)

    return SimpleNamespace(models=MockModels(payload_json))


def _sample_llm_analysis() -> ProjectAnalysis:
    return ProjectAnalysis(
        project_summary=(
            "Build a modern, mobile-friendly e-commerce website with payment "
            "integration as soon as possible."
        ),
        requirements=[
            Requirement(
                name="E-commerce website",
                description="Build an online e-commerce storefront.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="e-commerce website")],
                priority="high",
            ),
            Requirement(
                name="Payment integration",
                description="Support online payment processing on the website.",
                category="integration",
                status="confirmed",
                evidence=[Evidence(quote="payment integration")],
                priority="high",
                unresolved_details=[
                    UnresolvedDetail(
                        detail="Payment provider",
                        status="missing",
                        priority="high",
                        clarification_question=(
                            "Which payment provider should be integrated?"
                        ),
                    )
                ],
            ),
            Requirement(
                name="Mobile-friendly design",
                description="Ensure the website works smoothly on mobile devices.",
                category="design",
                status="confirmed",
                evidence=[Evidence(quote="Make it mobile-friendly")],
                priority="medium",
            ),
            Requirement(
                name="Modern design style",
                description="The meaning of 'modern' visual design is not defined.",
                category="design",
                status="unclear",
                evidence=[Evidence(quote="modern")],
                priority="medium",
                clarification_question=(
                    "What specific visual style or design references do you prefer?"
                ),
            ),
        ],
        missing_information=[
            MissingInformation(
                name="Exact delivery date",
                description=(
                    "Requested 'as soon as possible' without a concrete target date."
                ),
                category="deadline",
                status="missing",
                priority="high",
                clarification_question="What is the expected delivery date?",
            ),
            MissingInformation(
                name="Secondary product imagery preferences",
                description="Optional visual asset refinements for later.",
                category="design",
                status="missing",
                priority="low",
                clarification_question=(
                    "Do you have existing brand assets or photography guidelines?"
                ),
            ),
        ],
    )


def test_complete_pipeline_preserves_requirement_intelligence(monkeypatch):
    mock_client = _make_mock_client(_sample_llm_analysis().model_dump_json())
    monkeypatch.setattr(extraction, "client", mock_client)

    result = extraction.extract_requirements(SAMPLE_REQUEST)

    confirmed = {r.name: r for r in result.requirements if r.status == "confirmed"}
    unclear = {r.name: r for r in result.requirements if r.status == "unclear"}

    # 1 & 4: Explicit requirements stay confirmed
    assert "E-commerce website" in confirmed
    assert "Payment integration" in confirmed
    assert "Mobile-friendly design" in confirmed

    # 2: Missing payment provider identified separately
    payment_req = confirmed["Payment integration"]
    assert len(payment_req.unresolved_details) == 1
    assert payment_req.unresolved_details[0].detail == "Payment provider"
    assert payment_req.unresolved_details[0].status == "missing"
    assert payment_req.unresolved_details[0].priority == "high"
    assert (
        payment_req.unresolved_details[0].clarification_question
        == "Which payment provider should be integrated?"
    )

    # 3: "Modern" flagged as unclear
    assert "Modern design style" in unclear
    assert unclear["Modern design style"].evidence[0].quote == "modern"

    # 5: Missing delivery date identified separately
    missing_names = {item.name: item for item in result.missing_information}
    assert "Exact delivery date" in missing_names
    assert missing_names["Exact delivery date"].status == "missing"
    assert missing_names["Exact delivery date"].priority == "high"

    # 6: All evidence quotations match substrings in the original request
    for req in result.requirements:
        assert req.evidence
        for ev in req.evidence:
            assert ev.quote in SAMPLE_REQUEST

    # 9: Confirmed-only requirements have no clarification questions
    assert confirmed["E-commerce website"].clarification_question is None
    assert confirmed["Mobile-friendly design"].clarification_question is None

    # 10: Priority assignments are differentiated (not all high)
    all_priorities = (
        [r.priority for r in result.requirements]
        + [d.priority for r in result.requirements for d in r.unresolved_details]
        + [m.priority for m in result.missing_information]
    )
    assert {"high", "medium", "low"}.issubset(set(all_priorities))


def test_invented_requirements_absent_from_request_are_rejected(monkeypatch):
    fabricated_payload = _sample_llm_analysis()
    fabricated_payload.requirements.append(
        Requirement(
            name="Admin analytics dashboard",
            description="Invented reporting portal not requested by client.",
            category="feature",
            status="confirmed",
            evidence=[Evidence(quote="Include an admin analytics dashboard")],
            priority="high",
        )
    )

    mock_client = _make_mock_client(fabricated_payload.model_dump_json())
    monkeypatch.setattr(extraction, "client", mock_client)

    result = extraction.extract_requirements(SAMPLE_REQUEST)

    names = [r.name for r in result.requirements]
    assert "Admin analytics dashboard" not in names
    assert len(result._rejected_evidence) == 1
    assert result._rejected_evidence[0].requirement_rejected is True


def test_analyze_endpoint_returns_structured_milestone2_json(monkeypatch):
    mock_client = _make_mock_client(_sample_llm_analysis().model_dump_json())
    monkeypatch.setattr(extraction, "client", mock_client)

    api_client = TestClient(app)
    response = api_client.post(
        "/analyze",
        json={"project_request": SAMPLE_REQUEST},
    )

    assert response.status_code == 200
    body = response.json()
    assert "project_summary" in body
    assert len(body["requirements"]) == 4
    assert any(
        m["name"] == "Exact delivery date" and m["status"] == "missing"
        for m in body["missing_information"]
    )


def test_empty_request_raises_value_error():
    with pytest.raises(ValueError, match="cannot be empty"):
        extraction.extract_requirements("   ")


def test_prompt_enforces_milestone2_rules():
    assert "confirmed" in EXTRACTION_PROMPT.lower()
    assert "unclear" in EXTRACTION_PROMPT.lower()
    assert "missing_information" in EXTRACTION_PROMPT
    assert "unresolved_details" in EXTRACTION_PROMPT
    assert "modern" in EXTRACTION_PROMPT.lower()
    assert "verbatim" in EXTRACTION_PROMPT.lower()
    assert "priority" in EXTRACTION_PROMPT.lower()


def test_multiple_independent_requirements_are_decomposed(monkeypatch):
    request = (
        "Build a customer portal with user registration, invoice PDF downloads, "
        "and Stripe payment integration."
    )
    payload = ProjectAnalysis(
        project_summary="Customer portal with registration, invoices, and Stripe payments.",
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
                description="Allow new users to create accounts.",
                category="feature",
                status="confirmed",
                evidence=[Evidence(quote="user registration")],
                priority="high",
            ),
            Requirement(
                name="Invoice PDF downloads",
                description="Allow customers to download invoices as PDFs.",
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
        missing_information=[
            MissingInformation(
                name="Delivery deadline",
                description="No target launch date specified.",
                category="deadline",
                priority="high",
                clarification_question="What is the expected delivery date?",
            )
        ],
    )

    monkeypatch.setattr(
        extraction, "client", _make_mock_client(payload.model_dump_json())
    )
    result = extraction.extract_requirements(request)

    assert len(result.requirements) == 4
    assert {r.name for r in result.requirements} == {
        "Customer portal",
        "User registration",
        "Invoice PDF downloads",
        "Stripe payment integration",
    }
    assert all(r.status == "confirmed" for r in result.requirements)
    assert all(r.evidence[0].quote in request for r in result.requirements)


def test_contradictory_requirements_are_flagged_unclear(monkeypatch):
    request = (
        "Build an offline-only mobile app with real-time cloud synchronization "
        "across all user devices."
    )
    payload = ProjectAnalysis(
        project_summary="Mobile app with conflicting offline and real-time cloud sync needs.",
        requirements=[
            Requirement(
                name="Offline-only operation",
                description="App operates strictly offline without network connectivity.",
                category="constraint",
                status="unclear",
                evidence=[Evidence(quote="offline-only mobile app")],
                priority="high",
                clarification_question=(
                    "Should the app work strictly offline or sync data over the cloud?"
                ),
            ),
            Requirement(
                name="Real-time cloud synchronization",
                description="Synchronizes user data across devices in real time via cloud.",
                category="feature",
                status="unclear",
                evidence=[
                    Evidence(quote="real-time cloud synchronization across all user devices")
                ],
                priority="high",
                clarification_question=(
                    "Do you want offline-first caching with periodic cloud sync instead of offline-only?"
                ),
            ),
        ],
    )

    monkeypatch.setattr(
        extraction, "client", _make_mock_client(payload.model_dump_json())
    )
    result = extraction.extract_requirements(request)

    assert len(result.requirements) == 2
    assert all(r.status == "unclear" for r in result.requirements)
    assert all(r.priority == "high" for r in result.requirements)
    assert all(r.evidence[0].quote in request for r in result.requirements)


def test_detailed_request_with_explicit_constraints_preserves_confirmed_details(
    monkeypatch,
):
    request = (
        "Build a B2B SaaS analytics dashboard for retail managers using React "
        "and PostgreSQL, with Admin and Viewer roles, 99.9% uptime SLA, and "
        "launch by October 15, 2026."
    )
    payload = ProjectAnalysis(
        project_summary="B2B SaaS analytics dashboard for retail managers launching Oct 15, 2026.",
        requirements=[
            Requirement(
                name="B2B SaaS analytics dashboard",
                description="Analytics dashboard targeting retail managers.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="B2B SaaS analytics dashboard for retail managers")],
                priority="high",
            ),
            Requirement(
                name="React and PostgreSQL stack",
                description="Use React frontend and PostgreSQL database.",
                category="constraint",
                status="confirmed",
                evidence=[Evidence(quote="using React and PostgreSQL")],
                priority="high",
            ),
            Requirement(
                name="Role-based access (Admin and Viewer)",
                description="Support Admin and Viewer user roles.",
                category="feature",
                status="confirmed",
                evidence=[Evidence(quote="with Admin and Viewer roles")],
                priority="medium",
            ),
            Requirement(
                name="99.9% uptime SLA",
                description="Meet 99.9% service availability.",
                category="constraint",
                status="confirmed",
                evidence=[Evidence(quote="99.9% uptime SLA")],
                priority="high",
            ),
            Requirement(
                name="October 15, 2026 launch deadline",
                description="Deliver project by October 15, 2026.",
                category="deadline",
                status="confirmed",
                evidence=[Evidence(quote="launch by October 15, 2026")],
                priority="high",
            ),
        ],
        missing_information=[
            MissingInformation(
                name="Dashboard KPI definitions",
                description="Specific metrics and visualizations to display on the dashboard.",
                category="acceptance_criteria",
                priority="medium",
                clarification_question="Which key metrics and charts should the dashboard display?",
            )
        ],
    )

    monkeypatch.setattr(
        extraction, "client", _make_mock_client(payload.model_dump_json())
    )
    result = extraction.extract_requirements(request)

    assert all(r.status == "confirmed" for r in result.requirements)
    assert all(r.clarification_question is None for r in result.requirements)
    missing_categories = {m.category for m in result.missing_information}
    assert "deadline" not in missing_categories
    assert "technology" not in missing_categories
    assert "roles" not in missing_categories
    assert "audience" not in missing_categories


def test_very_short_underspecified_request_identifies_missing_scope(monkeypatch):
    request = "Build a website."
    payload = ProjectAnalysis(
        project_summary="Build a website with unspecified scope and timeline.",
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
                description="No pages, features, or functional scope specified.",
                category="scope",
                priority="high",
                clarification_question="What pages and core features should the website include?",
            ),
            MissingInformation(
                name="Target audience",
                description="Intended users or customers are not specified.",
                category="audience",
                priority="medium",
                clarification_question="Who is the primary target audience for the website?",
            ),
            MissingInformation(
                name="Delivery deadline",
                description="No target completion date provided.",
                category="deadline",
                priority="high",
                clarification_question="What is your target launch or delivery date?",
            ),
        ],
    )

    monkeypatch.setattr(
        extraction, "client", _make_mock_client(payload.model_dump_json())
    )
    result = extraction.extract_requirements(request)

    assert len(result.requirements) == 1
    assert result.requirements[0].name == "Website"
    assert result.requirements[0].status == "confirmed"
    assert [m.priority for m in result.missing_information] == ["high", "high", "medium"]
    assert {m.category for m in result.missing_information} == {
        "scope",
        "deadline",
        "audience",
    }


def test_prompt_covers_milestone3_guidelines():
    prompt_lower = EXTRACTION_PROMPT.lower()
    assert "contradict" in prompt_lower
    assert "context-aware" in prompt_lower
    assert "target audience" in prompt_lower
    assert "user roles" in prompt_lower
    assert "acceptance criteria" in prompt_lower
    assert "maintenance" in prompt_lower


def test_explicit_mobile_friendly_classified_as_confirmed_and_react_as_technology(
    monkeypatch,
):
    request = (
        "Build a mobile-friendly web dashboard using React and PostgreSQL "
        "with Stripe payment integration."
    )
    payload = ProjectAnalysis(
        project_summary="Mobile-friendly React and PostgreSQL dashboard with Stripe payments.",
        requirements=[
            Requirement(
                name="Web Dashboard",
                description="Build a web dashboard application.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="web dashboard")],
                priority="high",
            ),
            Requirement(
                name="Mobile Responsiveness",
                description="Ensure the dashboard is mobile-friendly.",
                category="design",
                status="confirmed",
                evidence=[Evidence(quote="mobile-friendly")],
                priority="medium",
            ),
            Requirement(
                name="React Frontend",
                description="Use React for the frontend UI.",
                category="technology",
                status="confirmed",
                evidence=[Evidence(quote="React")],
                priority="high",
            ),
            Requirement(
                name="PostgreSQL Database",
                description="Use PostgreSQL as the primary database.",
                category="technology",
                status="confirmed",
                evidence=[Evidence(quote="PostgreSQL")],
                priority="high",
            ),
            Requirement(
                name="Stripe Payment Integration",
                description="Integrate Stripe for payments.",
                category="integration",
                status="confirmed",
                evidence=[Evidence(quote="Stripe payment integration")],
                priority="high",
            ),
        ],
        missing_information=[
            MissingInformation(
                name="Delivery deadline",
                description="No target completion date specified.",
                category="deadline",
                priority="high",
                clarification_question="What is the expected delivery date?",
            )
        ],
    )

    monkeypatch.setattr(
        extraction, "client", _make_mock_client(payload.model_dump_json())
    )
    result = extraction.extract_requirements(request)

    by_name = {r.name: r for r in result.requirements}
    assert by_name["Mobile Responsiveness"].status == "confirmed"
    assert by_name["Mobile Responsiveness"].clarification_question is None
    assert by_name["React Frontend"].category == "technology"
    assert by_name["React Frontend"].category != "design"
    assert by_name["PostgreSQL Database"].category == "technology"


def test_unsupported_technology_choices_are_rejected_as_confirmed(monkeypatch):
    request = "Build a web dashboard using React."
    payload = ProjectAnalysis(
        project_summary="React web dashboard.",
        requirements=[
            Requirement(
                name="React Frontend",
                description="Build frontend using React.",
                category="technology",
                status="confirmed",
                evidence=[Evidence(quote="React")],
                priority="high",
            ),
            Requirement(
                name="PostgreSQL Database",
                description="Assumed database technology not stated in request.",
                category="technology",
                status="confirmed",
                evidence=[Evidence(quote="Use PostgreSQL database")],
                priority="high",
            ),
        ],
    )

    monkeypatch.setattr(
        extraction, "client", _make_mock_client(payload.model_dump_json())
    )
    result = extraction.extract_requirements(request)

    assert [r.name for r in result.requirements] == ["React Frontend"]
    assert len(result._rejected_evidence) == 1
    assert result._rejected_evidence[0].requirement_name == "PostgreSQL Database"
    assert result._rejected_evidence[0].requirement_rejected is True


def test_irrelevant_clarification_questions_avoided_in_prompt_and_output(monkeypatch):
    prompt_lower = EXTRACTION_PROMPT.lower()
    assert "never classify technology choices as `design`" in prompt_lower
    assert "breakpoints" in prompt_lower
    assert "minor implementation details" in prompt_lower

    request = "Build a mobile-friendly e-commerce website with React."
    payload = ProjectAnalysis(
        project_summary="Mobile-friendly e-commerce website built with React.",
        requirements=[
            Requirement(
                name="E-commerce website",
                description="Build an online store.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="e-commerce website")],
                priority="high",
                clarification_question="Do you want an e-commerce website?",
            ),
            Requirement(
                name="Mobile Responsiveness",
                description="Ensure the website is mobile-friendly.",
                category="design",
                status="confirmed",
                evidence=[Evidence(quote="mobile-friendly")],
                priority="medium",
                clarification_question="Should it be mobile-friendly?",
            ),
            Requirement(
                name="React Frontend",
                description="Use React for the frontend.",
                category="technology",
                status="confirmed",
                evidence=[Evidence(quote="React")],
                priority="high",
            ),
        ],
        missing_information=[
            MissingInformation(
                name="Delivery deadline",
                description="No timeline or deadline provided.",
                category="deadline",
                priority="high",
                clarification_question="What is the expected delivery date?",
            )
        ],
    )

    monkeypatch.setattr(
        extraction, "client", _make_mock_client(payload.model_dump_json())
    )
    result = extraction.extract_requirements(request)

    assert all(r.clarification_question is None for r in result.requirements)
    questions = result.get_clarification_questions()
    assert len(questions) == 1
    assert questions[0]["question"] == "What is the expected delivery date?"


def test_asap_without_concrete_deadline_classified_as_missing_with_evidence(
    monkeypatch,
):
    request = "Build a booking website and deliver it ASAP."
    payload = ProjectAnalysis(
        project_summary="Build a booking website with urgent delivery requested.",
        requirements=[
            Requirement(
                name="Booking website",
                description="Online booking website deliverable.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="booking website")],
                priority="high",
            )
        ],
        missing_information=[
            MissingInformation(
                name="Target delivery date",
                description="Urgency indicator 'ASAP' provided without a concrete date or timeframe.",
                category="deadline",
                status="missing",
                evidence=[Evidence(quote="ASAP")],
                priority="high",
                clarification_question="What is the target delivery date?",
            )
        ],
    )

    monkeypatch.setattr(
        extraction, "client", _make_mock_client(payload.model_dump_json())
    )
    result = extraction.extract_requirements(request)

    assert len(result.missing_information) == 1
    deadline_gap = result.missing_information[0]
    assert deadline_gap.category == "deadline"
    assert deadline_gap.status == "missing"
    assert deadline_gap.priority == "high"
    assert [e.quote for e in deadline_gap.evidence] == ["ASAP"]
    assert deadline_gap.evidence[0].quote in request
    assert deadline_gap.clarification_question == "What is the target delivery date?"


def test_explicit_delivery_date_confirmed_and_not_flagged_missing(monkeypatch):
    request = "Build a booking website and launch by November 30, 2026."
    payload = ProjectAnalysis(
        project_summary="Build a booking website launching November 30, 2026.",
        requirements=[
            Requirement(
                name="Booking website",
                description="Online booking website.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="booking website")],
                priority="high",
            ),
            Requirement(
                name="Delivery deadline",
                description="Launch by November 30, 2026.",
                category="deadline",
                status="confirmed",
                evidence=[Evidence(quote="November 30, 2026")],
                priority="high",
            ),
        ],
    )

    monkeypatch.setattr(
        extraction, "client", _make_mock_client(payload.model_dump_json())
    )
    result = extraction.extract_requirements(request)

    deadline_reqs = [r for r in result.requirements if r.category == "deadline"]
    assert len(deadline_reqs) == 1
    assert deadline_reqs[0].status == "confirmed"
    assert deadline_reqs[0].clarification_question is None
    assert all(m.category != "deadline" for m in result.missing_information)


def test_confirmed_deliverable_with_unspecified_functionality(monkeypatch):
    request = "Build an e-commerce store with a product catalogue."
    payload = ProjectAnalysis(
        project_summary="E-commerce store with a product catalogue.",
        requirements=[
            Requirement(
                name="E-commerce store",
                description="Online e-commerce store.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="e-commerce store")],
                priority="high",
            ),
            Requirement(
                name="Product catalogue",
                description="Display products in a catalogue.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="product catalogue")],
                priority="medium",
                unresolved_details=[
                    UnresolvedDetail(
                        detail="Catalogue search and filters",
                        status="missing",
                        priority="medium",
                        clarification_question=(
                            "Should the product catalogue include search, filters, or categories?"
                        ),
                    ),
                    UnresolvedDetail(
                        detail="Inventory management",
                        status="missing",
                        priority="medium",
                        clarification_question=(
                            "Does the product catalogue require inventory tracking?"
                        ),
                    ),
                ],
            ),
        ],
    )

    monkeypatch.setattr(
        extraction, "client", _make_mock_client(payload.model_dump_json())
    )
    result = extraction.extract_requirements(request)

    req_names = {r.name for r in result.requirements}
    assert "Product catalogue" in req_names
    assert "Inventory management" not in req_names
    assert "Search" not in req_names
    catalogue = next(r for r in result.requirements if r.name == "Product catalogue")
    assert catalogue.status == "confirmed"
    assert len(catalogue.unresolved_details) == 2


def test_payment_provider_already_specified_not_asked_again(monkeypatch):
    request = "Build an e-commerce website with Stripe payment integration."
    payload = ProjectAnalysis(
        project_summary="E-commerce website with Stripe payment integration.",
        requirements=[
            Requirement(
                name="E-commerce website",
                description="Online storefront.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="e-commerce website")],
                priority="high",
            ),
            Requirement(
                name="Stripe payment integration",
                description="Accept online payments using Stripe.",
                category="integration",
                status="confirmed",
                evidence=[Evidence(quote="Stripe payment integration")],
                priority="high",
            ),
        ],
    )

    monkeypatch.setattr(
        extraction, "client", _make_mock_client(payload.model_dump_json())
    )
    result = extraction.extract_requirements(request)

    stripe_req = next(
        r for r in result.requirements if r.name == "Stripe payment integration"
    )
    assert stripe_req.status == "confirmed"
    assert stripe_req.unresolved_details == []
    assert stripe_req.clarification_question is None
    assert result.get_clarification_questions() == []


def test_appropriate_high_medium_low_priority_distribution(monkeypatch):
    request = (
        "Build a mobile-friendly e-commerce website with a product catalogue "
        "and payment integration. Deliver it urgently."
    )
    payload = ProjectAnalysis(
        project_summary="Urgent mobile-friendly e-commerce site with catalogue and payments.",
        requirements=[
            Requirement(
                name="E-commerce website",
                description="Online storefront.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="e-commerce website")],
                priority="high",
            ),
            Requirement(
                name="Payment integration",
                description="Online payment support.",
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
                name="Product catalogue",
                description="Browse store products.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="product catalogue")],
                priority="medium",
                unresolved_details=[
                    UnresolvedDetail(
                        detail="Search and filter options",
                        status="missing",
                        priority="medium",
                        clarification_question=(
                            "Which search or filtering options should the catalogue support?"
                        ),
                    )
                ],
            ),
            Requirement(
                name="Mobile responsiveness",
                description="Ensure the site is mobile-friendly.",
                category="design",
                status="confirmed",
                evidence=[Evidence(quote="mobile-friendly")],
                priority="medium",
            ),
        ],
        missing_information=[
            MissingInformation(
                name="Target delivery date",
                description="Urgent delivery requested without a concrete date.",
                category="deadline",
                status="missing",
                evidence=[Evidence(quote="urgently")],
                priority="high",
                clarification_question="What is the target delivery date?",
            ),
            MissingInformation(
                name="Optional brand style refinements",
                description="Minor visual preferences can be finalized later.",
                category="design",
                status="missing",
                priority="low",
                clarification_question="Do you have any optional brand styling preferences?",
            ),
        ],
    )

    monkeypatch.setattr(
        extraction, "client", _make_mock_client(payload.model_dump_json())
    )
    result = extraction.extract_requirements(request)

    req_priorities = {r.priority for r in result.requirements}
    assert req_priorities == {"high", "medium"}
    all_priorities = (
        [r.priority for r in result.requirements]
        + [d.priority for r in result.requirements for d in r.unresolved_details]
        + [m.priority for m in result.missing_information]
    )
    assert set(all_priorities) == {"high", "medium", "low"}
    assert [q["priority"] for q in result.get_clarification_questions()] == [
        "high",
        "high",
        "medium",
        "low",
    ]



