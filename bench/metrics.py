"""Latency and speed metrics: percentiles, RTF and TTFB grading."""

from __future__ import annotations

import math
from typing import Any, Iterable

# Convenience labels for the time-to-first-audio-byte budget of a conversational
# voice agent. They are this project's heuristic, not a Cartesia SLA.
TTFB_GREEN_MS = 300.0
TTFB_AMBER_MS = 600.0


def percentile(values: Iterable[float], p: float) -> float | None:
    """Linear-interpolation percentile (same definition as numpy's default)."""
    if not 0.0 <= p <= 100.0:
        raise ValueError("percentile must be between 0 and 100")
    data = sorted(float(v) for v in values if v is not None and not math.isnan(float(v)))
    if not data:
        return None
    if len(data) == 1:
        return data[0]
    rank = (p / 100.0) * (len(data) - 1)
    lower = math.floor(rank)
    upper = math.ceil(rank)
    if lower == upper:
        return data[lower]
    weight = rank - lower
    return data[lower] * (1.0 - weight) + data[upper] * weight


def summarize(values: Iterable[float]) -> dict[str, Any]:
    """Return count/mean/median/p95/min/max for a series (``None`` fields when empty)."""
    data = [float(v) for v in values if v is not None and not math.isnan(float(v))]
    if not data:
        return {"count": 0, "mean": None, "median": None, "p95": None, "min": None, "max": None}
    return {
        "count": len(data),
        "mean": round(sum(data) / len(data), 3),
        "median": round(percentile(data, 50.0) or 0.0, 3),
        "p95": round(percentile(data, 95.0) or 0.0, 3),
        "min": round(min(data), 3),
        "max": round(max(data), 3),
    }


def compute_rtf(synthesis_seconds: float | None, audio_seconds: float | None) -> float | None:
    """Real-time factor = synthesis wall time / audio duration.

    Lower is better; a value below 1.0 means the audio was produced faster than
    it plays. Returns ``None`` when either input is missing or non-positive.
    """
    if synthesis_seconds is None or audio_seconds is None:
        return None
    if synthesis_seconds <= 0 or audio_seconds <= 0:
        return None
    return synthesis_seconds / audio_seconds


def grade_ttfb(ttfb_ms: float | None) -> str:
    """Grade median TTFB against the conversational budget heuristic."""
    if ttfb_ms is None:
        return "unknown"
    if ttfb_ms <= TTFB_GREEN_MS:
        return "green"
    if ttfb_ms <= TTFB_AMBER_MS:
        return "amber"
    return "red"


def _metric_block(rows: list[dict[str, Any]]) -> dict[str, Any]:
    ttfb = [r["ttfb_ms"] for r in rows if r.get("ttfb_ms") is not None]
    total = [r["total_ms"] for r in rows if r.get("total_ms") is not None]
    audio_s = [r["audio_seconds"] for r in rows if r.get("audio_seconds") is not None]
    rtf = [r["rtf"] for r in rows if r.get("rtf") is not None]
    realtime_x = [r["realtime_x"] for r in rows if r.get("realtime_x") is not None]
    median_ttfb = percentile(ttfb, 50.0)
    return {
        "count": len(rows),
        "ttfb_ms": summarize(ttfb),
        "total_ms": summarize(total),
        "audio_seconds": summarize(audio_s),
        "rtf": summarize(rtf),
        "realtime_x": summarize(realtime_x),
        "ttfb_grade_median": grade_ttfb(median_ttfb),
        "audio_seconds_total": round(sum(audio_s), 3) if audio_s else 0.0,
    }


def aggregate(results: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Overall and per-category summaries over successful result rows only."""
    ok_rows = [
        row
        for row in results
        if row.get("status", "ok") == "ok" and row.get("ttfb_ms") is not None
    ]
    by_category: dict[str, list[dict[str, Any]]] = {}
    for row in ok_rows:
        by_category.setdefault(row.get("category", "unknown"), []).append(row)
    return {
        "overall": _metric_block(ok_rows),
        "by_category": {cat: _metric_block(rows) for cat, rows in sorted(by_category.items())},
    }
