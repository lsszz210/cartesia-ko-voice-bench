"""Command line interface: ``python -m bench {run,list,validate}``."""

from __future__ import annotations

import argparse
import os
import sys
from typing import Sequence

from . import __version__
from .client import (
    DEFAULT_API_URL,
    DEFAULT_CARTESIA_VERSION,
    DEFAULT_MODEL_ID,
    CartesiaError,
)
from .compare import (
    DEFAULT_TOLERANCE_MS,
    DEFAULT_TOLERANCE_PCT,
    compare_reports,
    load_report,
    write_compare,
)
from .corpus import CorpusError, category_counts, filter_sentences, load_dataset
from .report import SUPPORTED_FORMATS, write_reports
from .runner import RunConfig, build_client, run_benchmark


def _split_csv(values: Sequence[str]) -> list[str]:
    result: list[str] = []
    for value in values:
        result.extend(part.strip() for part in value.split(",") if part.strip())
    return result


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ko-voice-bench",
        description=(
            "Korean TTS latency & pronunciation benchmark for Cartesia Sonic "
            "(offline mock mode needs no API key)."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Run the benchmark (offline mock or live Cartesia API)")
    run.add_argument("--mode", choices=("offline", "live"), default="offline")
    run.add_argument("--dataset", default=None, help="Path to a dataset JSON (default: bundled Korean set)")
    run.add_argument("--out-dir", default="reports/latest", help="Directory for report.md / report.json")
    run.add_argument("--voice", default=os.environ.get("CARTESIA_VOICE_ID", ""), help="Cartesia voice id")
    run.add_argument("--model", default=os.environ.get("CARTESIA_MODEL_ID", DEFAULT_MODEL_ID))
    run.add_argument("--language", default="ko")
    run.add_argument(
        "--cartesia-version", default=os.environ.get("CARTESIA_VERSION", DEFAULT_CARTESIA_VERSION)
    )
    run.add_argument("--api-url", default=os.environ.get("CARTESIA_API_URL", DEFAULT_API_URL))
    run.add_argument("--api-key-env", default="CARTESIA_API_KEY", help="Environment variable holding the API key")
    run.add_argument("--sample-rate", type=int, default=44100)
    run.add_argument("--repeats", type=int, default=1)
    run.add_argument("--warmup", type=int, default=0)
    run.add_argument("--speed", type=float, default=1.0)
    run.add_argument("--timeout", type=float, default=60.0)
    run.add_argument("--category", action="append", default=[], help="Filter category (repeatable or comma-separated)")
    run.add_argument("--sentence", action="append", default=[], help="Filter sentence id (repeatable)")
    run.add_argument("--limit", type=int, default=None)
    run.add_argument("--label", default="", help="Optional label stored in the report")
    run.add_argument(
        "--formats",
        default="md,json",
        help="Comma-separated report formats: md,json,svg (svg = per-category TTFB bar chart)",
    )
    run.add_argument("--quiet", action="store_true", help="Do not print per-sentence progress to stderr")

    list_cmd = sub.add_parser("list", help="List the benchmark sentences")
    list_cmd.add_argument("--dataset", default=None)
    list_cmd.add_argument("--category", action="append", default=[])

    validate_cmd = sub.add_parser("validate", help="Validate a dataset file")
    validate_cmd.add_argument("--dataset", default=None)

    compare_cmd = sub.add_parser(
        "compare", help="Compare a baseline report.json with a candidate report.json"
    )
    compare_cmd.add_argument("--baseline", required=True, help="Path to the baseline report.json")
    compare_cmd.add_argument("--candidate", required=True, help="Path to the candidate report.json")
    compare_cmd.add_argument("--out-dir", default="reports/compare", help="Directory for compare.md / .json / .svg")
    compare_cmd.add_argument("--formats", default="md,json,svg", help="Comma-separated: md,json,svg")
    compare_cmd.add_argument("--tolerance-ms", type=float, default=DEFAULT_TOLERANCE_MS)
    compare_cmd.add_argument("--tolerance-pct", type=float, default=DEFAULT_TOLERANCE_PCT)
    compare_cmd.add_argument("--quiet", action="store_true", help="Do not print the delta summary")

    return parser


def _cmd_run(args: argparse.Namespace) -> int:
    api_key = os.environ.get(args.api_key_env, "") if args.mode == "live" else ""
    cfg = RunConfig(
        mode=args.mode,
        dataset_path=args.dataset,
        categories=_split_csv(args.category),
        sentence_ids=_split_csv(args.sentence),
        limit=args.limit,
        repeats=args.repeats,
        warmup=args.warmup,
        speed=args.speed,
        sample_rate=args.sample_rate,
        label=args.label,
        voice_id=args.voice,
        model_id=args.model,
        language=args.language,
        cartesia_version=args.cartesia_version,
        api_url=args.api_url,
        timeout_seconds=args.timeout,
    )
    cfg.validate()
    formats = _split_csv([args.formats])
    if not formats:
        raise ValueError("at least one output format is required (--formats md,json)")
    unknown_formats = sorted(set(formats) - set(SUPPORTED_FORMATS))
    if unknown_formats:
        raise ValueError(
            f"unknown output format(s): {', '.join(unknown_formats)} (allowed: {', '.join(SUPPORTED_FORMATS)})"
        )
    client = build_client(cfg, api_key=api_key)  # validates live credentials before any request

    progress = None
    if not args.quiet:
        def progress(message: str) -> None:
            print(message, file=sys.stderr)

    report = run_benchmark(cfg, api_key=api_key, client=client, progress=progress)
    written = write_reports(report, args.out_dir, formats=formats)

    overall = report["summary"]["overall"]
    counts = report["counts"]
    print(f"mode: {report['mode']}  measured: {counts['measured']}/{counts['planned_measurements']}  errors: {counts['errors']}")
    print(
        "median ttfb: {ttfb} ms  |  median rtf: {rtf}  |  median grade: {grade}".format(
            ttfb=overall["ttfb_ms"]["median"] if overall["ttfb_ms"]["median"] is not None else "n/a",
            rtf=overall["rtf"]["median"] if overall["rtf"]["median"] is not None else "n/a",
            grade=overall["ttfb_grade_median"],
        )
    )
    if report["simulated"]:
        print("NOTE: offline mock run — synthetic audio and simulated timings (not an API measurement).")
    for fmt, path in written.items():
        print(f"{fmt}: {path}")
    return 0 if counts["measured"] > 0 else 1


def _cmd_list(args: argparse.Namespace) -> int:
    sentences = filter_sentences(load_dataset(args.dataset), categories=_split_csv(args.category))
    print(f"{'id':<12} {'category':<11} {'chars':>5}  text")
    for sentence in sentences:
        print(f"{sentence.id:<12} {sentence.category:<11} {len(sentence.text):>5}  {sentence.text}")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    sentences = load_dataset(args.dataset)
    counts = category_counts(sentences)
    print(f"OK: {len(sentences)} sentences across {sum(1 for v in counts.values() if v)} categories")
    for category, count in counts.items():
        print(f"  {category}: {count}")
    return 0


def _cmd_compare(args: argparse.Namespace) -> int:
    baseline = load_report(args.baseline)
    candidate = load_report(args.candidate)
    result = compare_reports(
        baseline,
        candidate,
        tolerance_ms=args.tolerance_ms,
        tolerance_pct=args.tolerance_pct,
    )
    formats = _split_csv([args.formats])
    if not formats:
        raise ValueError("at least one output format is required (--formats md,json,svg)")
    written = write_compare(result, args.out_dir, formats=formats)
    if not args.quiet:
        ttfb = result["overall"]["median_ttfb_ms"]
        print(f"verdict: {result['verdict']}")
        print(
            "median ttfb: {b} ms -> {c} ms ({d} ms)  direction={direction}".format(
                b=ttfb["baseline"] if ttfb["baseline"] is not None else "n/a",
                c=ttfb["candidate"] if ttfb["candidate"] is not None else "n/a",
                d=f"{ttfb['delta']:+.1f}" if ttfb["delta"] is not None else "n/a",
                direction=ttfb["direction"],
            )
        )
        for warning in result["warnings"]:
            print(f"warning: {warning}")
        for fmt, path in written.items():
            print(f"{fmt}: {path}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            return _cmd_run(args)
        if args.command == "list":
            return _cmd_list(args)
        if args.command == "validate":
            return _cmd_validate(args)
        if args.command == "compare":
            return _cmd_compare(args)
    except (CorpusError, CartesiaError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    parser.error("unknown command")
    return 2
