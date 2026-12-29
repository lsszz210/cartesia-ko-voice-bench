"""Compare two benchmark reports (baseline vs candidate) and render the delta.

Useful after a model, voice or speed change: run the benchmark before and after
and pass both ``report.json`` files to ``ko-voice-bench compare``. The result
classifies every latency metric as ``better`` / ``worse`` / ``same`` using a
tolerance (2 % or 3 ms by default, whichever is larger), lists the sentences
that moved the most, and flags reports that are not comparable (mock vs live,
different model/voice/sample rate/speed).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from . import TOOL_NAME, __version__
from .chart import render_compare_chart

DEFAULT_TOLERANCE_PCT = 2.0
DEFAULT_TOLERANCE_MS = 3.0
DEFAULT_FORMATS = ("md", "json", "svg")

# (key, label, digits, lower_is_better)
_OVERALL_METRICS = (
    ("median_ttfb_ms", "TTFB median (ms)", 1, True),
    ("p95_ttfb_ms", "TTFB p95 (ms)", 1, True),
    ("mean_ttfb_ms", "TTFB mean (ms)", 1, True),
    ("median_total_ms", "Total request median (ms)", 1, True),
    ("median_rtf", "RTF median", 3, True),
    ("median_realtime_x", "Realtime speed median (×)", 2, False),
    ("audio_seconds_total", "Audio total (s)", 2, None),
)


class CompareError(ValueError):
    """Raised when a report file cannot be compared."""


def load_report(path: str | Path) -> dict[str, Any]:
    """Load and minimally validate a ``report.json`` produced by ``bench run``."""
    report_path = Path(path)
    try:
        raw_text = report_path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise CompareError(f"report not found: {report_path}") from exc
    except OSError as exc:
        raise CompareError(f"cannot read report {report_path}: {exc}") from exc
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise CompareError(f"report is not valid JSON: {report_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise CompareError(f"report root must be a JSON object: {report_path}")
    for key in ("summary", "results", "settings"):
        if key not in data or not isinstance(data[key], (dict, list)):
            raise CompareError(f"report is missing '{key}': {report_path}")
    if not isinstance(data["summary"], dict) or "overall" not in data["summary"]:
        raise CompareError(f"report summary has no 'overall' block: {report_path}")
    return data


def _overall_values(report: dict[str, Any]) -> dict[str, float | None]:
    overall = (report.get("summary") or {}).get("overall") or {}

    def _stat(block_name: str, field: str) -> float | None:
        block = overall.get(block_name) or {}
        value = block.get(field)
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None

    audio_total = overall.get("audio_seconds_total")
    return {
        "median_ttfb_ms": _stat("ttfb_ms", "median"),
        "p95_ttfb_ms": _stat("ttfb_ms", "p95"),
        "mean_ttfb_ms": _stat("ttfb_ms", "mean"),
        "median_total_ms": _stat("total_ms", "median"),
        "median_rtf": _stat("rtf", "median"),
        "median_realtime_x": _stat("realtime_x", "median"),
        "audio_seconds_total": float(audio_total)
        if isinstance(audio_total, (int, float)) and not isinstance(audio_total, bool)
        else None,
    }


def _classify(
    baseline: float | None,
    candidate: float | None,
    *,
    lower_is_better: bool | None,
    tolerance_ms: float,
    tolerance_pct: float,
    ms_unit: bool = True,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "baseline": None if baseline is None else round(baseline, 4),
        "candidate": None if candidate is None else round(candidate, 4),
        "delta": None,
        "pct_change": None,
        "direction": "n/a",
    }
    if baseline is None and candidate is None:
        return entry
    if baseline is None:
        entry["direction"] = "new"
        return entry
    if candidate is None:
        entry["direction"] = "removed"
        return entry
    delta = candidate - baseline
    entry["delta"] = round(delta, 4)
    entry["pct_change"] = round((delta / baseline) * 100.0, 2) if baseline != 0 else None
    if lower_is_better is None:
        entry["direction"] = "same" if delta == 0 else "changed"
        return entry
    relative = abs(baseline) * tolerance_pct / 100.0
    threshold = max(tolerance_ms, relative) if ms_unit else relative
    if abs(delta) <= threshold:
        entry["direction"] = "same"
    elif (delta < 0) == lower_is_better:
        entry["direction"] = "better"
    else:
        entry["direction"] = "worse"
    return entry


def _sentence_ttfb(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Median TTFB per sentence id (successful rows only)."""
    grouped: dict[str, list[float]] = {}
    categories: dict[str, str] = {}
    for row in report.get("results") or []:
        if not isinstance(row, dict) or row.get("status") != "ok":
            continue
        ttfb = row.get("ttfb_ms")
        sid = row.get("sentence_id")
        if not isinstance(sid, str) or not isinstance(ttfb, (int, float)):
            continue
        grouped.setdefault(sid, []).append(float(ttfb))
        categories.setdefault(sid, str(row.get("category", "")))
    result: dict[str, dict[str, Any]] = {}
    for sid, values in grouped.items():
        ordered = sorted(values)
        middle = len(ordered) // 2
        median = ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2.0
        result[sid] = {"median_ttfb_ms": median, "category": categories.get(sid, "")}
    return result


