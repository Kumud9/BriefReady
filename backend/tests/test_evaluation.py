import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from ai.config import settings
from ai.schemas import (
    Evidence,
    MissingInformation,
    ProjectAnalysis,
    Requirement,
)
from evaluation.evaluator import evaluate_dataset, render_markdown_report, save_reports
from evaluation.metrics import (
    compute_prf1,
    evaluate_case,
    evaluate_contradiction_metrics,
    evaluate_evidence_metrics,
    match_requirements,
)
from evaluation.run_evaluation import main as run_eval_cli
from evaluation.schemas.benchmark_schema import (
    BenchmarkCase,
    BenchmarkDataset,
    ClarificationCriteria,
    ContradictionExpectation,
    ExpectedMissingInfo,
    ExpectedRequirement,
)


def _sample_case() -> BenchmarkCase:
    return BenchmarkCase(
        test_id="TEST-01",
        category="missing_constraints",
        original_request=(
            "Build a mobile-friendly e-commerce website with payment integration "
            "and deliver it as soon as possible."
        ),
        expected_requirements=[
            ExpectedRequirement(
                name="E-commerce website",
                aliases=["online store"],
                status="confirmed",
                category="deliverable",
                expected_evidence_quotes=["e-commerce website"],
            ),
            ExpectedRequirement(
                name="Payment integration",
                status="confirmed",
                category="integration",
                expected_evidence_quotes=["payment integration"],
            ),
            ExpectedRequirement(
                name="Mobile-friendly design",
                aliases=["mobile responsiveness"],
                status="confirmed",
                category="design",
                expected_evidence_quotes=["mobile-friendly"],
            ),
        ],
        expected_missing_information=[
            ExpectedMissingInfo(
                name="Payment provider",
                category="integration",
                priority="high",
            ),
            ExpectedMissingInfo(
                name="Target delivery date",
                aliases=["delivery deadline"],
                category="deadline",
                priority="high",
            ),
        ],
        clarification_criteria=ClarificationCriteria(
            expected_topics=["payment provider", "delivery date"],
            forbidden_topics=["mobile breakpoints"],
            requires_manual_review=True,
            criteria_notes="Verify missing provider and deadline.",
        ),
    )


def test_precision_recall_f1_calculations_including_empty_cases():
    assert compute_prf1(3, 3, 3) == (1.0, 1.0, 1.0)
    assert compute_prf1(2, 4, 2) == (0.5, 1.0, 0.6667)
    assert compute_prf1(0, 0, 0) == (1.0, 1.0, 1.0)
    assert compute_prf1(0, 0, 3) == (0.0, 0.0, 0.0)
    assert compute_prf1(0, 2, 0) == (0.0, 1.0, 0.0)


def test_classification_and_missing_info_and_duplicate_requirement_handling():
    case = _sample_case()
    # Includes 1 duplicate prediction ("E-commerce website" twice) and 1 status mismatch
    analysis = ProjectAnalysis(
        project_summary="E-commerce website with payment integration.",
        requirements=[
            Requirement(
                name="E-commerce website",
                description="Online store.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="e-commerce website")],
            ),
            Requirement(
                name="E-commerce website",
                description="Duplicate online store entry.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="e-commerce website")],
            ),
            Requirement(
                name="Payment integration",
                description="Online payments.",
                category="integration",
                status="confirmed",
                evidence=[Evidence(quote="payment integration")],
            ),
            Requirement(
                name="Mobile-friendly design",
                description="Responsive layout.",
                category="design",
                status="unclear",  # Deliberate status error vs expected "confirmed"
                evidence=[Evidence(quote="mobile-friendly")],
                clarification_question="Which mobile devices?",
            ),
        ],
        missing_information=[
            MissingInformation(
                name="Payment provider",
                description="Provider not named.",
                category="integration",
                priority="high",
                clarification_question="Which payment provider should be integrated?",
            ),
            MissingInformation(
                name="Target delivery date",
                description="No fixed date.",
                category="deadline",
                priority="high",
                clarification_question="What is the expected delivery date?",
            ),
        ],
    )

    metrics = evaluate_case(case, analysis)

    # 3 expected, 4 predicted (1 duplicate) -> TP=3, FP=1, FN=0
    assert metrics.extraction.true_positives == 3
    assert metrics.extraction.false_positives == 1
    assert metrics.extraction.false_negatives == 0
    assert metrics.extraction.precision == 0.75
    assert metrics.extraction.recall == 1.0
    assert metrics.extraction.duplicate_requirement_count == 1

    # 2 of 3 matched statuses right, 3 of 3 categories right
    assert metrics.classification.status_correct == 2
    assert metrics.classification.status_accuracy == pytest.approx(0.6667, abs=1e-4)
    assert metrics.classification.category_accuracy == 1.0

    # Missing info matched 2/2
    assert metrics.missing_information.precision == 1.0
    assert metrics.missing_information.recall == 1.0
    assert metrics.missing_information.f1 == 1.0

    # Manual review flag separated from deterministic metrics
    assert metrics.clarification_questions.manual_review_status == "manual_review_required"


