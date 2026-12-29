"""Dependency-free SVG charts for benchmark reports and report comparisons.

The charts are plain SVG strings built with the standard library so the project
keeps its zero-runtime-dependency promise. Every label is XML-escaped, and
offline mock runs carry a visible "OFFLINE MOCK" subtitle so a chart can never
be mistaken for a measurement of the Cartesia API.
"""

from __future__ import annotations

from typing import Any
from xml.sax.saxutils import escape

CHART_WIDTH = 760
LABEL_WIDTH = 170
BAR_WIDTH = 420
ROW_HEIGHT = 38
TOP = 92

GRADE_FILL = {
    "green": "#2e7d32",
    "amber": "#e0a100",
    "red": "#c62828",
    "unknown": "#78909c",
}
VERDICT_FILL = {
    "better": "#2e7d32",
    "improved": "#2e7d32",
    "worse": "#c62828",
    "regressed": "#c62828",
    "same": "#607d8b",
    "unchanged": "#607d8b",
}
BASELINE_FILL = "#90a4ae"


def _xml(text: Any) -> str:
    return escape(str(text), {'"': "&quot;", "'": "&apos;"})


def _num(value: Any, digits: int = 1) -> str:
    if value is None:
        return "n/a"
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def _open_svg(height: int, title: str) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CHART_WIDTH}" height="{height}" '
        f'viewBox="0 0 {CHART_WIDTH} {height}" role="img" aria-label="{_xml(title)}">',
        f"  <title>{_xml(title)}</title>",
        f'  <rect x="0" y="0" width="{CHART_WIDTH}" height="{height}" fill="#ffffff"/>',
        f'  <text x="20" y="30" font-family="Helvetica, Arial, sans-serif" font-size="17" '
        f'font-weight="bold" fill="#1a202c">{_xml(title)}</text>',
    ]


def _subtitle(lines: list[str], y: int, text: str, *, fill: str = "#4a5568") -> int:
    lines.append(
        f'  <text x="20" y="{y}" font-family="Helvetica, Arial, sans-serif" font-size="12" '
        f'fill="{fill}">{_xml(text)}</text>'
    )
    return y + 18


def _bar(x: float, y: float, width: float, height: float, fill: str) -> str:
    width = max(0.0, width)
    return (
        f'  <rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}" '
        f'rx="3" fill="{fill}"/>'
    )


