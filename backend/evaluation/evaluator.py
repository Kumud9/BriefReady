from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import random
import re
import time
from types import SimpleNamespace
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field

from ai.config import settings
from ai.extraction import extract_requirements, get_client
from ai.schemas import (
    Evidence,
    ExplicitExclusion,
    MissingInformation,
    ProjectAnalysis,
    Requirement,
)
from evaluation.metrics import CaseMetrics, evaluate_case
from evaluation.schemas.benchmark_schema import BenchmarkCase, BenchmarkDataset

_RETRY_IN_PATTERNS = [
    re.compile(r"retry\s+in\s+(\d+(?:\.\d+)?)s", re.IGNORECASE),
    re.compile(r"retryDelay['\":\s]+(\d+(?:\.\d+)?)s", re.IGNORECASE),
    re.compile(r"retry_after[=:\s]+(\d+(?:\.\d+)?)", re.IGNORECASE),
]


class TokenUsage(BaseModel):
    prompt_tokens: int | None = None
    candidates_tokens: int | None = None
    total_tokens: int | None = None


class _InstrumentedModels:
    def __init__(self, inner_models: Any) -> None:
        self._inner = inner_models
        self.last_latency_ms: float | None = None
        self.last_token_usage: TokenUsage | None = None

    def generate_content(self, **kwargs):
        start = time.perf_counter()
        try:
            response = self._inner.generate_content(**kwargs)
        finally:
            self.last_latency_ms = round((time.perf_counter() - start) * 1000, 2)

        usage = getattr(response, "usage_metadata", None)
        if usage is not None:
            self.last_token_usage = TokenUsage(
                prompt_tokens=getattr(usage, "prompt_token_count", None),
                candidates_tokens=getattr(usage, "candidates_token_count", None),
                total_tokens=getattr(usage, "total_token_count", None),
            )
        else:
            self.last_token_usage = None
        return response


class InstrumentedGeminiClient:
    """Transparent wrapper capturing latency and token usage without altering production code."""

    def __init__(self, inner_client: Any) -> None:
        self.models = _InstrumentedModels(inner_client.models)


def is_rate_limit_error(exc: Exception) -> bool:
    """Return True if an exception represents an HTTP 429 / RESOURCE_EXHAUSTED quota error."""
    code = getattr(exc, "code", None)
    if code == 429:
        return True

    status = str(getattr(exc, "status", "") or "").upper()
    if "RESOURCE_EXHAUSTED" in status:
        return True

    message = str(exc).upper()
    return (
        "RESOURCE_EXHAUSTED" in message
        or "429" in message
        or "RATE LIMIT" in message
        or "QUOTA" in message
    )


def is_timeout_error(exc: Exception) -> bool:
    """Return True if an exception represents an HTTP/SDK/socket timeout (distinct from 429)."""
    if is_rate_limit_error(exc):
        return False
    if isinstance(exc, TimeoutError):
        return True
    if "timeout" in type(exc).__name__.lower():
        return True
    code = getattr(exc, "code", None)
    if code in {408, 504}:
        return True
    text = f"{getattr(exc, 'status', '')} {exc}".upper()
    return "DEADLINE_EXCEEDED" in text or "TIMED OUT" in text or "TIMEOUT" in text


def _find_retry_delay_in_obj(obj: Any) -> float | None:
    if isinstance(obj, dict):
        if "retryDelay" in obj and isinstance(obj["retryDelay"], str):
            m = re.match(r"^(\d+(?:\.\d+)?)s?$", obj["retryDelay"].strip())
            if m:
                return float(m.group(1))
        for value in obj.values():
            found = _find_retry_delay_in_obj(value)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for item in obj:
            found = _find_retry_delay_in_obj(item)
            if found is not None:
                return found
    return None


def extract_retry_delay_seconds(exc: Exception) -> float | None:
    """Extract provider-suggested retry delay in seconds when present."""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None) if response is not None else None
    if headers is not None and hasattr(headers, "get"):
        retry_after = headers.get("Retry-After") or headers.get("retry-after")
        if retry_after is not None:
            try:
                val = float(str(retry_after).strip())
                if val >= 0:
                    return val
            except ValueError:
                pass

    details = getattr(exc, "details", None)
    if details is not None:
        found = _find_retry_delay_in_obj(details)
        if found is not None:
            return found

    for text in (getattr(exc, "message", "") or "", str(exc)):
        for pattern in _RETRY_IN_PATTERNS:
            match = pattern.search(text)
            if match:
                try:
                    return float(match.group(1))
                except ValueError:
                    continue
    return None


def compute_retry_delay(
    attempt: int,
    provider_delay: float | None,
    base_backoff: float,
    max_backoff: float,
    jitter_fn: Callable[[float, float], float] = random.uniform,
) -> float:
    """Compute bounded exponential backoff with jitter, respecting provider retry delays."""
    exp_delay = min(max_backoff, base_backoff * (2 ** max(0, attempt - 1)))
    jitter = jitter_fn(0.0, min(2.0, exp_delay * 0.25))
    computed = min(max_backoff, exp_delay + jitter)

    if provider_delay is not None and provider_delay > 0:
        # Respect provider retry delay plus small positive jitter
        provider_with_jitter = provider_delay + jitter_fn(0.1, 1.0)
        return round(max(computed, provider_with_jitter), 3)

    return round(computed, 3)