def test_evidence_quote_verification_metrics():
    case = _sample_case()
    analysis = ProjectAnalysis(
        project_summary="Store.",
        requirements=[
            Requirement(
                name="E-commerce website",
                description="Store",
                category="deliverable",
                status="confirmed",
                evidence=[
                    Evidence(quote="e-commerce website"),
                    Evidence(quote="fabricated non-existent quote"),
                ],
            )
        ],
    )

    ev_scores = evaluate_evidence_metrics(case, analysis)
    assert ev_scores.total_quotes == 2
    assert ev_scores.valid_quotes == 1
    assert ev_scores.quote_validity_rate == 0.5
    assert ev_scores.grounding_accuracy == 0.0
    assert ev_scores.expected_quotes_total == 3
    assert ev_scores.expected_quotes_covered == 1


def test_contradiction_scoring():
    case = BenchmarkCase(
        test_id="CON-01",
        category="contradictory_requirements",
        original_request=(
            "Build an offline-only mobile app with real-time cloud synchronization."
        ),
        expected_requirements=[
            ExpectedRequirement(
                name="Offline-only mobile app",
                status="unclear",
                category="constraint",
                expected_evidence_quotes=["offline-only mobile app"],
                is_contradictory=True,
            ),
            ExpectedRequirement(
                name="Real-time cloud synchronization",
                status="unclear",
                category="feature",
                expected_evidence_quotes=["real-time cloud synchronization"],
                is_contradictory=True,
            ),
        ],
        expected_contradictions=[
            ContradictionExpectation(
                conflicting_items=["offline-only", "real-time cloud synchronization"],
                description="Offline-only conflicts with real-time cloud sync.",
            )
        ],
    )

    # Case 1: Properly flagged unclear with conflict question -> detected=True
    good_analysis = ProjectAnalysis(
        project_summary="Conflicting offline and cloud sync app.",
        requirements=[
            Requirement(
                name="Offline-only mobile app",
                description="Offline mode.",
                category="constraint",
                status="unclear",
                evidence=[Evidence(quote="offline-only mobile app")],
                clarification_question=(
                    "Should the app be strictly offline-only or support cloud synchronization?"
                ),
            ),
            Requirement(
                name="Real-time cloud synchronization",
                description="Cloud sync.",
                category="feature",
                status="unclear",
                evidence=[Evidence(quote="real-time cloud synchronization")],
            ),
        ],
    )
    assert evaluate_contradiction_metrics(case, good_analysis).detected is True

    # Case 2: Blindly marked confirmed without question -> detected=False
    bad_analysis = ProjectAnalysis(
        project_summary="App.",
        requirements=[
            Requirement(
                name="Offline-only mobile app",
                description="Offline mode.",
                category="constraint",
                status="confirmed",
                evidence=[Evidence(quote="offline-only mobile app")],
            ),
            Requirement(
                name="Real-time cloud synchronization",
                description="Cloud sync.",
                category="feature",
                status="confirmed",
                evidence=[Evidence(quote="real-time cloud synchronization")],
            ),
        ],
    )
    assert evaluate_contradiction_metrics(case, bad_analysis).detected is False


