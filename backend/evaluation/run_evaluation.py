import argparse
from pathlib import Path
import sys
from typing import Any

from ai.config import settings
from evaluation.evaluator import (
    CaseEvaluationResult,
    EvaluationReport,
    evaluate_dataset,
    load_compatible_checkpoint,
    save_reports,
)
from evaluation.schemas.benchmark_schema import BenchmarkCase, BenchmarkDataset

_DEFAULT_DATASET = (
    Path(__file__).resolve().parent / "datasets" / "benchmark_requests.json"
)
_DEFAULT_REPORTS = Path(__file__).resolve().parent / "reports"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evaluation.run_evaluation",
        description="Run BriefReady AI quality evaluation against benchmark cases.",
    )
    parser.add_argument(
        "--mode",
        choices=["live", "mock"],
        default=None,
        help="Evaluation mode: 'live' uses the configured Gemini model (default); 'mock' runs an offline dry-run.",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=_DEFAULT_DATASET,
        help="Path to benchmark JSON dataset.",
    )
    parser.add_argument(
        "--category",
        type=str,
        default=None,
        help="Optional benchmark category filter.",
    )
    parser.add_argument(
        "--test-id",
        type=str,
        default=None,
        help="Optional single test_id filter.",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume a prior live evaluation from checkpoint/latest live report, skipping already successful cases.",
    )
    parser.add_argument(
        "--resume-file",
        type=Path,
        default=None,
        help="Explicit live checkpoint or live report JSON file to resume from.",
    )
    parser.add_argument(
        "--request-interval",
        type=float,
        default=None,
        help="Delay in seconds between live Gemini requests (defaults to EVALUATION_REQUEST_INTERVAL_SECONDS).",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=None,
        help="Maximum retries on HTTP 429 / RESOURCE_EXHAUSTED errors (defaults to EVALUATION_MAX_RETRIES).",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Deprecated alias for '--mode mock'. Cannot be combined with '--mode live'.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=_DEFAULT_REPORTS,
        help="Directory to write JSON and Markdown evaluation reports.",
    )
    args = parser.parse_args(argv)

    if args.mode == "live" and args.mock:
        parser.error("Cannot combine '--mode live' with '--mock'.")
    if args.mode is None:
        args.mode = "mock" if args.mock else "live"
    if args.mode == "mock" and (args.resume or args.resume_file is not None):
        parser.error("'--resume' cannot be used in mock mode.")

    return args


def _print_progress(
    index: int,
    total: int,
    case: BenchmarkCase,
    result: CaseEvaluationResult | None,
) -> None:
    if result is None:
        print(
            f"Case {index}/{total} [{case.test_id}] ({case.category})...",
            end=" ",
            flush=True,
        )
        return

    if result.reused_from_prior_run:
        print("REUSED (prior live run)", flush=True)
        return

    latency = f"{result.latency_ms:.1f} ms" if result.latency_ms is not None else "n/a"
    retry_note = f", retries={result.retry_count}" if result.retry_count > 0 else ""
    if result.success:
        if result.expected_error_verified:
            print(f"OK (expected rejection verified, {latency}{retry_note})", flush=True)
        elif result.metrics is not None:
            print(
                f"OK (F1={result.metrics.extraction.f1:.2f}, "
                f"grounding={result.metrics.evidence.grounding_accuracy:.2f}, {latency}{retry_note})",
                flush=True,
            )
        else:
            print(f"OK ({latency}{retry_note})", flush=True)
    else:
        print(
            f"FAILED ({result.error_type}: {result.error_message}, {latency}{retry_note})",
            flush=True,
        )


def _print_summary(
    report: EvaluationReport,
    json_path: Path,
    md_path: Path,
) -> None:
    dm = report.deterministic_metrics
    status = (
        f"PROVISIONAL ({report.provisional_reason})"
        if report.metrics_provisional
        else "COMPLETE"
    )
    print("\n--- Evaluation Summary ---", flush=True)
    print(f"Mode:                  {report.evaluation_mode}", flush=True)
    print(f"Status:                {status}", flush=True)
    print(f"Model:                 {report.model_name}", flush=True)
    print(
        f"Cases:                 {report.successful_evaluations}/{report.total_test_cases} succeeded "
        f"(scored: {report.scored_evaluations}, expected rejections: {report.expected_rejections}, "
        f"failed: {report.failed_evaluations})",
        flush=True,
    )
    print(
        f"Fresh / Reused:        {report.fresh_evaluations} fresh, {report.reused_evaluations} reused",
        flush=True,
    )
    print(
        f"Retries:               {report.retried_cases_count} case(s), {report.total_retry_attempts} attempt(s)",
        flush=True,
    )
    print(
        f"Extraction P / R / F1: {dm.extraction_precision:.4f} / "
        f"{dm.extraction_recall:.4f} / {dm.extraction_f1:.4f}",
        flush=True,
    )
    print(
        f"Classification Status: {dm.classification_status_accuracy if dm.classification_status_accuracy is not None else 'N/A'}",
        flush=True,
    )
    print(f"Missing-Info F1:       {dm.missing_info_f1:.4f}", flush=True)
    print(
        f"Evidence Grounding:    {dm.evidence_grounding_accuracy:.4f} "
        f"(quote validity: {dm.evidence_quote_validity_rate:.4f})",
        flush=True,
    )
    print(f"Hallucination Rate:    {dm.hallucination_rate:.4f}", flush=True)
    print(
        f"Latency Avg / P95:     {report.latency_ms.avg_ms} ms / {report.latency_ms.p95_ms} ms",
        flush=True,
    )
    print(
        f"Total Tokens:          {report.token_usage.total_tokens if report.token_usage.total_tokens is not None else 'N/A'}",
        flush=True,
    )
    print(
        f"Manual Review Cases:   {report.manual_review_metrics.cases_requiring_manual_review}",
        flush=True,
    )
    print(f"JSON Report:           {json_path}", flush=True)
    print(f"Markdown Report:       {md_path}", flush=True)


