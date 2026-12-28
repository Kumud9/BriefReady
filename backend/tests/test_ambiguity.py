import pytest
from pydantic import ValidationError

from ai.schemas import (
    Evidence,
    MissingInformation,
    ProjectAnalysis,
    Requirement,
    UnresolvedDetail,
)


def test_confirmed_requirement_allows_missing_implementation_detail():
    req = Requirement(
        name="Payment integration",
        description="Support online payments",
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
    )

    assert req.status == "confirmed"
    assert len(req.unresolved_details) == 1
    assert req.unresolved_details[0].detail == "Payment provider"
    assert req.unresolved_details[0].status == "missing"
    assert req.unresolved_details[0].priority == "high"


def test_modern_design_represented_as_unclear_with_evidence():
    req = Requirement(
        name="Modern visual design",
        description="The requested visual style 'modern' is subjective and undefined",
        category="design",
        status="unclear",
        evidence=[Evidence(quote="modern")],
        priority="medium",
        clarification_question=(
            "What specific visual style or design references do you prefer?"
        ),
    )

    assert req.status == "unclear"
    assert req.category == "design"
    assert req.evidence[0].quote == "modern"
    assert req.priority == "medium"


def test_clarification_question_not_retained_for_confirmed_only_requirement():
    req = Requirement(
        name="Mobile-friendly design",
        description="Responsive layout for mobile devices",
        category="design",
        status="confirmed",
        evidence=[Evidence(quote="Make it mobile-friendly")],
        priority="medium",
        clarification_question="Should the site work on mobile devices?",
    )

    assert req.status == "confirmed"
    assert req.clarification_question is None


def test_priority_values_are_validated():
    for valid_priority in ("high", "medium", "low"):
        detail = UnresolvedDetail(
            detail="Hosting preference",
            status="missing",
            priority=valid_priority,
            clarification_question="Where should the application be hosted?",
        )
        assert detail.priority == valid_priority

    with pytest.raises(ValidationError):
        UnresolvedDetail(
            detail="Hosting preference",
            status="missing",
            priority="critical",
        )

    with pytest.raises(ValidationError):
        MissingInformation(
            name="Budget",
            description="Project budget not provided",
            category="budget",
            priority="urgent",
        )


def test_requirement_requires_evidence():
    with pytest.raises(ValidationError):
        Requirement(
            name="E-commerce website",
            description="Online store",
            category="deliverable",
            status="confirmed",
            evidence=[],
        )


def test_unresolved_details_not_duplicated_across_requirement_and_missing_info():
    analysis = ProjectAnalysis(
        project_summary="E-commerce store with payment integration",
        requirements=[
            Requirement(
                name="Payment integration",
                description="Integrate online payment processing",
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
                    ),
                    UnresolvedDetail(
                        detail="payment   provider",
                        status="missing",
                        priority="high",
                        clarification_question="Which payment provider should be integrated?",
                    ),
                ],
            )
        ],
        missing_information=[
            MissingInformation(
                name="Payment provider",
                description="Duplicate entry at project level",
                category="integration",
                priority="high",
                clarification_question="Which payment provider should be integrated?",
            ),
            MissingInformation(
                name="Exact delivery date",
                description="Client only said as soon as possible",
                category="deadline",
                priority="high",
                clarification_question="What is the expected delivery date?",
            ),
        ],
    )

    assert len(analysis.requirements[0].unresolved_details) == 1
    assert [item.name for item in analysis.missing_information] == [
        "Exact delivery date"
    ]


def test_duplicate_clarification_questions_deduplicated_across_punctuation_and_case():
    analysis = ProjectAnalysis(
        project_summary="Website project",
        requirements=[
            Requirement(
                name="Visual design",
                description="Vague visual design request",
                category="design",
                status="unclear",
                evidence=[Evidence(quote="modern")],
                priority="medium",
                clarification_question="What is the expected delivery date?",
            ),
            Requirement(
                name="Payment integration",
                description="Payment support",
                category="integration",
                status="confirmed",
                evidence=[Evidence(quote="payment integration")],
                priority="high",
                unresolved_details=[
                    UnresolvedDetail(
                        detail="Target launch date",
                        status="missing",
                        priority="high",
                        clarification_question="  what is the expected delivery date  ",
                    ),
                    UnresolvedDetail(
                        detail="Payment provider",
                        status="missing",
                        priority="high",
                        clarification_question="Which payment provider should be integrated?",
                    ),
                ],
            ),
        ],
        missing_information=[
            MissingInformation(
                name="Delivery deadline",
                description="No fixed deadline provided",
                category="deadline",
                priority="high",
                clarification_question="What is the expected delivery date?",
            ),
            MissingInformation(
                name="Brand colors",
                description="Optional visual preference",
                category="design",
                priority="low",
                clarification_question="Do you have preferred brand colors?",
            ),
        ],
    )

    questions = [q["question"] for q in analysis.get_clarification_questions()]
    normalized = [" ".join(q.lower().split()).rstrip("?.! ") for q in questions]
    assert len(normalized) == len(set(normalized))
    assert "what is the expected delivery date" in normalized
    assert "which payment provider should be integrated" in normalized
    assert "do you have preferred brand colors" in normalized