def test_empty_predictions_and_empty_ground_truth():
    empty_case = BenchmarkCase(
        test_id="EMPTY-01",
        category="adversarial_malformed",
        original_request="Hello there!",
        expected_requirements=[],
        expected_missing_information=[],
    )
    empty_pred = ProjectAnalysis(
        project_summary="Conversational greeting with no software requirements.",
        requirements=[],
        missing_information=[],
    )

    metrics = evaluate_case(empty_case, empty_pred)
    assert metrics.extraction.precision == 1.0
    assert metrics.extraction.recall == 1.0
    assert metrics.extraction.f1 == 1.0
    assert metrics.classification.status_accuracy is None
    assert metrics.hallucination.hallucination_rate == 0.0

    # Empty prediction when requirements WERE expected -> 0 scores
    non_empty_case = _sample_case()
    missed_metrics = evaluate_case(non_empty_case, empty_pred)
    assert missed_metrics.extraction.precision == 0.0
    assert missed_metrics.extraction.recall == 0.0
    assert missed_metrics.extraction.f1 == 0.0


def test_malformed_gemini_response_and_api_timeout_recorded_cleanly(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-api-key-value")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-test-model")

    case_ok = BenchmarkCase(
        test_id="TEST-01",
        category="short_vague",
        original_request="Build an e-commerce website.",
        expected_requirements=[
            ExpectedRequirement(
                name="E-commerce website",
                status="confirmed",
                category="deliverable",
                expected_evidence_quotes=["e-commerce website"],
            )
        ],
    )
    case_bad_json = BenchmarkCase(
        test_id="BAD-JSON",
        category="short_vague",
        original_request="Build a website.",
        expected_requirements=[
            ExpectedRequirement(
                name="Website",
                status="confirmed",
                category="deliverable",
                expected_evidence_quotes=["Build a website"],
            )
        ],
    )
    case_timeout = BenchmarkCase(
        test_id="TIMEOUT-01",
        category="short_vague",
        original_request="Build a mobile app.",
    )
    dataset = BenchmarkDataset(cases=[case_ok, case_bad_json, case_timeout])

    call_index = {"i": 0}
    valid_payload = ProjectAnalysis(
        project_summary="E-commerce site.",
        requirements=[
            Requirement(
                name="E-commerce website",
                description="Store.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="e-commerce website")],
            )
        ],
    ).model_dump_json()

    class MockModels:
        def generate_content(self, **kwargs):
            idx = call_index["i"]
            call_index["i"] += 1
            if idx == 0:
                return SimpleNamespace(
                    text=valid_payload,
                    usage_metadata=SimpleNamespace(
                        prompt_token_count=120,
                        candidates_token_count=60,
                        total_token_count=180,
                    ),
                )
            if idx == 1:
                return SimpleNamespace(text="{malformed json", usage_metadata=None)
            raise TimeoutError("Gemini API request timed out")

    mock_client = SimpleNamespace(models=MockModels())
    report = evaluate_dataset(dataset, mock=False, gemini_client=mock_client)

    assert report.evaluation_mode == "live"
    assert report.model_name == "gemini-test-model"
    assert report.total_test_cases == 3
    assert report.successful_evaluations == 1
    assert report.failed_evaluations == 2
    assert report.token_usage.cases_with_usage == 1
    assert report.token_usage.total_tokens == 180
    assert {f.test_id for f in report.failure_examples} == {
        "BAD-JSON",
        "TIMEOUT-01",
    }

    # Ensure API key never appears in serialized reports
    md = render_markdown_report(report)
    json_str = report.model_dump_json()
    assert "test-secret-api-key-value" not in md
    assert "test-secret-api-key-value" not in json_str


def test_benchmark_schema_validation_and_dataset_integrity():
    # Reject fabricated evidence quote absent from original_request
    with pytest.raises(ValidationError, match="does not exist in original_request"):
        BenchmarkCase(
            test_id="BAD-QUOTE",
            category="short_vague",
            original_request="Build a website.",
            expected_requirements=[
                ExpectedRequirement(
                    name="Payment integration",
                    status="confirmed",
                    category="integration",
                    expected_evidence_quotes=["Stripe payment gateway"],
                )
            ],
        )

    # Reject duplicate test IDs
    c1 = _sample_case()
    with pytest.raises(ValidationError, match="Duplicate benchmark test_id"):
        BenchmarkDataset(cases=[c1, c1])

    # Validate the actual 40-case benchmark_requests.json file
    dataset_path = (
        Path(__file__).resolve().parent.parent
        / "evaluation"
        / "datasets"
        / "benchmark_requests.json"
    )
    dataset = BenchmarkDataset.model_validate_json(
        dataset_path.read_text(encoding="utf-8")
    )
    counts = dataset.validate_category_distribution()
    assert len(dataset.cases) == 40
    assert counts["short_vague"] == 6
    assert counts["detailed_project"] == 6
    assert counts["contradictory_requirements"] == 5
    assert counts["missing_constraints"] == 6
    assert counts["technology_integration"] == 5
    assert counts["exclusions_constraints"] == 4
    assert counts["complex_multi_feature"] == 4
    assert counts["adversarial_malformed"] == 4