def main(
    argv: list[str] | None = None,
    gemini_client: Any = None,
) -> int:
    try:
        args = parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2

    is_mock = args.mode == "mock"

    if not args.dataset.exists():
        print(
            f"Error: Benchmark dataset file not found: {args.dataset}",
            file=sys.stderr,
            flush=True,
        )
        return 1

    try:
        dataset = BenchmarkDataset.model_validate_json(
            args.dataset.read_text(encoding="utf-8")
        )
    except Exception as exc:
        print(
            f"Error: Failed to load or validate benchmark dataset '{args.dataset}': {exc}",
            file=sys.stderr,
            flush=True,
        )
        return 1

    matching_cases = dataset.cases
    if args.category:
        matching_cases = [c for c in matching_cases if c.category == args.category]
    if args.test_id:
        matching_cases = [c for c in matching_cases if c.test_id == args.test_id]

    if not matching_cases:
        print(
            f"Error: No benchmark cases matched filters (category={args.category!r}, test_id={args.test_id!r}).",
            file=sys.stderr,
            flush=True,
        )
        return 1

    checkpoint_path = args.output_dir / "live_checkpoint.json"
    prior_results: dict[str, CaseEvaluationResult] | None = None

    if not is_mock:
        try:
            settings.validate()
        except ValueError as exc:
            print(
                f"Configuration error: {exc} Set GEMINI_API_KEY and GEMINI_MODEL in .env or environment variables.",
                file=sys.stderr,
                flush=True,
            )
            return 1
        model_display = settings.GEMINI_MODEL or "unknown"

        if args.resume or args.resume_file is not None:
            resume_target = args.resume_file
            if resume_target is None:
                if checkpoint_path.exists():
                    resume_target = checkpoint_path
                else:
                    resume_target = args.output_dir / "latest_live_report.json"
            try:
                prior_results = load_compatible_checkpoint(
                    checkpoint_path=resume_target,
                    expected_model=model_display,
                    dataset=dataset,
                )
            except Exception as exc:
                print(
                    f"Resume error: {exc}",
                    file=sys.stderr,
                    flush=True,
                )
                return 1
    else:
        model_display = "mock-dry-run"

    interval_val = (
        0.0
        if is_mock
        else (
            settings.EVALUATION_REQUEST_INTERVAL_SECONDS
            if args.request_interval is None
            else max(0.0, args.request_interval)
        )
    )
    retries_val = (
        0
        if is_mock
        else (
            settings.EVALUATION_MAX_RETRIES
            if args.max_retries is None
            else max(0, args.max_retries)
        )
    )

    print(
        f"Starting BriefReady evaluation (mode={args.mode}, model={model_display}, "
        f"cases={len(matching_cases)}, interval={interval_val}s, max_retries={retries_val})",
        flush=True,
    )
    if prior_results:
        print(
            f"Resuming with {len(prior_results)} prior successful live result(s); failed/unrun cases will execute now.",
            flush=True,
        )
    if is_mock:
        print(
            "Warning: Mock mode enabled; results verify pipeline wiring only and do not measure live Gemini quality.",
            flush=True,
        )

    try:
        report = evaluate_dataset(
            dataset=dataset,
            category=args.category,
            test_id=args.test_id,
            mock=is_mock,
            gemini_client=gemini_client,
            progress_callback=_print_progress,
            request_interval_seconds=args.request_interval,
            max_retries=args.max_retries,
            checkpoint_path=None if is_mock else checkpoint_path,
            prior_results_by_id=prior_results,
        )
    except KeyboardInterrupt:
        print(
            "\nEvaluation interrupted by user (Ctrl+C). Completed cases remain saved in checkpoint.",
            file=sys.stderr,
            flush=True,
        )
        return 130
    except Exception as exc:
        print(
            f"Fatal evaluation error: {exc}",
            file=sys.stderr,
            flush=True,
        )
        return 1

    json_path, md_path = save_reports(report, args.output_dir)
    _print_summary(report, json_path, md_path)

    if report.successful_evaluations == 0 and report.total_test_cases > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
