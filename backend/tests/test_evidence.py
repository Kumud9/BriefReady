from ai.schemas import ProjectAnalysis, Requirement, Evidence
from ai.extraction import verify_evidence


def test_invalid_evidence_is_removed():

    analysis = ProjectAnalysis(
        project_summary="Build an e-commerce website",
        requirements=[
            Requirement(
                name="Payment integration",
                description="Payment functionality",
                category="integration",
                status="confirmed",
                evidence=[
                    Evidence(quote="Add a payment gateway")
                ]
            )
        ]
    )

    result = verify_evidence(
        "Build an e-commerce website",
        analysis
    )

    assert len(result.requirements) == 0


def test_valid_evidence_is_preserved():

    analysis = ProjectAnalysis(
        project_summary="Build an e-commerce website",
        requirements=[
            Requirement(
                name="E-commerce website",
                description="Create an online store",
                category="deliverable",
                status="confirmed",
                evidence=[
                    Evidence(quote="Build an e-commerce website")
                ]
            )
        ]
    )

    result = verify_evidence(
        "Build an e-commerce website",
        analysis
    )

    assert len(result.requirements) == 1


def test_partial_invalid_evidence_is_filtered_and_reported():
    from ai.evidence import verify_evidence_with_report

    analysis = ProjectAnalysis(
        project_summary="Build an e-commerce website",
        requirements=[
            Requirement(
                name="E-commerce website",
                description="Online store",
                category="deliverable",
                status="confirmed",
                evidence=[
                    Evidence(quote="Build an e-commerce website"),
                    Evidence(quote="Include a blog section"),
                ],
            )
        ],
    )

    report = verify_evidence_with_report(
        "Build an e-commerce website",
        analysis,
    )

    assert len(report.analysis.requirements) == 1
    assert [e.quote for e in report.analysis.requirements[0].evidence] == [
        "Build an e-commerce website"
    ]
    assert not report.is_valid
    assert len(report.rejected_evidence) == 1
    assert report.rejected_evidence[0].quote == "Include a blog section"
    assert report.rejected_evidence[0].requirement_rejected is False
    assert "Include a blog section" in report.summary()


def test_unsupported_requirement_is_never_kept_as_confirmed():
    from ai.evidence import verify_evidence_with_report

    analysis = ProjectAnalysis(
        project_summary="Build a portfolio site",
        requirements=[
            Requirement(
                name="CRM integration",
                description="Invented CRM integration",
                category="integration",
                status="confirmed",
                evidence=[Evidence(quote="Integrate Salesforce CRM")],
            )
        ],
    )

    report = verify_evidence_with_report(
        "Build a portfolio site",
        analysis,
    )

    assert len(report.analysis.requirements) == 0
    assert len(report.rejected_evidence) == 1
    assert report.rejected_evidence[0].requirement_rejected is True
    assert report.analysis._rejected_evidence == report.rejected_evidence


def test_whitespace_only_evidence_is_rejected():
    from ai.evidence import verify_evidence_with_report

    analysis = ProjectAnalysis(
        project_summary="Build a portfolio site",
        requirements=[
            Requirement(
                name="Portfolio site",
                description="Create portfolio",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="   ")],
            )
        ],
    )

    report = verify_evidence_with_report("Build a portfolio site", analysis)

    assert len(report.analysis.requirements) == 0
    assert len(report.rejected_evidence) == 1
    assert report.rejected_evidence[0].requirement_rejected is True