def test_report_generation_and_mock_cli_runner(tmp_path):
    dataset_path = (
        Path(__file__).resolve().parent.parent
        / "evaluation"
        / "datasets"
        / "benchmark_requests.json"
    )
    exit_code = run_eval_cli(
        [
            "--dataset",
            str(dataset_path),
            "--mock",
            "--output-dir",
            str(tmp_path),
        ]
    )
    assert exit_code == 0

    latest_json = tmp_path / "latest_mock_report.json"
    latest_md = tmp_path / "latest_mock_report.md"
    assert latest_json.exists()
    assert latest_md.exists()

    parsed = json.loads(latest_json.read_text(encoding="utf-8"))
    assert parsed["evaluation_mode"] == "mock_dry_run"
    assert parsed["total_test_cases"] == 40
    assert parsed["successful_evaluations"] == 40
    assert parsed["failed_evaluations"] == 0
    assert "Manual" in latest_md.read_text(encoding="utf-8")
    assert "mock_dry_run" in latest_md.read_text(encoding="utf-8")

    # Test category filter
    cat_dir = tmp_path / "filtered"
    exit_code_cat = run_eval_cli(
        [
            "--dataset",
            str(dataset_path),
            "--category",
            "contradictory_requirements",
            "--mock",
            "--output-dir",
            str(cat_dir),
        ]
    )
    assert exit_code_cat == 0
    cat_parsed = json.loads(
        (cat_dir / "latest_mock_report.json").read_text(encoding="utf-8")
    )
    assert cat_parsed["total_test_cases"] == 5
    assert cat_parsed["deterministic_metrics"]["contradiction_cases_total"] == 5


def test_default_mode_is_live_and_conflicting_flags_rejected():
    from evaluation.run_evaluation import parse_args

    default_args = parse_args([])
    assert default_args.mode == "live"

    mock_args = parse_args(["--mode", "mock"])
    assert mock_args.mode == "mock"

    legacy_mock = parse_args(["--mock"])
    assert legacy_mock.mode == "mock"

    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--mode", "live", "--mock"])
    assert exc_info.value.code == 2

    # main() catches SystemExit and returns code 2
    assert run_eval_cli(["--mode", "live", "--mock"]) == 2


def test_missing_api_key_and_missing_model_reported_cleanly(monkeypatch, capsys, tmp_path):
    dataset_path = (
        Path(__file__).resolve().parent.parent
        / "evaluation"
        / "datasets"
        / "benchmark_requests.json"
    )

    # Missing GEMINI_API_KEY
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-test-model")
    code = run_eval_cli(
        ["--mode", "live", "--dataset", str(dataset_path), "--output-dir", str(tmp_path)]
    )
    assert code == 1
    err = capsys.readouterr().err
    assert "GEMINI_API_KEY" in err

    # Missing GEMINI_MODEL
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "secret-should-not-leak")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setattr(settings, "GEMINI_MODEL", None)
    code2 = run_eval_cli(
        ["--mode", "live", "--dataset", str(dataset_path), "--output-dir", str(tmp_path)]
    )
    assert code2 == 1
    err2 = capsys.readouterr().err
    assert "GEMINI_MODEL" in err2
    assert "secret-should-not-leak" not in err2