def render_category_chart(report: dict[str, Any]) -> str:
    """Horizontal bar chart of median TTFB for the overall run and each category."""
    settings = report.get("settings", {}) or {}
    summary = report.get("summary", {}) or {}
    overall = summary.get("overall", {}) or {}
    by_category = summary.get("by_category", {}) or {}
    simulated = bool(report.get("simulated"))

    rows: list[tuple[str, int, float | None, str]] = [
        (
            "Overall",
            int(overall.get("count", 0) or 0),
            (overall.get("ttfb_ms") or {}).get("median"),
            overall.get("ttfb_grade_median", "unknown"),
        )
    ]
    for category, block in by_category.items():
        rows.append(
            (
                category,
                int(block.get("count", 0) or 0),
                (block.get("ttfb_ms") or {}).get("median"),
                block.get("ttfb_grade_median", "unknown"),
            )
        )

    model = settings.get("model_id", "unknown")
    title = f"Cartesia Sonic ({model}) — median TTFB by category (ms)"
    height = TOP + len(rows) * ROW_HEIGHT + 52
    lines = _open_svg(height, title)

    y = 52
    if simulated:
        y = _subtitle(lines, y, "OFFLINE MOCK — simulated timings, not a measurement of the Cartesia API.", fill="#b45309")
    else:
        y = _subtitle(
            lines,
            y,
            f"mode: {report.get('mode', 'unknown')} · generated: {report.get('generated_at', 'n/a')}",
        )
    y = _subtitle(lines, y, "TTFB grade heuristic: ≤300 ms green · ≤600 ms amber · >600 ms red (not a Cartesia SLA).")

    values = [row[2] for row in rows if row[2] is not None]
    scale_max = max(values) * 1.05 if values else 0.0
    if scale_max <= 0:
        scale_max = 300.0

    legend_y = TOP - 6
    lines.append(
        f'  <text x="{LABEL_WIDTH}" y="{legend_y}" font-family="Helvetica, Arial, sans-serif" '
        f'font-size="11" fill="#4a5568">0 ms</text>'
    )
    lines.append(
        f'  <text x="{LABEL_WIDTH + BAR_WIDTH}" y="{legend_y}" text-anchor="end" '
        f'font-family="Helvetica, Arial, sans-serif" font-size="11" fill="#4a5568">{_xml(_num(scale_max, 0))} ms</text>'
    )

    for index, (label, count, value, grade) in enumerate(rows):
        row_y = TOP + index * ROW_HEIGHT
        lines.append(
            f'  <text x="20" y="{row_y + 17}" font-family="Helvetica, Arial, sans-serif" font-size="13" '
            f'fill="#1a202c">{_xml(label)} (n={count})</text>'
        )
        lines.append(
            f'  <rect x="{LABEL_WIDTH}" y="{row_y + 3}" width="{BAR_WIDTH}" height="22" rx="3" fill="#edf2f7"/>'
        )
        if value is not None:
            width = min(BAR_WIDTH, max(2.0, (float(value) / scale_max) * BAR_WIDTH))
            lines.append(_bar(LABEL_WIDTH, row_y + 3, width, 22, GRADE_FILL.get(grade, GRADE_FILL["unknown"])))
            value_text = f"{_num(value)} ms · {grade}"
        else:
            value_text = "n/a"
        lines.append(
            f'  <text x="{LABEL_WIDTH + BAR_WIDTH + 10}" y="{row_y + 18}" '
            f'font-family="Helvetica, Arial, sans-serif" font-size="12" fill="#1a202c">{_xml(value_text)}</text>'
        )

    footer_y = TOP + len(rows) * ROW_HEIGHT + 28
    lines.append(
        f'  <text x="20" y="{footer_y}" font-family="Helvetica, Arial, sans-serif" font-size="11" '
        f'fill="#718096">Tool: {_xml(report.get("tool", "cartesia-ko-voice-bench"))} '
        f'{_xml(report.get("version", ""))} · lower TTFB is better</text>'
    )
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def render_compare_chart(result: dict[str, Any]) -> str:
    """Grouped bars: baseline vs candidate median TTFB for overall and each category."""
    overall = result.get("overall", {}) or {}
    by_category = result.get("by_category", {}) or {}
    baseline_meta = result.get("baseline", {}) or {}
    candidate_meta = result.get("candidate", {}) or {}

    ttfb = overall.get("median_ttfb_ms", {}) or {}
    rows: list[tuple[str, float | None, float | None, str]] = [
        (
            "Overall",
            ttfb.get("baseline"),
            ttfb.get("candidate"),
            ttfb.get("direction", "n/a"),
        )
    ]
    for category, block in by_category.items():
        rows.append(
            (
                category,
                block.get("baseline_median_ttfb_ms"),
                block.get("candidate_median_ttfb_ms"),
                block.get("direction", "n/a"),
            )
        )

    title = "Baseline vs candidate — median TTFB by category (ms)"
    row_height = 46
    height = TOP + len(rows) * row_height + 64
    lines = _open_svg(height, title)

    base_label = baseline_meta.get("label") or baseline_meta.get("mode") or "baseline"
    cand_label = candidate_meta.get("label") or candidate_meta.get("mode") or "candidate"
    _subtitle(lines, 52, f"Baseline: {base_label}   vs   Candidate: {cand_label}")
    _subtitle(
        lines,
        70,
        f"Verdict: {result.get('verdict', 'unknown')} · tolerance ±{_num(result.get('tolerance_ms', 0))} ms or "
        f"±{_num(result.get('tolerance_pct', 0))}%",
    )

    values = [v for _, b, c, _ in rows for v in (b, c) if v is not None]
    scale_max = max(values) * 1.05 if values else 300.0
    if scale_max <= 0:
        scale_max = 300.0

    for index, (label, base_val, cand_val, direction) in enumerate(rows):
        row_y = TOP + index * row_height
        lines.append(
            f'  <text x="20" y="{row_y + 24}" font-family="Helvetica, Arial, sans-serif" font-size="13" '
            f'fill="#1a202c">{_xml(label)}</text>'
        )
        lines.append(
            f'  <rect x="{LABEL_WIDTH}" y="{row_y + 4}" width="{BAR_WIDTH}" height="34" rx="3" fill="#f7fafc"/>'
        )
        if base_val is not None:
            w = min(BAR_WIDTH, max(2.0, (float(base_val) / scale_max) * BAR_WIDTH))
            lines.append(_bar(LABEL_WIDTH, row_y + 4, w, 14, BASELINE_FILL))
        if cand_val is not None:
            w = min(BAR_WIDTH, max(2.0, (float(cand_val) / scale_max) * BAR_WIDTH))
            lines.append(
                _bar(LABEL_WIDTH, row_y + 20, w, 14, VERDICT_FILL.get(direction, "#607d8b"))
            )
        delta = None
        if base_val is not None and cand_val is not None:
            delta = float(cand_val) - float(base_val)
        delta_text = f"{delta:+.1f} ms" if delta is not None else "n/a"
        lines.append(
            f'  <text x="{LABEL_WIDTH + BAR_WIDTH + 10}" y="{row_y + 24}" '
            f'font-family="Helvetica, Arial, sans-serif" font-size="12" fill="#1a202c">{_xml(delta_text)}</text>'
        )
        lines.append(
            f'  <text x="{LABEL_WIDTH}" y="{row_y + 43}" font-family="Helvetica, Arial, sans-serif" '
            f'font-size="10" fill="#4a5568">base {_xml(_num(base_val))} → cand {_xml(_num(cand_val))} · {_xml(direction)}</text>'
        )

    legend_y = TOP + len(rows) * row_height + 20
    lines.append(_bar(20, legend_y - 10, 14, 12, BASELINE_FILL))
    lines.append(
        f'  <text x="40" y="{legend_y}" font-family="Helvetica, Arial, sans-serif" font-size="11" '
        f'fill="#1a202c">Baseline</text>'
    )
    lines.append(_bar(120, legend_y - 10, 14, 12, VERDICT_FILL["better"]))
    lines.append(
        f'  <text x="140" y="{legend_y}" font-family="Helvetica, Arial, sans-serif" font-size="11" '
        f'fill="#1a202c">Candidate — faster</text>'
    )
    lines.append(_bar(270, legend_y - 10, 14, 12, VERDICT_FILL["worse"]))
    lines.append(
        f'  <text x="290" y="{legend_y}" font-family="Helvetica, Arial, sans-serif" font-size="11" '
        f'fill="#1a202c">Candidate — slower</text>'
    )
    lines.append(_bar(420, legend_y - 10, 14, 12, VERDICT_FILL["same"]))
    lines.append(
        f'  <text x="440" y="{legend_y}" font-family="Helvetica, Arial, sans-serif" font-size="11" '
        f'fill="#1a202c">Candidate — within tolerance</text>'
    )
    footer_y = legend_y + 22
    lines.append(
        f'  <text x="20" y="{footer_y}" font-family="Helvetica, Arial, sans-serif" font-size="11" '
        f'fill="#718096">Tool: {_xml(result.get("tool", "cartesia-ko-voice-bench"))} '
        f'{_xml(result.get("version", ""))} · lower TTFB is better</text>'
    )
    lines.append("</svg>")
    return "\n".join(lines) + "\n"