def test_prioritized_sorting_of_missing_info_and_questions():
    analysis = ProjectAnalysis(
        project_summary="Web app",
        requirements=[
            Requirement(
                name="User dashboard",
                description="Core user dashboard",
                category="feature",
                status="confirmed",
                evidence=[Evidence(quote="dashboard")],
                priority="high",
                unresolved_details=[
                    UnresolvedDetail(
                        detail="Chart color palette",
                        status="missing",
                        priority="low",
                        clarification_question="Which chart colors do you prefer?",
                    ),
                    UnresolvedDetail(
                        detail="Key dashboard metrics",
                        status="missing",
                        priority="high",
                        clarification_question="Which metrics must appear on the dashboard?",
                    ),
                ],
            )
        ],
        missing_information=[
            MissingInformation(
                name="Maintenance expectations",
                description="Ongoing post-launch support",
                category="maintenance",
                priority="low",
                clarification_question="Do you require ongoing post-launch maintenance?",
            ),
            MissingInformation(
                name="Target audience",
                description="Primary user segment",
                category="audience",
                priority="medium",
                clarification_question="Who are the primary users of this dashboard?",
            ),
            MissingInformation(
                name="Delivery deadline",
                description="Launch timeline",
                category="deadline",
                priority="high",
                clarification_question="What is your target launch date?",
            ),
        ],
    )

    assert [d.priority for d in analysis.requirements[0].unresolved_details] == [
        "high",
        "low",
    ]
    assert [m.priority for m in analysis.missing_information] == [
        "high",
        "medium",
        "low",
    ]
    assert [q["priority"] for q in analysis.get_clarification_questions()] == [
        "high",
        "high",
        "medium",
        "low",
        "low",
    ]


def test_mobile_friendly_remains_confirmed_with_separate_device_details():
    req = Requirement(
        name="Mobile Responsiveness",
        description="Make the website mobile-friendly.",
        category="design",
        status="confirmed",
        evidence=[Evidence(quote="mobile-friendly")],
        priority="medium",
        unresolved_details=[
            UnresolvedDetail(
                detail="Supported target mobile devices and browsers",
                status="missing",
                priority="low",
                clarification_question=None,
            )
        ],
    )

    assert req.status == "confirmed"
    assert req.clarification_question is None
    assert len(req.unresolved_details) == 1
    assert req.unresolved_details[0].status == "missing"


def test_technology_category_accepted_for_tech_requirements():
    react_req = Requirement(
        name="React Frontend",
        description="Use React for the frontend application.",
        category="technology",
        status="confirmed",
        evidence=[Evidence(quote="React")],
        priority="high",
    )

    assert react_req.category == "technology"
    assert react_req.status == "confirmed"
    assert react_req.clarification_question is None


def test_duplicate_questions_across_all_schema_sections_and_confirmed_name_dedup():
    analysis = ProjectAnalysis(
        project_summary="E-commerce store with confirmed deadline and duplicate questions.",
        requirements=[
            Requirement(
                name="Delivery deadline",
                description="Deliver by November 30, 2026.",
                category="deadline",
                status="confirmed",
                evidence=[Evidence(quote="November 30, 2026")],
                priority="high",
            ),
            Requirement(
                name="Product catalogue",
                description="Display store products.",
                category="deliverable",
                status="unclear",
                evidence=[Evidence(quote="product catalogue")],
                priority="medium",
                clarification_question="Which search and filtering features are needed?",
                unresolved_details=[
                    UnresolvedDetail(
                        detail="Catalogue search and filters",
                        status="missing",
                        priority="medium",
                        clarification_question="Which search and filtering features are needed?",
                    ),
                    UnresolvedDetail(
                        detail="Inventory tracking",
                        status="missing",
                        priority="medium",
                        clarification_question="Do you need inventory management in the catalogue?",
                    ),
                ],
            ),
        ],
        missing_information=[
            MissingInformation(
                name="Delivery deadline",
                description="Duplicate missing entry for already-confirmed deadline",
                category="deadline",
                priority="high",
                clarification_question="What is the target delivery date?",
            ),
            MissingInformation(
                name="Catalogue inventory management",
                description="Duplicate question already on unresolved detail",
                category="scope",
                priority="medium",
                clarification_question="Do you need inventory management in the catalogue?",
            ),
            MissingInformation(
                name="Target audience",
                description="Intended customer segment",
                category="audience",
                priority="low",
                clarification_question="Who is the primary target audience?",
            ),
        ],
    )

    # Duplicate question between Requirement and its UnresolvedDetail clears Requirement's copy
    catalogue_req = analysis.requirements[1]
    assert catalogue_req.clarification_question is None
    assert (
        catalogue_req.unresolved_details[0].clarification_question
        == "Which search and filtering features are needed?"
    )

    # Confirmed requirement name suppresses duplicate MissingInformation entry;
    # duplicate question across sections is also removed.
    assert [m.name for m in analysis.missing_information] == ["Target audience"]
    questions = [q["question"] for q in analysis.get_clarification_questions()]
    assert questions == [
        "Which search and filtering features are needed?",
        "Do you need inventory management in the catalogue?",
        "Who is the primary target audience?",
    ]



