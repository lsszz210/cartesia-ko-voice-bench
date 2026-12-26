"""Tests for latency and speed metrics."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.metrics import (  # noqa: E402
    TTFB_AMBER_MS,
    TTFB_GREEN_MS,
    aggregate,
    compute_rtf,
    grade_ttfb,
    percentile,
    summarize,
)


class PercentileTests(unittest.TestCase):
    def test_empty_returns_none(self):
        self.assertIsNone(percentile([], 50))

    def test_single_value(self):
        self.assertEqual(percentile([42.0], 95), 42.0)

    def test_median_interpolation(self):
        self.assertEqual(percentile([10, 20], 50), 15.0)
        self.assertEqual(percentile([1, 2, 3, 4], 50), 2.5)

    def test_bounds(self):
        data = [5, 1, 9, 3, 7]
        self.assertEqual(percentile(data, 0), 1.0)
        self.assertEqual(percentile(data, 100), 9.0)

    def test_p95_close_to_max(self):
        data = list(range(1, 101))
        self.assertAlmostEqual(percentile(data, 95), 95.05, places=2)

    def test_out_of_range_p_raises(self):
        with self.assertRaises(ValueError):
            percentile([1], 101)

    def test_ignores_none_and_nan(self):
        self.assertEqual(percentile([None, 10.0, float("nan"), 20.0], 50), 15.0)


class SummarizeTests(unittest.TestCase):
    def test_empty(self):
        result = summarize([])
        self.assertEqual(result["count"], 0)
        self.assertIsNone(result["mean"])

    def test_values(self):
        result = summarize([100, 200, 300, 400])
        self.assertEqual(result["count"], 4)
        self.assertEqual(result["mean"], 250.0)
        self.assertEqual(result["median"], 250.0)
        self.assertEqual(result["min"], 100.0)
        self.assertEqual(result["max"], 400.0)
        self.assertAlmostEqual(result["p95"], 385.0, places=2)

    def test_ignores_none(self):
        result = summarize([10, None, 20])
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["mean"], 15.0)


class RtfAndGradeTests(unittest.TestCase):
    def test_compute_rtf(self):
        self.assertAlmostEqual(compute_rtf(1.0, 4.0), 0.25)
        self.assertIsNone(compute_rtf(None, 4.0))
        self.assertIsNone(compute_rtf(1.0, 0))
        self.assertIsNone(compute_rtf(0, 4.0))

    def test_grade_ttfb_thresholds(self):
        self.assertEqual(grade_ttfb(None), "unknown")
        self.assertEqual(grade_ttfb(TTFB_GREEN_MS), "green")
        self.assertEqual(grade_ttfb(TTFB_GREEN_MS + 1), "amber")
        self.assertEqual(grade_ttfb(TTFB_AMBER_MS), "amber")
        self.assertEqual(grade_ttfb(TTFB_AMBER_MS + 1), "red")


class AggregateTests(unittest.TestCase):
    def _rows(self):
        return [
            {"status": "ok", "category": "numbers", "ttfb_ms": 100.0, "total_ms": 300.0, "audio_seconds": 2.0, "rtf": 0.15, "realtime_x": 6.67},
            {"status": "ok", "category": "numbers", "ttfb_ms": 200.0, "total_ms": 500.0, "audio_seconds": 2.0, "rtf": 0.25, "realtime_x": 4.0},
            {"status": "ok", "category": "dates", "ttfb_ms": 400.0, "total_ms": 900.0, "audio_seconds": 3.0, "rtf": 0.30, "realtime_x": 3.33},
            {"status": "error", "category": "dates", "ttfb_ms": None, "total_ms": None, "audio_seconds": None, "rtf": None, "realtime_x": None},
        ]

    def test_overall_and_by_category(self):
        summary = aggregate(self._rows())
        overall = summary["overall"]
        self.assertEqual(overall["count"], 3)
        self.assertEqual(overall["ttfb_ms"]["median"], 200.0)
        self.assertEqual(overall["ttfb_grade_median"], "green")
        self.assertEqual(overall["audio_seconds_total"], 7.0)
        self.assertEqual(set(summary["by_category"]), {"numbers", "dates"})
        self.assertEqual(summary["by_category"]["numbers"]["count"], 2)
        self.assertEqual(summary["by_category"]["dates"]["ttfb_grade_median"], "amber")

    def test_empty_rows(self):
        summary = aggregate([])
        self.assertEqual(summary["overall"]["count"], 0)
        self.assertEqual(summary["by_category"], {})
        self.assertEqual(summary["overall"]["ttfb_grade_median"], "unknown")


if __name__ == "__main__":
    unittest.main()
