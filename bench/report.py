"""Render a benchmark report as Markdown and JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from .chart import render_category_chart

DEFAULT_FORMATS = ("md", "json")
SUPPORTED_FORMATS = ("md", "json", "svg")


def _fmt(value: Any, digits: int = 1) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:,.{digits}f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def _summary_rows(block: dict[str, Any]) -> list[str]:
    rows = [
        ("TTFB (ms)", block.get("ttfb_ms", {}), 1),
        ("Total request (ms)", block.get("total_ms", {}), 1),
        ("Audio duration (s)", block.get("audio_seconds", {}), 2),
        ("RTF (synthesis ÷ audio)", block.get("rtf", {}), 3),
        ("Realtime speed (audio ÷ synthesis, ×)", block.get("realtime_x", {}), 2),
    ]
    lines = ["| Metric | Mean | Median | p95 | Min | Max |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for label, stats, digits in rows:
        lines.append(
            "| {label} | {mean} | {median} | {p95} | {min} | {max} |".format(
                label=label,
                mean=_fmt(stats.get("mean"), digits),
                median=_fmt(stats.get("median"), digits),
                p95=_fmt(stats.get("p95"), digits),
                min=_fmt(stats.get("min"), digits),
                max=_fmt(stats.get("max"), digits),
            )
        )
    return lines


def _escape_cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def render_markdown(report: dict[str, Any]) -> str:
    """Return the Markdown rendering of a report produced by :func:`bench.runner.run_benchmark`."""
    settings = report.get("settings", {})
    counts = report.get("counts", {})
    summary = report.get("summary", {})
    overall = summary.get("overall", {})
    simulated = bool(report.get("simulated"))

    lines: list[str] = []
    title_model = settings.get("model_id", "unknown")
    lines.append(f"# Korean TTS benchmark report — Cartesia Sonic (`{title_model}`)")
    lines.append("")
    if simulated:
        lines.append(
            "> **OFFLINE MOCK RUN — synthetic audio with simulated timings.** "
            "These numbers are **not** a measurement of the Cartesia API. "
            "Run with `--mode live` and `CARTESIA_API_KEY` to measure the real service."
        )
        lines.append("")

    lines.append("| Field | Value |")
    lines.append("| --- | --- |")
    meta_rows = [
        ("Mode", f"`{report.get('mode', 'unknown')}`"),
        ("Generated (UTC)", report.get("generated_at", "—")),
        ("Label", report.get("label") or "—"),
        ("Model", f"`{settings.get('model_id', '—')}`"),
        ("Voice", f"`{settings.get('voice_id', '—')}`"),
        ("Language", settings.get("language", "ko")),
        ("Sample rate (Hz)", settings.get("sample_rate", "—")),
        ("Speed", settings.get("speed", "—")),
        ("Repeats / warm-up", f"{settings.get('repeats', 1)} / {settings.get('warmup', 0)}"),
        ("Sentences measured", f"{counts.get('measured', 0)} / {counts.get('planned_measurements', 0)}"),
        ("Errors", counts.get("errors", 0)),
        ("Tool", f"{report.get('tool', 'cartesia-ko-voice-bench')} {report.get('version', '')}".strip()),
    ]
    for key, value in meta_rows:
        lines.append(f"| {key} | {_escape_cell(value)} |")
    lines.append("")

    lines.append("## Overall")
    lines.append("")
    lines.extend(_summary_rows(overall))
    lines.append("")
    grade = overall.get("ttfb_grade_median", "unknown")
    lines.append(
        f"Median TTFB grade: **{grade}** — heuristic: ≤300 ms green, ≤600 ms amber, "
        ">600 ms red (this project's conversational budget, not a Cartesia SLA)."
    )
    lines.append("")

    by_category = summary.get("by_category", {})
    if by_category:
        lines.append("## By category")
        lines.append("")
        lines.append(
            "| Category | n | TTFB median (ms) | TTFB p95 (ms) | RTF median | Audio total (s) | Median grade |"
        )
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | --- |")
        for category, block in by_category.items():
            lines.append(
                "| {cat} | {n} | {ttfb_med} | {ttfb_p95} | {rtf} | {audio} | {grade} |".format(
                    cat=_escape_cell(category),
                    n=block.get("count", 0),
                    ttfb_med=_fmt(block.get("ttfb_ms", {}).get("median"), 1),
                    ttfb_p95=_fmt(block.get("ttfb_ms", {}).get("p95"), 1),
                    rtf=_fmt(block.get("rtf", {}).get("median"), 3),
                    audio=_fmt(block.get("audio_seconds_total"), 2),
                    grade=block.get("ttfb_grade_median", "unknown"),
                )
            )
        lines.append("")

    results = report.get("results", [])
    ok_results = [row for row in results if row.get("status") == "ok"]
    if ok_results:
        lines.append("## Per sentence")
        lines.append("")
        lines.append(f"<details><summary>Show {len(ok_results)} measurements</summary>")
        lines.append("")
        lines.append(
            "| Sentence | Category | Focus | Rep | TTFB (ms) | Total (ms) | Audio (s) | RTF | Grade |"
        )
        lines.append("| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |")
        for row in ok_results:
            lines.append(
                "| `{sid}` | {cat} | {focus} | {rep} | {ttfb} | {total} | {audio} | {rtf} | {grade} |".format(
                    sid=row.get("sentence_id", "?"),
                    cat=_escape_cell(row.get("category", "")),
                    focus=_escape_cell(row.get("focus", "")),
                    rep=row.get("rep", 1),
                    ttfb=_fmt(row.get("ttfb_ms"), 1),
                    total=_fmt(row.get("total_ms"), 1),
                    audio=_fmt(row.get("audio_seconds"), 2),
                    rtf=_fmt(row.get("rtf"), 3),
                    grade=row.get("ttfb_grade", "unknown"),
                )
            )
        lines.append("")
        lines.append("</details>")
        lines.append("")

    error_rows = [row for row in results if row.get("status") != "ok"]
    if error_rows:
        lines.append("## Errors")
        lines.append("")
        lines.append("| Sentence | Rep | Error (redacted) |")
        lines.append("| --- | ---: | --- |")
        for row in error_rows:
            lines.append(
                f"| `{row.get('sentence_id', '?')}` | {row.get('rep', 1)} | "
                f"{_escape_cell(row.get('error', 'unknown error'))} |"
            )
        lines.append("")

    lines.append("## Method")
    lines.append("")
    lines.append("- **TTFB** — time from sending the HTTP request until the first audio byte has been read.")
    lines.append(
        "- **Total request** — time until the complete audio response has been read "
        "(includes network transfer)."
    )
    lines.append(
        "- **RTF** — total request time ÷ audio duration. Lower is better; below 1.0 is faster than real time."
    )
    lines.append(
        "- **Realtime speed** — audio duration ÷ total request time (the inverse of RTF, expressed as ×)."
    )
    lines.append("- Percentiles use linear interpolation; per-category summaries cover successful calls only.")
    lines.append(
        "- Audio duration is read from the WAV header; non-WAV containers report RTF as n/a. "
        "See `docs/methodology.md` for the full procedure."
    )
    lines.append("")
    return "\n".join(lines)


def write_reports(
    report: dict[str, Any],
    out_dir: str | Path,
    *,
    formats: Iterable[str] = DEFAULT_FORMATS,
) -> dict[str, str]:
    """Write ``report.md`` / ``report.json`` / ``report.svg`` into ``out_dir`` and return their paths."""
    requested = [fmt.strip().lower() for fmt in formats if fmt.strip()]
    if not requested:
        raise ValueError("at least one output format is required")
    unknown = set(requested) - set(SUPPORTED_FORMATS)
    if unknown:
        raise ValueError(
            f"unknown output format(s): {', '.join(sorted(unknown))} "
            f"(allowed: {', '.join(SUPPORTED_FORMATS)})"
        )
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    written: dict[str, str] = {}
    if "md" in requested:
        md_path = out_path / "report.md"
        md_path.write_text(render_markdown(report), encoding="utf-8")
        written["md"] = str(md_path)
    if "json" in requested:
        json_path = out_path / "report.json"
        json_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        written["json"] = str(json_path)
    if "svg" in requested:
        svg_path = out_path / "report.svg"
        svg_path.write_text(render_category_chart(report), encoding="utf-8")
        written["svg"] = str(svg_path)
    return written