def _collect_warnings(baseline: dict[str, Any], candidate: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    base_sim, cand_sim = bool(baseline.get("simulated")), bool(candidate.get("simulated"))
    if base_sim != cand_sim:
        warnings.append(
            "baseline is {b} but candidate is {c} — mock and live reports are not comparable".format(
                b="offline-mock" if base_sim else "live",
                c="offline-mock" if cand_sim else "live",
            )
        )
    base_settings = baseline.get("settings") or {}
    cand_settings = candidate.get("settings") or {}
    for key in ("model_id", "voice_id", "language", "sample_rate", "speed"):
        base_value = base_settings.get(key)
        cand_value = cand_settings.get(key)
        if base_value != cand_value:
            warnings.append(f"settings.{key} differs: {base_value!r} vs {cand_value!r}")
    base_counts = baseline.get("counts") or {}
    cand_counts = candidate.get("counts") or {}
    if base_counts.get("sentences") != cand_counts.get("sentences"):
        warnings.append(
            "sentence count differs: {b} vs {c}".format(
                b=base_counts.get("sentences"), c=cand_counts.get("sentences")
            )
        )
    return warnings


def compare_reports(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    *,
    tolerance_ms: float = DEFAULT_TOLERANCE_MS,
    tolerance_pct: float = DEFAULT_TOLERANCE_PCT,
) -> dict[str, Any]:
    """Build a comparison dict from two decoded reports."""
    if tolerance_ms < 0:
        raise CompareError("tolerance_ms must be >= 0")
    if tolerance_pct < 0:
        raise CompareError("tolerance_pct must be >= 0")

    base_values = _overall_values(baseline)
    cand_values = _overall_values(candidate)
    overall: dict[str, Any] = {}
    for key, _label, _digits, lower_is_better in _OVERALL_METRICS:
        overall[key] = _classify(
            base_values[key],
            cand_values[key],
            lower_is_better=lower_is_better,
            tolerance_ms=tolerance_ms,
            tolerance_pct=tolerance_pct,
            ms_unit=key in ("median_ttfb_ms", "p95_ttfb_ms", "mean_ttfb_ms", "median_total_ms"),
        )

    base_categories = ((baseline.get("summary") or {}).get("by_category")) or {}
    cand_categories = ((candidate.get("summary") or {}).get("by_category")) or {}
    by_category: dict[str, Any] = {}
    for category in sorted(set(base_categories) | set(cand_categories)):
        base_block = base_categories.get(category) or {}
        cand_block = cand_categories.get(category) or {}
        base_med = (base_block.get("ttfb_ms") or {}).get("median")
        cand_med = (cand_block.get("ttfb_ms") or {}).get("median")
        base_rtf = (base_block.get("rtf") or {}).get("median")
        cand_rtf = (cand_block.get("rtf") or {}).get("median")
        entry = _classify(
            float(base_med) if isinstance(base_med, (int, float)) else None,
            float(cand_med) if isinstance(cand_med, (int, float)) else None,
            lower_is_better=True,
            tolerance_ms=tolerance_ms,
            tolerance_pct=tolerance_pct,
        )
        rtf_entry = _classify(
            float(base_rtf) if isinstance(base_rtf, (int, float)) else None,
            float(cand_rtf) if isinstance(cand_rtf, (int, float)) else None,
            lower_is_better=True,
            tolerance_ms=tolerance_ms,
            tolerance_pct=tolerance_pct,
            ms_unit=False,
        )
        by_category[category] = {
            "baseline_count": int(base_block.get("count", 0) or 0),
            "candidate_count": int(cand_block.get("count", 0) or 0),
            "baseline_median_ttfb_ms": entry["baseline"],
            "candidate_median_ttfb_ms": entry["candidate"],
            "delta_ms": entry["delta"],
            "pct_change": entry["pct_change"],
            "direction": entry["direction"],
            "rtf_delta": rtf_entry["delta"],
            "rtf_direction": rtf_entry["direction"],
            "candidate_grade": cand_block.get("ttfb_grade_median", "unknown"),
        }

    base_sentences = _sentence_ttfb(baseline)
    cand_sentences = _sentence_ttfb(candidate)
    shared = sorted(set(base_sentences) & set(cand_sentences))
    sentences: list[dict[str, Any]] = []
    for sid in shared:
        base_med = base_sentences[sid]["median_ttfb_ms"]
        cand_med = cand_sentences[sid]["median_ttfb_ms"]
        entry = _classify(
            base_med,
            cand_med,
            lower_is_better=True,
            tolerance_ms=tolerance_ms,
            tolerance_pct=tolerance_pct,
        )
        sentences.append(
            {
                "sentence_id": sid,
                "category": cand_sentences[sid]["category"] or base_sentences[sid]["category"],
                "baseline_median_ttfb_ms": entry["baseline"],
                "candidate_median_ttfb_ms": entry["candidate"],
                "delta_ms": entry["delta"],
                "pct_change": entry["pct_change"],
                "direction": entry["direction"],
            }
        )
    sentences.sort(key=lambda row: (-abs(row["delta_ms"] or 0.0), row["sentence_id"]))

    overall_ttfb = overall["median_ttfb_ms"]
    verdict_map = {"better": "improved", "worse": "regressed", "same": "unchanged"}
    warnings = _collect_warnings(baseline, candidate)
    verdict = verdict_map.get(overall_ttfb["direction"], "inconclusive")
    if any("not comparable" in warning for warning in warnings):
        verdict = "not-comparable"

    better = sum(1 for row in sentences if row["direction"] == "better")
    worse = sum(1 for row in sentences if row["direction"] == "worse")
    same = sum(1 for row in sentences if row["direction"] == "same")

    def _meta(report: dict[str, Any]) -> dict[str, Any]:
        settings = report.get("settings") or {}
        return {
            "label": report.get("label", ""),
            "mode": report.get("mode", "unknown"),
            "simulated": bool(report.get("simulated")),
            "generated_at": report.get("generated_at", ""),
            "model_id": settings.get("model_id", ""),
            "voice_id": settings.get("voice_id", ""),
            "sample_rate": settings.get("sample_rate"),
            "speed": settings.get("speed"),
            "measured": (report.get("counts") or {}).get("measured"),
            "version": report.get("version", ""),
        }

    return {
        "tool": TOOL_NAME,
        "version": __version__,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "verdict": verdict,
        "tolerance_ms": tolerance_ms,
        "tolerance_pct": tolerance_pct,
        "baseline": _meta(baseline),
        "candidate": _meta(candidate),
        "overall": overall,
        "by_category": by_category,
        "sentences": sentences,
        "sentence_counts": {
            "shared": len(shared),
            "added": sorted(set(cand_sentences) - set(base_sentences)),
            "removed": sorted(set(base_sentences) - set(cand_sentences)),
            "better": better,
            "worse": worse,
            "same": same,
        },
        "warnings": warnings,
    }


def _fmt(value: Any, digits: int = 1) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:,.{digits}f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def _signed(value: Any, digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{float(value):+,.{digits}f}"


def _escape_cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def render_compare_markdown(result: dict[str, Any]) -> str:
    """Render a comparison dict as a Markdown report."""
    base = result.get("baseline", {})
    cand = result.get("candidate", {})
    lines: list[str] = []
    lines.append("# Benchmark comparison — Cartesia Sonic (baseline vs candidate)")
    lines.append("")
    if base.get("simulated") or cand.get("simulated"):
        lines.append(
            "> **OFFLINE MOCK DATA INCLUDED — synthetic audio with simulated timings.** "
            "Numbers that include a mock run are **not** measurements of the Cartesia API."
        )
        lines.append("")
    lines.append(f"**Verdict: `{result.get('verdict', 'unknown')}`** — median TTFB tolerance "
                 f"±{_fmt(result.get('tolerance_ms'), 1)} ms or ±{_fmt(result.get('tolerance_pct'), 1)}%.")
    lines.append("")

    lines.append("| Field | Baseline | Candidate |")
    lines.append("| --- | --- | --- |")
    lines.append(f"| Label | {_escape_cell(base.get('label') or '—')} | {_escape_cell(cand.get('label') or '—')} |")
    lines.append(f"| Mode | `{base.get('mode', '—')}` | `{cand.get('mode', '—')}` |")
    lines.append(f"| Generated (UTC) | {base.get('generated_at') or '—'} | {cand.get('generated_at') or '—'} |")
    lines.append(f"| Model | `{base.get('model_id') or '—'}` | `{cand.get('model_id') or '—'}` |")
    lines.append(f"| Voice | `{base.get('voice_id') or '—'}` | `{cand.get('voice_id') or '—'}` |")
    lines.append(f"| Sample rate (Hz) | {base.get('sample_rate')} | {cand.get('sample_rate')} |")
    lines.append(f"| Speed | {base.get('speed')} | {cand.get('speed')} |")
    lines.append(f"| Measurements | {base.get('measured')} | {cand.get('measured')} |")
    lines.append("")

    for warning in result.get("warnings", []):
        lines.append(f"- ⚠ {warning}")
    if result.get("warnings"):
        lines.append("")

    lines.append("## Overall")
    lines.append("")
    lines.append("| Metric | Baseline | Candidate | Δ | Δ% | Direction |")
    lines.append("| --- | ---: | ---: | ---: | ---: | --- |")
    for key, label, digits, _lower in _OVERALL_METRICS:
        entry = (result.get("overall") or {}).get(key) or {}
        lines.append(
            "| {label} | {b} | {c} | {d} | {p} | {direction} |".format(
                label=label,
                b=_fmt(entry.get("baseline"), digits),
                c=_fmt(entry.get("candidate"), digits),
                d=_signed(entry.get("delta"), digits),
                p="—" if entry.get("pct_change") is None else f"{entry['pct_change']:+.2f}%",
                direction=entry.get("direction", "n/a"),
            )
        )
    lines.append("")

    by_category = result.get("by_category") or {}
    if by_category:
        lines.append("## By category")
        lines.append("")
        lines.append("| Category | n (base → cand) | Baseline median TTFB (ms) | Candidate median TTFB (ms) | Δ (ms) | Δ% | Direction | Candidate grade |")
        lines.append("| --- | --- | ---: | ---: | ---: | ---: | --- | --- |")
        for category, block in by_category.items():
            lines.append(
                "| {cat} | {bn} → {cn} | {b} | {c} | {d} | {p} | {direction} | {grade} |".format(
                    cat=_escape_cell(category),
                    bn=block.get("baseline_count", 0),
                    cn=block.get("candidate_count", 0),
                    b=_fmt(block.get("baseline_median_ttfb_ms"), 1),
                    c=_fmt(block.get("candidate_median_ttfb_ms"), 1),
                    d=_signed(block.get("delta_ms"), 1),
                    p="—" if block.get("pct_change") is None else f"{block['pct_change']:+.2f}%",
                    direction=block.get("direction", "n/a"),
                    grade=block.get("candidate_grade", "unknown"),
                )
            )
        lines.append("")

    sentences = result.get("sentences") or []
    counts = result.get("sentence_counts") or {}
    if sentences:
        lines.append("## Largest per-sentence changes")
        lines.append("")
        lines.append(
            f"Shared sentences: {counts.get('shared', len(sentences))} · better {counts.get('better', 0)} · "
            f"worse {counts.get('worse', 0)} · within tolerance {counts.get('same', 0)}"
        )
        lines.append("")
        top = sentences[:12]
        lines.append("<details><summary>Show top {n} changes</summary>".format(n=len(top)))
        lines.append("")
        lines.append("| Sentence | Category | Baseline (ms) | Candidate (ms) | Δ (ms) | Δ% | Direction |")
        lines.append("| --- | --- | ---: | ---: | ---: | ---: | --- |")
        for row in top:
            lines.append(
                "| `{sid}` | {cat} | {b} | {c} | {d} | {p} | {direction} |".format(
                    sid=row.get("sentence_id", "?"),
                    cat=_escape_cell(row.get("category", "")),
                    b=_fmt(row.get("baseline_median_ttfb_ms"), 1),
                    c=_fmt(row.get("candidate_median_ttfb_ms"), 1),
                    d=_signed(row.get("delta_ms"), 1),
                    p="—" if row.get("pct_change") is None else f"{row['pct_change']:+.2f}%",
                    direction=row.get("direction", "n/a"),
                )
            )
        lines.append("")
        lines.append("</details>")
        lines.append("")
    added = counts.get("added") or []
    removed = counts.get("removed") or []
    if added or removed:
        lines.append("## Sentences only in one report")
        lines.append("")
        if added:
            lines.append("- Added in candidate: " + ", ".join(f"`{sid}`" for sid in added))
        if removed:
            lines.append("- Removed (not in candidate): " + ", ".join(f"`{sid}`" for sid in removed))
        lines.append("")

    lines.append("## Method")
    lines.append("")
    lines.append(
        "- A metric is **same** when |Δ| ≤ max(tolerance_ms, |baseline| × tolerance_pct ÷ 100); "
        "for non-millisecond ratios (RTF, realtime speed) only the relative tolerance applies. "
        "Otherwise **better** when the change moves in the preferred direction (lower is better, "
        "except realtime speed where higher is better)."
    )
    lines.append("- Per-sentence values are medians over successful measurements (`status == ok`).")
    lines.append("- The verdict follows the overall median TTFB direction; it becomes `not-comparable` "
                 "when a mock run is compared with a live run.")
    lines.append("")
    return "\n".join(lines)


def write_compare(
    result: dict[str, Any],
    out_dir: str | Path,
    *,
    formats: Iterable[str] = DEFAULT_FORMATS,
) -> dict[str, str]:
    """Write ``compare.md`` / ``compare.json`` / ``compare.svg`` into ``out_dir``."""
    requested = [fmt.strip().lower() for fmt in formats if fmt.strip()]
    if not requested:
        raise CompareError("at least one output format is required")
    unknown = sorted(set(requested) - {"md", "json", "svg"})
    if unknown:
        raise CompareError(f"unknown output format(s): {', '.join(unknown)} (allowed: md, json, svg)")
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    written: dict[str, str] = {}
    if "md" in requested:
        path = out_path / "compare.md"
        path.write_text(render_compare_markdown(result), encoding="utf-8")
        written["md"] = str(path)
    if "json" in requested:
        path = out_path / "compare.json"
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written["json"] = str(path)
    if "svg" in requested:
        path = out_path / "compare.svg"
        path.write_text(render_compare_chart(result), encoding="utf-8")
        written["svg"] = str(path)
    return written