def test_dataset_loading_errors_and_empty_filter_return_nonzero(capsys, tmp_path):
    missing_file = tmp_path / "does_not_exist.json"
    assert run_eval_cli(["--mode", "mock", "--dataset", str(missing_file)]) == 1
    assert "not found" in capsys.readouterr().err.lower()

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    assert run_eval_cli(["--mode", "mock", "--dataset", str(bad_json)]) == 1
    assert "failed to load" in capsys.readouterr().err.lower()

    dataset_path = (
        Path(__file__).resolve().parent.parent
        / "evaluation"
        / "datasets"
        / "benchmark_requests.json"
    )
    assert (
        run_eval_cli(
            [
                "--mode",
                "mock",
                "--dataset",
                str(dataset_path),
                "--test-id",
                "NON-EXISTENT-ID",
            ]
        )
        == 1
    )
    assert "no benchmark cases matched" in capsys.readouterr().err.lower()


def test_live_and_mock_reports_stay_separate_and_api_failures_recorded(
    monkeypatch, capsys, tmp_path
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-key")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-test-model")

    ds = BenchmarkDataset(
        cases=[
            BenchmarkCase(
                test_id="LIVE-01",
                category="short_vague",
                original_request="Build a website.",
                expected_requirements=[
                    ExpectedRequirement(
                        name="Website",
                        status="confirmed",
                        category="deliverable",
                        expected_evidence_quotes=["Build a website"],
                    )
                ],
            ),
            BenchmarkCase(
                test_id="LIVE-02",
                category="short_vague",
                original_request="Build a portal.",
                expected_requirements=[
                    ExpectedRequirement(
                        name="Portal",
                        status="confirmed",
                        category="deliverable",
                        expected_evidence_quotes=["Build a portal"],
                    )
                ],
            ),
        ]
    )
    ds_file = tmp_path / "mini_ds.json"
    ds_file.write_text(ds.model_dump_json(), encoding="utf-8")
    reports_dir = tmp_path / "reports"

    # 1. Mock run creates mock_report_* and latest_mock_report.*
    assert (
        run_eval_cli(
            [
                "--mode",
                "mock",
                "--dataset",
                str(ds_file),
                "--output-dir",
                str(reports_dir),
            ]
        )
        == 0
    )
    assert (reports_dir / "latest_mock_report.json").exists()
    assert not (reports_dir / "latest_live_report.json").exists()

    # 2. Live run (with mocked client) creates live_report_* and latest_live_report.*,
    # prints progress, records partial API timeout, and never overwrites mock reports
    valid_payload = ProjectAnalysis(
        project_summary="Website.",
        requirements=[
            Requirement(
                name="Website",
                description="Build a website.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="Build a website")],
            )
        ],
    ).model_dump_json()

    calls = {"n": 0}

    class MockModels:
        def generate_content(self, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                return SimpleNamespace(
                    text=valid_payload,
                    usage_metadata=SimpleNamespace(
                        prompt_token_count=50,
                        candidates_token_count=25,
                        total_token_count=75,
                    ),
                )
            raise TimeoutError("Simulated API timeout")

    live_exit = run_eval_cli(
        [
            "--mode",
            "live",
            "--dataset",
            str(ds_file),
            "--output-dir",
            str(reports_dir),
        ],
        gemini_client=SimpleNamespace(models=MockModels()),
    )
    assert live_exit == 0
    stdout = capsys.readouterr().out
    assert "mode=live" in stdout
    assert "model=gemini-test-model" in stdout
    assert "Case 1/2 [LIVE-01]" in stdout
    assert "Case 2/2 [LIVE-02]" in stdout
    assert "FAILED (TimeoutError" in stdout
    assert "test-secret-key" not in stdout

    assert (reports_dir / "latest_live_report.json").exists()
    assert (reports_dir / "latest_live_report.md").exists()
    assert any(p.name.startswith("live_report_") for p in reports_dir.iterdir())
    assert (reports_dir / "latest_mock_report.json").exists()

    live_data = json.loads(
        (reports_dir / "latest_live_report.json").read_text(encoding="utf-8")
    )
    assert live_data["evaluation_mode"] == "live"
    assert live_data["successful_evaluations"] == 1
    assert live_data["failed_evaluations"] == 1
    assert live_data["failure_examples"][0]["test_id"] == "LIVE-02"


def test_keyboard_interrupt_returns_130(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-key")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-test-model")
    dataset_path = (
        Path(__file__).resolve().parent.parent
        / "evaluation"
        / "datasets"
        / "benchmark_requests.json"
    )

    def _raise_interrupt(*args, **kwargs):
        raise KeyboardInterrupt()

    monkeypatch.setattr("evaluation.run_evaluation.evaluate_dataset", _raise_interrupt)
    code = run_eval_cli(
        ["--mode", "mock", "--dataset", str(dataset_path), "--output-dir", str(tmp_path)]
    )
    assert code == 130
    assert "interrupted" in capsys.readouterr().err.lower()


def test_module_execution_invokes_main_with_subprocess(tmp_path):
    import subprocess
    import sys

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "evaluation.run_evaluation",
            "--mode",
            "mock",
            "--test-id",
            "BR-MC-01",
            "--output-dir",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert (
        "Starting BriefReady evaluation (mode=mock, model=mock-dry-run, cases=1"
        in proc.stdout
    )
    assert "Case 1/1 [BR-MC-01]" in proc.stdout
    assert (tmp_path / "latest_mock_report.json").exists()


def test_provider_retry_delay_extraction_and_rate_limit_detection():
    from google.genai import errors

    from evaluation.evaluator import (
        compute_retry_delay,
        extract_retry_delay_seconds,
        is_rate_limit_error,
    )

    api_err = errors.APIError(
        429,
        {
            "error": {
                "code": 429,
                "message": "Quota exceeded. Please retry in 14.5s.",
                "status": "RESOURCE_EXHAUSTED",
                "details": [
                    {
                        "@type": "type.googleapis.com/google.rpc.RetryInfo",
                        "retryDelay": "15s",
                    }
                ],
            }
        },
    )
    assert is_rate_limit_error(api_err) is True
    assert extract_retry_delay_seconds(api_err) == 15.0

    # Header Retry-After fallback
    header_err = SimpleNamespace(
        code=429,
        status="RESOURCE_EXHAUSTED",
        response=SimpleNamespace(headers={"Retry-After": "9"}),
    )
    assert extract_retry_delay_seconds(header_err) == 9.0

    # Non-429 error is not flagged as rate limit
    bad_req = errors.APIError(
        400,
        {"error": {"code": 400, "message": "Invalid argument", "status": "INVALID_ARGUMENT"}},
    )
    assert is_rate_limit_error(bad_req) is False

    delay = compute_retry_delay(
        attempt=1,
        provider_delay=12.0,
        base_backoff=2.0,
        max_backoff=60.0,
        jitter_fn=lambda a, b: a,
    )
    assert delay >= 12.1


def test_429_retry_behavior_max_retries_and_non_retryable_errors(monkeypatch, tmp_path):
    from google.genai import errors

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-test-model")

    case_retry_ok = BenchmarkCase(
        test_id="RETRY-OK",
        category="short_vague",
        original_request="Build a website.",
        expected_requirements=[
            ExpectedRequirement(
                name="Website",
                status="confirmed",
                category="deliverable",
                expected_evidence_quotes=["Build a website"],
            )
        ],
    )
    case_retry_exhausted = BenchmarkCase(
        test_id="RETRY-MAX",
        category="short_vague",
        original_request="Build a portal.",
        expected_requirements=[
            ExpectedRequirement(
                name="Portal",
                status="confirmed",
                category="deliverable",
                expected_evidence_quotes=["Build a portal"],
            )
        ],
    )
    case_non_retryable = BenchmarkCase(
        test_id="NON-RETRY",
        category="short_vague",
        original_request="Build a dashboard.",
        expected_requirements=[
            ExpectedRequirement(
                name="Dashboard",
                status="confirmed",
                category="deliverable",
                expected_evidence_quotes=["Build a dashboard"],
            )
        ],
    )
    case_expected_rej = BenchmarkCase(
        test_id="EXP-REJ",
        category="adversarial_malformed",
        original_request="   ",
        expected_error="ValueError",
    )

    dataset = BenchmarkDataset(
        cases=[case_retry_ok, case_retry_exhausted, case_non_retryable, case_expected_rej]
    )

    website_json = ProjectAnalysis(
        project_summary="Website.",
        requirements=[
            Requirement(
                name="Website",
                description="Build a website.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="Build a website")],
            )
        ],
    ).model_dump_json()

    err_429 = errors.APIError(
        429,
        {
            "error": {
                "code": 429,
                "message": "Quota exceeded. Please retry in 2.5s.",
                "status": "RESOURCE_EXHAUSTED",
            }
        },
    )
    err_400 = errors.APIError(
        400,
        {"error": {"code": 400, "message": "Bad request", "status": "INVALID_ARGUMENT"}},
    )

    call_counts = {"RETRY-OK": 0, "RETRY-MAX": 0, "NON-RETRY": 0}
    recorded_sleeps: list[float] = []

    class MockModels:
        def generate_content(self, **kwargs):
            contents = kwargs["contents"]
            if "Build a website." in contents:
                call_counts["RETRY-OK"] += 1
                if call_counts["RETRY-OK"] == 1:
                    raise err_429
                return SimpleNamespace(text=website_json, usage_metadata=None)
            if "Build a portal." in contents:
                call_counts["RETRY-MAX"] += 1
                raise err_429
            call_counts["NON-RETRY"] += 1
            raise err_400

    cp_file = tmp_path / "live_checkpoint.json"
    report = evaluate_dataset(
        dataset=dataset,
        mock=False,
        gemini_client=SimpleNamespace(models=MockModels()),
        request_interval_seconds=1.0,
        max_retries=2,
        base_backoff_seconds=1.0,
        max_backoff_seconds=10.0,
        sleep_fn=recorded_sleeps.append,
        checkpoint_path=cp_file,
    )

    # RETRY-OK: 1 retry then succeeded; RETRY-MAX: 2 retries then failed; NON-RETRY: 0 retries
    by_id = {r.test_id: r for r in report.case_results}
    assert by_id["RETRY-OK"].success is True
    assert by_id["RETRY-OK"].retry_count == 1
    assert by_id["RETRY-OK"].rate_limited is True
    assert by_id["RETRY-OK"].case_outcome == "evaluated"

    assert by_id["RETRY-MAX"].success is False
    assert by_id["RETRY-MAX"].retry_count == 2
    assert by_id["RETRY-MAX"].rate_limited is True
    assert by_id["RETRY-MAX"].case_outcome == "failed_api"
    assert call_counts["RETRY-MAX"] == 3  # 1 initial + 2 retries

    assert by_id["NON-RETRY"].success is False
    assert by_id["NON-RETRY"].retry_count == 0
    assert by_id["NON-RETRY"].rate_limited is False
    assert call_counts["NON-RETRY"] == 1

    assert by_id["EXP-REJ"].success is True
    assert by_id["EXP-REJ"].expected_error_verified is True
    assert by_id["EXP-REJ"].case_outcome == "expected_rejection"

    # Denominators exclude failed cases and expected rejections: only RETRY-OK scored!
    assert report.total_test_cases == 4
    assert report.successful_evaluations == 2
    assert report.scored_evaluations == 1
    assert report.expected_rejections == 1
    assert report.failed_evaluations == 2
    assert report.deterministic_metrics.scored_case_count == 1
    assert report.deterministic_metrics.extraction_f1 == 1.0
    assert report.retried_cases_count == 2
    assert report.total_retry_attempts == 3
    assert report.metrics_provisional is True
    assert report.benchmark_complete is False
    assert cp_file.exists()
    assert len(recorded_sleeps) >= 3


def test_incremental_checkpoint_resume_and_compatibility_checks(monkeypatch, tmp_path):
    from evaluation.evaluator import load_compatible_checkpoint

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-test-model")

    c1 = BenchmarkCase(
        test_id="RES-01",
        category="short_vague",
        original_request="Build a website.",
        expected_requirements=[
            ExpectedRequirement(
                name="Website",
                status="confirmed",
                category="deliverable",
                expected_evidence_quotes=["Build a website"],
            )
        ],
    )
    c2 = BenchmarkCase(
        test_id="RES-02",
        category="short_vague",
        original_request="Build a portal.",
        expected_requirements=[
            ExpectedRequirement(
                name="Portal",
                status="confirmed",
                category="deliverable",
                expected_evidence_quotes=["Build a portal"],
            )
        ],
    )
    ds = BenchmarkDataset(cases=[c1, c2])
    ds_path = tmp_path / "ds.json"
    ds_path.write_text(ds.model_dump_json(), encoding="utf-8")
    reports_dir = tmp_path / "reports"

    w_json = ProjectAnalysis(
        project_summary="Website.",
        requirements=[
            Requirement(
                name="Website",
                description="Website.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="Build a website")],
            )
        ],
    ).model_dump_json()
    p_json = ProjectAnalysis(
        project_summary="Portal.",
        requirements=[
            Requirement(
                name="Portal",
                description="Portal.",
                category="deliverable",
                status="confirmed",
                evidence=[Evidence(quote="Build a portal")],
            )
        ],
    ).model_dump_json()

    # Run 1: RES-01 succeeds, RES-02 fails with 429
    class Run1Models:
        def generate_content(self, **kwargs):
            if "Build a website." in kwargs["contents"]:
                return SimpleNamespace(text=w_json, usage_metadata=None)
            raise RuntimeError("429 RESOURCE_EXHAUSTED")

    exit1 = run_eval_cli(
        [
            "--mode",
            "live",
            "--dataset",
            str(ds_path),
            "--output-dir",
            str(reports_dir),
            "--request-interval",
            "0",
            "--max-retries",
            "0",
        ],
        gemini_client=SimpleNamespace(models=Run1Models()),
    )
    assert exit1 == 0
    cp_path = reports_dir / "live_checkpoint.json"
    assert cp_path.exists()

    # Model mismatch rejected
    with pytest.raises(ValueError, match="model mismatch"):
        load_compatible_checkpoint(cp_path, "different-model", ds)

    # Dataset mismatch rejected
    modified_ds = BenchmarkDataset(
        cases=[
            c1,
            BenchmarkCase(
                test_id="RES-02",
                category="short_vague",
                original_request="Build a modified portal.",
                expected_requirements=[
                    ExpectedRequirement(
                        name="Portal",
                        status="confirmed",
                        category="deliverable",
                        expected_evidence_quotes=["modified portal"],
                    )
                ],
            ),
        ]
    )
    with pytest.raises(ValueError, match="dataset mismatch"):
        load_compatible_checkpoint(cp_path, "gemini-test-model", modified_ds)

    # Mock report rejected for resume
    assert (
        run_eval_cli(
            [
                "--mode",
                "mock",
                "--dataset",
                str(ds_path),
                "--output-dir",
                str(reports_dir),
            ]
        )
        == 0
    )
    with pytest.raises(ValueError, match="non-live"):
        load_compatible_checkpoint(
            reports_dir / "latest_mock_report.json", "gemini-test-model", ds
        )

    # --mode mock --resume rejected at CLI
    assert (
        run_eval_cli(
            [
                "--mode",
                "mock",
                "--resume",
                "--dataset",
                str(ds_path),
                "--output-dir",
                str(reports_dir),
            ]
        )
        == 2
    )

    # Run 2 (--resume): RES-01 must NOT invoke Gemini again; RES-02 retries and succeeds
    invoked_requests: list[str] = []

    class Run2Models:
        def generate_content(self, **kwargs):
            invoked_requests.append(kwargs["contents"])
            return SimpleNamespace(text=p_json, usage_metadata=None)

    exit2 = run_eval_cli(
        [
            "--mode",
            "live",
            "--resume",
            "--dataset",
            str(ds_path),
            "--output-dir",
            str(reports_dir),
            "--request-interval",
            "0",
            "--max-retries",
            "0",
        ],
        gemini_client=SimpleNamespace(models=Run2Models()),
    )
    assert exit2 == 0
    assert len(invoked_requests) == 1
    assert "Build a portal." in invoked_requests[0]

    resumed_report = json.loads(
        (reports_dir / "latest_live_report.json").read_text(encoding="utf-8")
    )
    assert resumed_report["reused_evaluations"] == 1
    assert resumed_report["fresh_evaluations"] == 1
    assert resumed_report["successful_evaluations"] == 2
    assert resumed_report["failed_evaluations"] == 0
    assert resumed_report["benchmark_complete"] is True
    assert resumed_report["metrics_provisional"] is False
    by_id = {r["test_id"]: r for r in resumed_report["case_results"]}
    assert by_id["RES-01"]["reused_from_prior_run"] is True
    assert by_id["RES-01"]["case_outcome"] == "reused"
    assert by_id["RES-02"]["reused_from_prior_run"] is False
    assert by_id["RES-02"]["case_outcome"] == "evaluated"