def compute_dataset_fingerprint(dataset: BenchmarkDataset) -> str:
    canonical = [
        {
            "test_id": c.test_id,
            "category": c.category,
            "original_request": c.original_request,
            "expected_error": c.expected_error,
            "expected_requirements": [r.model_dump() for r in c.expected_requirements],
            "expected_missing_information": [
                m.model_dump() for m in c.expected_missing_information
            ],
            "expected_contradictions": [
                x.model_dump() for x in c.expected_contradictions
            ],
            "expected_exclusions": c.expected_exclusions,
        }
        for c in dataset.cases
    ]
    payload = json.dumps(canonical, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def build_mock_client_for_case(case: BenchmarkCase) -> Any:
    """Create a synthetic mocked client solely for --mode mock dry-run verification."""

    requirements = [
        Requirement(
            name=req.name,
            description=f"{req.name} requested by the client.",
            category=req.category,
            status=req.status,
            evidence=[Evidence(quote=q) for q in req.expected_evidence_quotes],
            clarification_question=(
                f"Could you clarify '{req.name}'?"
                if req.status == "unclear"
                else None
            ),
            priority="high" if req.is_contradictory else "medium",
        )
        for req in case.expected_requirements
    ]
    missing = [
        MissingInformation(
            name=m.name,
            description=f"Missing {m.name}.",
            category=m.category,
            priority=m.priority or "high",
            clarification_question=f"What is the {m.name.lower()}?",
        )
        for m in case.expected_missing_information
    ]
    exclusions = []
    for excl in case.expected_exclusions:
        if excl in case.original_request:
            exclusions.append(
                ExplicitExclusion(
                    item=excl,
                    description=f"Client excluded {excl}.",
                    evidence=[Evidence(quote=excl)],
                )
            )
    analysis = ProjectAnalysis(
        project_summary=case.original_request.strip() or "Empty request",
        requirements=requirements,
        missing_information=missing,
        explicit_exclusions=exclusions,
    )
    payload_json = analysis.model_dump_json()

    class _MockModels:
        def generate_content(self, **kwargs):
            return SimpleNamespace(text=payload_json, usage_metadata=None)

    return SimpleNamespace(models=_MockModels())


class CasePredictionSummary(BaseModel):
    project_summary: str = ""
    requirements: list[dict[str, Any]] = Field(default_factory=list)
    missing_information: list[dict[str, Any]] = Field(default_factory=list)
    clarification_questions: list[dict[str, str]] = Field(default_factory=list)
    explicit_exclusions: list[str] = Field(default_factory=list)
    rejected_evidence_count: int = 0


def _build_prediction_summary(analysis: ProjectAnalysis) -> CasePredictionSummary:
    return CasePredictionSummary(
        project_summary=analysis.project_summary,
        requirements=[
            {
                "name": req.name,
                "category": req.category,
                "status": req.status,
                "priority": req.priority,
                "evidence_quotes": [ev.quote for ev in req.evidence],
            }
            for req in analysis.requirements
        ],
        missing_information=[
            {
                "name": item.name,
                "category": item.category,
                "priority": item.priority,
            }
            for item in analysis.missing_information
        ],
        clarification_questions=analysis.get_clarification_questions(),
        explicit_exclusions=[excl.item for excl in analysis.explicit_exclusions],
        rejected_evidence_count=len(getattr(analysis, "_rejected_evidence", [])),
    )


class CaseEvaluationResult(BaseModel):
    test_id: str
    category: str
    success: bool
    case_outcome: Literal[
        "evaluated", "expected_rejection", "failed_api", "reused"
    ] = "evaluated"
    expected_error_verified: bool = False
    error_type: str | None = None
    error_message: str | None = None
    retry_count: int = 0
    retry_delays_seconds: list[float] = Field(default_factory=list)
    rate_limited: bool = False
    timed_out: bool = False
    request_timeout_seconds: float | None = None
    reused_from_prior_run: bool = False
    latency_ms: float | None = None
    total_case_ms: float | None = None
    local_processing_ms: float | None = None
    attempt_latencies_ms: list[float] = Field(default_factory=list)
    token_usage: TokenUsage | None = None
    predicted_summary: CasePredictionSummary | None = None
    metrics: CaseMetrics | None = None


class EvaluationCheckpoint(BaseModel):
    checkpoint_version: str = "1.0"
    evaluation_mode: Literal["live"] = "live"
    model_name: str
    dataset_version: str
    dataset_fingerprint: str
    updated_at: str
    results_by_id: dict[str, CaseEvaluationResult] = Field(default_factory=dict)


class LatencySummary(BaseModel):
    count: int
    avg_ms: float | None = None
    p50_ms: float | None = None
    p95_ms: float | None = None
    max_ms: float | None = None


class TokenUsageSummary(BaseModel):
    cases_with_usage: int
    total_prompt_tokens: int | None = None
    total_candidates_tokens: int | None = None
    total_tokens: int | None = None


class DeterministicAggregateMetrics(BaseModel):
    scored_case_count: int = 0
    extraction_precision: float
    extraction_recall: float
    extraction_f1: float
    duplicate_requirements_total: int
    classification_status_accuracy: float | None = None
    classification_category_accuracy: float | None = None
    missing_info_precision: float
    missing_info_recall: float
    missing_info_f1: float
    evidence_quote_validity_rate: float
    expected_evidence_recall: float
    evidence_grounding_accuracy: float
    rejected_evidence_total: int
    contradiction_cases_total: int
    contradiction_detection_rate: float | None = None
    clarification_no_duplicate_rate: float
    clarification_forbidden_avoidance_rate: float
    clarification_expected_topic_coverage: float
    hallucination_rate: float
    brief_completeness_rate: float


class ManualReviewSummary(BaseModel):
    cases_requiring_manual_review: int
    manual_review_note: str = (
        "Clarification question phrasing quality, client-friendliness, and "
        "nuanced ambiguity trade-offs require human review and are not "
        "assigned an automated subjective score."
    )
    criteria_by_case: list[dict[str, str]] = Field(default_factory=list)


class FailureExample(BaseModel):
    test_id: str
    category: str
    reason: str
    error_message: str | None = None


class EvaluationReport(BaseModel):
    report_version: str = "1.0"
    evaluation_mode: Literal["live", "mock_dry_run"]
    model_name: str
    timestamp: str
    dataset_version: str
    dataset_fingerprint: str
    total_dataset_cases: int
    total_test_cases: int
    successful_evaluations: int
    scored_evaluations: int
    expected_rejections: int
    failed_evaluations: int
    reused_evaluations: int = 0
    fresh_evaluations: int = 0
    retried_cases_count: int = 0
    total_retry_attempts: int = 0
    timed_out_cases_count: int = 0
    benchmark_complete: bool = True
    metrics_provisional: bool = False
    provisional_reason: str | None = None
    deterministic_metrics: DeterministicAggregateMetrics
    manual_review_metrics: ManualReviewSummary
    latency_ms: LatencySummary
    token_usage: TokenUsageSummary
    failure_examples: list[FailureExample] = Field(default_factory=list)
    recommended_improvements: list[str] = Field(default_factory=list)
    case_results: list[CaseEvaluationResult] = Field(default_factory=list)


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (pct / 100.0) * (len(sorted_values) - 1)
    lower = math.floor(rank)
    upper = math.ceil(rank)
    if lower == upper:
        return sorted_values[lower]
    fraction = rank - lower
    return round(
        sorted_values[lower] + fraction * (sorted_values[upper] - sorted_values[lower]),
        2,
    )


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def _build_recommendations(
    agg: DeterministicAggregateMetrics,
    failures: list[FailureExample],
    failed_api_count: int,
    timed_out_count: int = 0,
) -> list[str]:
    recs: list[str] = []
    if failed_api_count > 0:
        recs.append(
            f"Resume or re-run failed API cases ({failed_api_count} failed); adjust EVALUATION_REQUEST_INTERVAL_SECONDS or retry budget if rate-limited."
        )
    if timed_out_count > 0:
        recs.append(
            f"Investigate the {timed_out_count} case(s) that experienced request timeouts; tune GEMINI_REQUEST_TIMEOUT_SECONDS or retry budget if needed."
        )
    if failures:
        recs.append(
            f"Investigate the {len(failures)} failed or low-scoring test case(s) listed in failure examples."
        )
    if agg.scored_case_count == 0:
        return recs or ["No cases were scored; resolve API errors and re-run evaluation."]
    if agg.extraction_recall < 0.85:
        recs.append(
            "Improve requirement decomposition recall in prompts for multi-feature or terse requests."
        )
    if agg.extraction_precision < 0.85 or agg.duplicate_requirements_total > 0:
        recs.append(
            "Tighten prompt constraints and post-processing deduplication to reduce false-positive or duplicate requirements."
        )
    if (
        agg.classification_status_accuracy is not None
        and agg.classification_status_accuracy < 0.9
    ):
        recs.append(
            "Refine confirmed vs. unclear classification rules so explicit requirements are not downgraded unnecessarily."
        )
    if agg.missing_info_f1 < 0.8:
        recs.append(
            "Strengthen context-aware missing-information detection across deadlines, roles, scope, and integrations."
        )
    if (
        agg.contradiction_detection_rate is not None
        and agg.contradiction_detection_rate < 0.9
    ):
        recs.append(
            "Add explicit contradiction examples to the extraction prompt to flag conflicting constraints as unclear."
        )
    if agg.hallucination_rate > 0.05:
        recs.append(
            "Review prompt injection resistance and evidence grounding to eliminate unsupported claims."
        )
    if not recs:
        recs.append(
            "Deterministic metrics met baseline thresholds; perform manual review on clarification question phrasing and edge cases."
        )
    return recs


def load_compatible_checkpoint(
    checkpoint_path: Path,
    expected_model: str,
    dataset: BenchmarkDataset,
) -> dict[str, CaseEvaluationResult]:
    """Load prior successful live results if model and dataset match strictly."""
    if not checkpoint_path.exists():
        raise FileNotFoundError(
            f"Resume checkpoint not found: {checkpoint_path}"
        )

    raw = json.loads(checkpoint_path.read_text(encoding="utf-8"))
    if raw.get("evaluation_mode") != "live":
        raise ValueError(
            f"Cannot resume from non-live checkpoint/report (mode={raw.get('evaluation_mode')!r})."
        )
    if raw.get("model_name") != expected_model:
        raise ValueError(
            f"Checkpoint model mismatch: checkpoint has {raw.get('model_name')!r}, "
            f"current config is {expected_model!r}."
        )
    expected_fp = compute_dataset_fingerprint(dataset)
    if raw.get("dataset_version") != dataset.dataset_version or (
        raw.get("dataset_fingerprint")
        and raw.get("dataset_fingerprint") != expected_fp
    ):
        raise ValueError(
            "Checkpoint dataset mismatch: benchmark dataset version or contents changed."
        )

    reusable: dict[str, CaseEvaluationResult] = {}
    if "results_by_id" in raw:
        checkpoint = EvaluationCheckpoint.model_validate(raw)
        items = checkpoint.results_by_id.values()
    elif "case_results" in raw:
        items = [
            CaseEvaluationResult.model_validate(item)
            for item in raw["case_results"]
        ]
    else:
        raise ValueError("Unrecognized checkpoint or report format.")

    for res in items:
        # Preserve only successful results; failed cases will be retried.
        if res.success:
            reusable[res.test_id] = res.model_copy(
                deep=True,
                update={
                    "reused_from_prior_run": True,
                    "case_outcome": "reused",
                },
            )
    return reusable


def save_checkpoint(
    checkpoint_path: Path,
    model_name: str,
    dataset: BenchmarkDataset,
    results_by_id: dict[str, CaseEvaluationResult],
) -> None:
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    cp = EvaluationCheckpoint(
        model_name=model_name,
        dataset_version=dataset.dataset_version,
        dataset_fingerprint=compute_dataset_fingerprint(dataset),
        updated_at=datetime.now(timezone.utc).isoformat(),
        results_by_id=results_by_id,
    )
    tmp_path = checkpoint_path.with_suffix(".tmp")
    tmp_path.write_text(cp.model_dump_json(indent=2), encoding="utf-8")
    tmp_path.replace(checkpoint_path)


def evaluate_dataset(
    dataset: BenchmarkDataset,
    category: str | None = None,
    test_id: str | None = None,
    mock: bool = False,
    gemini_client: Any = None,
    progress_callback: Callable[
        [int, int, BenchmarkCase, CaseEvaluationResult | None], None
    ]
    | None = None,
    request_interval_seconds: float | None = None,
    max_retries: int | None = None,
    base_backoff_seconds: float | None = None,
    max_backoff_seconds: float | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    checkpoint_path: Path | None = None,
    prior_results_by_id: dict[str, CaseEvaluationResult] | None = None,
) -> EvaluationReport:
    cases = dataset.cases
    if category:
        cases = [c for c in cases if c.category == category]
    if test_id:
        cases = [c for c in cases if c.test_id == test_id]

    if not cases:
        raise ValueError(
            f"No benchmark cases matched filters (category={category!r}, test_id={test_id!r})."
        )

    if mock:
        if prior_results_by_id:
            raise ValueError("Cannot reuse prior live results in mock mode.")
        model_name = "mock-dry-run"
        mode: Literal["live", "mock_dry_run"] = "mock_dry_run"
    else:
        settings.validate()
        model_name = settings.GEMINI_MODEL or "unknown"
        mode = "live"

    interval = (
        0.0
        if mock
        else (
            settings.EVALUATION_REQUEST_INTERVAL_SECONDS
            if request_interval_seconds is None
            else max(0.0, request_interval_seconds)
        )
    )
    retries_limit = (
        0
        if mock
        else (
            settings.EVALUATION_MAX_RETRIES
            if max_retries is None
            else max(0, max_retries)
        )
    )
    base_backoff = (
        settings.EVALUATION_BASE_BACKOFF_SECONDS
        if base_backoff_seconds is None
        else max(0.1, base_backoff_seconds)
    )
    max_backoff = (
        settings.EVALUATION_MAX_BACKOFF_SECONDS
        if max_backoff_seconds is None
        else max(base_backoff, max_backoff_seconds)
    )

    base_live_client = None
    if not mock:
        base_live_client = gemini_client or get_client()

    results_by_id: dict[str, CaseEvaluationResult] = dict(
        prior_results_by_id or {}
    )
    results: list[CaseEvaluationResult] = []
    failures: list[FailureExample] = []
    dataset_fp = compute_dataset_fingerprint(dataset)

    total_cases = len(cases)
    made_live_request = False

    for index, case in enumerate(cases, start=1):
        if progress_callback is not None:
            progress_callback(index, total_cases, case, None)

        if not mock and case.test_id in results_by_id and results_by_id[case.test_id].success:
            reused = results_by_id[case.test_id]
            results.append(reused)
            if reused.metrics is not None and (
                reused.metrics.extraction.f1 < 0.7
                or reused.metrics.hallucination.hallucination_rate > 0.2
            ):
                failures.append(
                    FailureExample(
                        test_id=case.test_id,
                        category=case.category,
                        reason=(
                            f"Low extraction F1 ({reused.metrics.extraction.f1}) or "
                            f"high hallucination rate ({reused.metrics.hallucination.hallucination_rate})"
                        ),
                    )
                )
            if progress_callback is not None:
                progress_callback(index, total_cases, case, reused)
            continue

        # Request pacing between sequential live Gemini calls
        if not mock and made_live_request and interval > 0 and case.expected_error is None:
            sleep_fn(interval)

        raw_client = (
            build_mock_client_for_case(case) if mock else base_live_client
        )

        retry_count = 0
        retry_delays: list[float] = []
        attempt_latencies: list[float] = []
        saw_rate_limit = False
        saw_timeout = False
        configured_timeout_s = (
            None if mock else settings.GEMINI_REQUEST_TIMEOUT_SECONDS
        )
        case_start = time.perf_counter()
        case_res: CaseEvaluationResult | None = None

        while True:
            instrumented = InstrumentedGeminiClient(raw_client)
            start = time.perf_counter()
            if not mock and case.expected_error is None:
                made_live_request = True

            try:
                analysis = extract_requirements(
                    case.original_request,
                    gemini_client=instrumented,
                )
                extract_wall_ms = round((time.perf_counter() - start) * 1000, 2)
                elapsed_ms = (
                    instrumented.models.last_latency_ms
                    if instrumented.models.last_latency_ms is not None
                    else extract_wall_ms
                )
                attempt_latencies.append(elapsed_ms)
                extract_local_ms = max(0.0, extract_wall_ms - elapsed_ms)
            except ValueError as err:
                elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
                total_case_ms = round((time.perf_counter() - case_start) * 1000, 2)
                if case.expected_error == "ValueError":
                    case_res = CaseEvaluationResult(
                        test_id=case.test_id,
                        category=case.category,
                        success=True,
                        case_outcome="expected_rejection",
                        expected_error_verified=True,
                        retry_count=retry_count,
                        retry_delays_seconds=retry_delays,
                        rate_limited=saw_rate_limit,
                        timed_out=saw_timeout,
                        request_timeout_seconds=configured_timeout_s,
                        latency_ms=elapsed_ms,
                        total_case_ms=total_case_ms,
                        local_processing_ms=elapsed_ms,
                        attempt_latencies_ms=attempt_latencies,
                    )
                else:
                    msg = str(err)
                    case_res = CaseEvaluationResult(
                        test_id=case.test_id,
                        category=case.category,
                        success=False,
                        case_outcome="failed_api",
                        error_type="ValueError",
                        error_message=msg,
                        retry_count=retry_count,
                        retry_delays_seconds=retry_delays,
                        rate_limited=saw_rate_limit,
                        timed_out=saw_timeout,
                        request_timeout_seconds=configured_timeout_s,
                        latency_ms=elapsed_ms,
                        total_case_ms=total_case_ms,
                        local_processing_ms=elapsed_ms,
                        attempt_latencies_ms=attempt_latencies,
                    )
                    failures.append(
                        FailureExample(
                            test_id=case.test_id,
                            category=case.category,
                            reason="Unexpected ValueError during extraction",
                            error_message=msg,
                        )
                    )
                break
            except Exception as err:
                attempt_wall_ms = round((time.perf_counter() - start) * 1000, 2)
                elapsed_ms = (
                    instrumented.models.last_latency_ms
                    if instrumented.models.last_latency_ms is not None
                    else attempt_wall_ms
                )
                attempt_latencies.append(elapsed_ms)
                rate_limited_err = is_rate_limit_error(err)
                timeout_err = is_timeout_error(err)
                if not mock and (rate_limited_err or timeout_err):
                    if rate_limited_err:
                        saw_rate_limit = True
                    if timeout_err:
                        saw_timeout = True
                    if retry_count < retries_limit:
                        retry_count += 1
                        provider_delay = (
                            extract_retry_delay_seconds(err)
                            if rate_limited_err
                            else None
                        )
                        retry_base = (
                            min(base_backoff, 1.0)
                            if timeout_err and not rate_limited_err and base_backoff_seconds is None
                            else base_backoff
                        )
                        delay = compute_retry_delay(
                            attempt=retry_count,
                            provider_delay=provider_delay,
                            base_backoff=retry_base,
                            max_backoff=max_backoff,
                        )
                        retry_delays.append(delay)
                        sleep_fn(delay)
                        continue

                err_type = type(err).__name__
                msg = str(err)
                case_res = CaseEvaluationResult(
                    test_id=case.test_id,
                    category=case.category,
                    success=False,
                    case_outcome="failed_api",
                    error_type=err_type,
                    error_message=msg,
                    retry_count=retry_count,
                    retry_delays_seconds=retry_delays,
                    rate_limited=saw_rate_limit,
                    timed_out=saw_timeout,
                    request_timeout_seconds=configured_timeout_s,
                    latency_ms=elapsed_ms,
                    total_case_ms=round((time.perf_counter() - case_start) * 1000, 2),
                    local_processing_ms=round(max(0.0, attempt_wall_ms - elapsed_ms), 2),
                    attempt_latencies_ms=attempt_latencies,
                    token_usage=instrumented.models.last_token_usage,
                )
                failure_reason = (
                    f"Pipeline timed out ({err_type}) after {retry_count} retr{'y' if retry_count == 1 else 'ies'}"
                    if saw_timeout and not saw_rate_limit
                    else f"Pipeline raised {err_type} after {retry_count} retr{'y' if retry_count == 1 else 'ies'}"
                )
                failures.append(
                    FailureExample(
                        test_id=case.test_id,
                        category=case.category,
                        reason=failure_reason,
                        error_message=msg,
                    )
                )
                break

            if case.expected_error is not None:
                msg = f"Expected {case.expected_error} but extraction succeeded."
                case_res = CaseEvaluationResult(
                    test_id=case.test_id,
                    category=case.category,
                    success=False,
                    case_outcome="failed_api",
                    error_type="MissingExpectedError",
                    error_message=msg,
                    retry_count=retry_count,
                    retry_delays_seconds=retry_delays,
                    rate_limited=saw_rate_limit,
                    timed_out=saw_timeout,
                    request_timeout_seconds=configured_timeout_s,
                    latency_ms=elapsed_ms,
                    total_case_ms=round((time.perf_counter() - case_start) * 1000, 2),
                    local_processing_ms=round(extract_local_ms, 2),
                    attempt_latencies_ms=attempt_latencies,
                    token_usage=instrumented.models.last_token_usage,
                )
                failures.append(
                    FailureExample(
                        test_id=case.test_id,
                        category=case.category,
                        reason="Expected validation error did not occur",
                        error_message=msg,
                    )
                )
                break

            eval_start = time.perf_counter()
            case_metrics = evaluate_case(case, analysis)
            prediction_summary = _build_prediction_summary(analysis)
            eval_local_ms = (time.perf_counter() - eval_start) * 1000
            local_processing_ms = round(extract_local_ms + eval_local_ms, 2)
            total_case_ms = round((time.perf_counter() - case_start) * 1000, 2)
            case_res = CaseEvaluationResult(
                test_id=case.test_id,
                category=case.category,
                success=True,
                case_outcome="evaluated",
                retry_count=retry_count,
                retry_delays_seconds=retry_delays,
                rate_limited=saw_rate_limit,
                timed_out=saw_timeout,
                request_timeout_seconds=configured_timeout_s,
                latency_ms=elapsed_ms,
                total_case_ms=total_case_ms,
                local_processing_ms=local_processing_ms,
                attempt_latencies_ms=attempt_latencies,
                token_usage=instrumented.models.last_token_usage,
                predicted_summary=prediction_summary,
                metrics=case_metrics,
            )
            if (
                case_metrics.extraction.f1 < 0.7
                or case_metrics.hallucination.hallucination_rate > 0.2
            ):
                failures.append(
                    FailureExample(
                        test_id=case.test_id,
                        category=case.category,
                        reason=(
                            f"Low extraction F1 ({case_metrics.extraction.f1}) or "
                            f"high hallucination rate ({case_metrics.hallucination.hallucination_rate})"
                        ),
                    )
                )
            break

        assert case_res is not None
        results.append(case_res)
        results_by_id[case.test_id] = case_res

        if not mock and checkpoint_path is not None:
            save_checkpoint(
                checkpoint_path=checkpoint_path,
                model_name=model_name,
                dataset=dataset,
                results_by_id=results_by_id,
            )

        if progress_callback is not None:
            progress_callback(index, total_cases, case, case_res)

    scored = [r.metrics for r in results if r.success and r.metrics is not None]
    successful_count = sum(1 for r in results if r.success)
    expected_rejections = sum(1 for r in results if r.expected_error_verified)
    failed_count = len(results) - successful_count
    reused_count = sum(1 for r in results if r.reused_from_prior_run)
    fresh_count = successful_count - reused_count
    retried_cases_count = sum(1 for r in results if r.retry_count > 0)
    total_retry_attempts = sum(r.retry_count for r in results)
    timed_out_cases_count = sum(1 for r in results if r.timed_out)

    status_accs = [
        m.classification.status_accuracy
        for m in scored
        if m.classification.status_accuracy is not None
    ]
    cat_accs = [
        m.classification.category_accuracy
        for m in scored
        if m.classification.category_accuracy is not None
    ]
    contradiction_cases = [m for m in scored if m.contradiction.applicable]
    contradiction_rate = (
        round(
            sum(1 for m in contradiction_cases if m.contradiction.detected)
            / len(contradiction_cases),
            4,
        )
        if contradiction_cases
        else None
    )

    agg = DeterministicAggregateMetrics(
        scored_case_count=len(scored),
        extraction_precision=_mean([m.extraction.precision for m in scored]),
        extraction_recall=_mean([m.extraction.recall for m in scored]),
        extraction_f1=_mean([m.extraction.f1 for m in scored]),
        duplicate_requirements_total=sum(
            m.extraction.duplicate_requirement_count for m in scored
        ),
        classification_status_accuracy=(
            _mean(status_accs) if status_accs else None
        ),
        classification_category_accuracy=(
            _mean(cat_accs) if cat_accs else None
        ),
        missing_info_precision=_mean(
            [m.missing_information.precision for m in scored]
        ),
        missing_info_recall=_mean(
            [m.missing_information.recall for m in scored]
        ),
        missing_info_f1=_mean([m.missing_information.f1 for m in scored]),
        evidence_quote_validity_rate=_mean(
            [m.evidence.quote_validity_rate for m in scored]
        ),
        expected_evidence_recall=_mean(
            [m.evidence.expected_evidence_recall for m in scored]
        ),
        evidence_grounding_accuracy=_mean(
            [m.evidence.grounding_accuracy for m in scored]
        ),
        rejected_evidence_total=sum(
            m.evidence.rejected_evidence_count for m in scored
        ),
        contradiction_cases_total=len(contradiction_cases),
        contradiction_detection_rate=contradiction_rate,
        clarification_no_duplicate_rate=_mean(
            [1.0 if m.clarification_questions.no_duplicate_questions else 0.0 for m in scored]
        ),
        clarification_forbidden_avoidance_rate=_mean(
            [m.clarification_questions.forbidden_topic_avoidance_rate for m in scored]
        ),
        clarification_expected_topic_coverage=_mean(
            [m.clarification_questions.expected_topic_coverage for m in scored]
        ),
        hallucination_rate=_mean(
            [m.hallucination.hallucination_rate for m in scored]
        ),
        brief_completeness_rate=_mean(
            [m.brief_completeness.completeness_score for m in scored]
        ),
    )

    latencies = sorted(
        r.latency_ms for r in results if r.latency_ms is not None
    )
    latency_summary = LatencySummary(
        count=len(latencies),
        avg_ms=round(sum(latencies) / len(latencies), 2) if latencies else None,
        p50_ms=_percentile(latencies, 50) if latencies else None,
        p95_ms=_percentile(latencies, 95) if latencies else None,
        max_ms=latencies[-1] if latencies else None,
    )

    usage_records = [r.token_usage for r in results if r.token_usage is not None]
    if usage_records:
        p_tokens = [u.prompt_tokens for u in usage_records if u.prompt_tokens is not None]
        c_tokens = [u.candidates_tokens for u in usage_records if u.candidates_tokens is not None]
        t_tokens = [u.total_tokens for u in usage_records if u.total_tokens is not None]
        token_summary = TokenUsageSummary(
            cases_with_usage=len(usage_records),
            total_prompt_tokens=sum(p_tokens) if p_tokens else None,
            total_candidates_tokens=sum(c_tokens) if c_tokens else None,
            total_tokens=sum(t_tokens) if t_tokens else None,
        )
    else:
        token_summary = TokenUsageSummary(cases_with_usage=0)

    manual_review_items = [
        {
            "test_id": c.test_id,
            "category": c.category,
            "criteria_notes": c.clarification_criteria.criteria_notes,
        }
        for c in cases
        if c.clarification_criteria.requires_manual_review
    ]
    manual_summary = ManualReviewSummary(
        cases_requiring_manual_review=len(manual_review_items),
        criteria_by_case=manual_review_items,
    )

    provisional_reasons: list[str] = []
    if failed_count > 0:
        provisional_reasons.append(f"{failed_count} benchmark case(s) failed")
    if len(results) < len(dataset.cases):
        provisional_reasons.append(
            f"filtered subset ({len(results)}/{len(dataset.cases)} dataset cases)"
        )
    benchmark_complete = len(provisional_reasons) == 0
    metrics_provisional = not benchmark_complete

    recommendations = _build_recommendations(
        agg, failures, failed_count, timed_out_cases_count
    )

    return EvaluationReport(
        evaluation_mode=mode,
        model_name=model_name,
        timestamp=datetime.now(timezone.utc).isoformat(),
        dataset_version=dataset.dataset_version,
        dataset_fingerprint=dataset_fp,
        total_dataset_cases=len(dataset.cases),
        total_test_cases=len(results),
        successful_evaluations=successful_count,
        scored_evaluations=len(scored),
        expected_rejections=expected_rejections,
        failed_evaluations=failed_count,
        reused_evaluations=reused_count,
        fresh_evaluations=fresh_count,
        retried_cases_count=retried_cases_count,
        total_retry_attempts=total_retry_attempts,
        timed_out_cases_count=timed_out_cases_count,
        benchmark_complete=benchmark_complete,
        metrics_provisional=metrics_provisional,
        provisional_reason="; ".join(provisional_reasons) if provisional_reasons else None,
        deterministic_metrics=agg,
        manual_review_metrics=manual_summary,
        latency_ms=latency_summary,
        token_usage=token_summary,
        failure_examples=failures,
        recommended_improvements=recommendations,
        case_results=results,
    )


def render_markdown_report(report: EvaluationReport) -> str:
    dm = report.deterministic_metrics
    status_label = (
        "PROVISIONAL (Incomplete Coverage)"
        if report.metrics_provisional
        else "COMPLETE"
    )
    lines = [
        "# BriefReady AI Quality Evaluation Report",
        "",
        f"- **Mode**: `{report.evaluation_mode}`",
        f"- **Report Status**: **{status_label}**",
        f"- **Model**: `{report.model_name}`",
        f"- **Timestamp (UTC)**: `{report.timestamp}`",
        f"- **Dataset Version / Fingerprint**: `{report.dataset_version}` (`{report.dataset_fingerprint}`)",
        f"- **Total Test Cases**: {report.total_test_cases} (of {report.total_dataset_cases} in dataset)",
        f"- **Successful Evaluations**: {report.successful_evaluations} (scored: {report.scored_evaluations}, expected rejections: {report.expected_rejections})",
        f"- **Fresh / Reused Results**: {report.fresh_evaluations} fresh, {report.reused_evaluations} reused",
        f"- **Failed API Evaluations**: {report.failed_evaluations}",
        f"- **Retried Cases / Attempts**: {report.retried_cases_count} case(s), {report.total_retry_attempts} retry attempt(s)",
        f"- **Timed-Out Cases**: {report.timed_out_cases_count}",
        "",
    ]
    if report.metrics_provisional and report.provisional_reason:
        lines.extend(
            [
                f"> **PROVISIONAL METRICS**: {report.provisional_reason}. Failed API calls are excluded from quality metric denominators.",
                "",
            ]
        )
    if report.evaluation_mode == "mock_dry_run":
        lines.extend(
            [
                "> **NOTE**: Executed in `mock_dry_run` mode. These scores verify pipeline and metric wiring only and do **not** measure real-world Gemini accuracy.",
                "",
            ]
        )

    lines.extend(
        [
            f"## Deterministic Automated Metrics (n={dm.scored_case_count} scored cases)",
            "",
            "| Metric | Value |",
            "|---|---|",
            f"| Extraction Precision | {dm.extraction_precision:.4f} |",
            f"| Extraction Recall | {dm.extraction_recall:.4f} |",
            f"| Extraction F1 | {dm.extraction_f1:.4f} |",
            f"| Duplicate Requirements Detected | {dm.duplicate_requirements_total} |",
            f"| Classification Status Accuracy | {dm.classification_status_accuracy if dm.classification_status_accuracy is not None else 'N/A'} |",
            f"| Classification Category Accuracy | {dm.classification_category_accuracy if dm.classification_category_accuracy is not None else 'N/A'} |",
            f"| Missing-Info Precision | {dm.missing_info_precision:.4f} |",
            f"| Missing-Info Recall | {dm.missing_info_recall:.4f} |",
            f"| Missing-Info F1 | {dm.missing_info_f1:.4f} |",
            f"| Evidence Quote Validity Rate | {dm.evidence_quote_validity_rate:.4f} |",
            f"| Expected Evidence Recall | {dm.expected_evidence_recall:.4f} |",
            f"| Evidence Grounding Accuracy | {dm.evidence_grounding_accuracy:.4f} |",
            f"| Rejected Evidence Items | {dm.rejected_evidence_total} |",
            f"| Contradiction Detection Rate ({dm.contradiction_cases_total} cases) | {dm.contradiction_detection_rate if dm.contradiction_detection_rate is not None else 'N/A'} |",
            f"| Clarification No-Duplicate Rate | {dm.clarification_no_duplicate_rate:.4f} |",
            f"| Clarification Forbidden-Topic Avoidance | {dm.clarification_forbidden_avoidance_rate:.4f} |",
            f"| Clarification Expected-Topic Coverage | {dm.clarification_expected_topic_coverage:.4f} |",
            f"| Hallucination Rate | {dm.hallucination_rate:.4f} |",
            f"| Brief Completeness Rate | {dm.brief_completeness_rate:.4f} |",
            "",
            "## Latency & Token Usage",
            "",
            f"- **Average Latency**: {report.latency_ms.avg_ms} ms",
            f"- **P50 Latency**: {report.latency_ms.p50_ms} ms",
            f"- **P95 Latency**: {report.latency_ms.p95_ms} ms",
            f"- **Max Latency**: {report.latency_ms.max_ms} ms",
            f"- **Cases with Token Usage**: {report.token_usage.cases_with_usage}",
            f"- **Prompt Tokens**: {report.token_usage.total_prompt_tokens}",
            f"- **Candidate Tokens**: {report.token_usage.total_candidates_tokens}",
            f"- **Total Tokens**: {report.token_usage.total_tokens}",
            "",
            "## Manually Reviewed Metrics",
            "",
            f"- **Cases Flagged for Manual Review**: {report.manual_review_metrics.cases_requiring_manual_review}",
            f"- **Assessment Policy**: {report.manual_review_metrics.manual_review_note}",
            "",
            "## Failure Examples",
            "",
        ]
    )

    if not report.failure_examples:
        lines.append("- None observed.")
    else:
        for f in report.failure_examples:
            err = f" — `{f.error_message}`" if f.error_message else ""
            lines.append(f"- **{f.test_id}** (`{f.category}`): {f.reason}{err}")

    lines.extend(["", "## Recommended Improvements", ""])
    for rec in report.recommended_improvements:
        lines.append(f"- {rec}")

    return "\n".join(lines) + "\n"


def save_reports(
    report: EvaluationReport,
    output_dir: str | Path,
) -> tuple[Path, Path]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    prefix = (
        "mock_report"
        if report.evaluation_mode == "mock_dry_run"
        else "live_report"
    )

    json_path = out / f"{prefix}_{stamp}.json"
    md_path = out / f"{prefix}_{stamp}.md"
    latest_json = out / f"latest_{prefix}.json"
    latest_md = out / f"latest_{prefix}.md"

    json_payload = report.model_dump_json(indent=2)
    md_payload = render_markdown_report(report)

    json_path.write_text(json_payload, encoding="utf-8")
    md_path.write_text(md_payload, encoding="utf-8")
    latest_json.write_text(json_payload, encoding="utf-8")
    latest_md.write_text(md_payload, encoding="utf-8")
    return json_path, md_path
