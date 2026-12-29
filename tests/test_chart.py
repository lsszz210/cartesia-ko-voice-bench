"""Tests for the dependency-free SVG charts."""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.chart import render_category_chart, render_compare_chart  # noqa: E402
from bench.compare import compare_reports  # noqa: E402
from bench.runner import RunConfig, run_benchmark  # noqa: E402


def offline_report(limit: int = 3) -> dict:
    cfg = RunConfig(mode="offline", limit=limit, sample_rate=8000, label="chart-test")
    return run_benchmark(cfg)


class CategoryChartTests(unittest.TestCase):
    def test_svg_structure_and_offline_banner(self):
        svg = render_category_chart(offline_report())
        self.assertTrue(svg.startswith("<svg "))
        self.assertIn('xmlns="http://www.w3.org/2000/svg"', svg)
        self.assertIn('role="img"', svg)
        self.assertIn("OFFLINE MOCK", svg)
        self.assertIn("Overall", svg)
        self.assertIn("numbers", svg)
        self.assertIn(" ms", svg)
        self.assertTrue(svg.rstrip().endswith("</svg>"))

    def test_live_report_has_no_mock_banner(self):
        report = offline_report()
        report["simulated"] = False
        report["mode"] = "live"
        svg = render_category_chart(report)
        self.assertNotIn("OFFLINE MOCK", svg)
        self.assertIn("mode: live", svg)

    def test_labels_are_xml_escaped(self):
        report = offline_report(2)
        report["summary"]["by_category"] = {
            "<script>&\"x\"": report["summary"]["by_category"]["numbers"]
        }
        svg = render_category_chart(report)
        self.assertNotIn("<script>", svg)
        self.assertIn("&lt;script&gt;&amp;&quot;x&quot;", svg)

    def test_empty_or_missing_summary_is_safe(self):
        svg = render_category_chart({"summary": {"overall": {}}, "simulated": True})
        self.assertIn("n/a", svg)
        self.assertTrue(svg.rstrip().endswith("</svg>"))
        svg = render_category_chart({})
        self.assertIn("<svg ", svg)

    def test_settings_model_in_title(self):
        report = offline_report(1)
        report["settings"]["model_id"] = "sonic-test-model"
        svg = render_category_chart(report)
        self.assertIn("sonic-test-model", svg)


class CompareChartTests(unittest.TestCase):
    def _result(self) -> dict:
        baseline = offline_report(3)
        candidate = copy.deepcopy(baseline)
        for row in candidate["results"]:
            if row["ttfb_ms"] is not None:
                row["ttfb_ms"] = round(row["ttfb_ms"] * 0.8, 2)
        candidate["summary"]["overall"]["ttfb_ms"]["median"] = round(
            baseline["summary"]["overall"]["ttfb_ms"]["median"] * 0.8, 3
        )
        for block in candidate["summary"]["by_category"].values():
            block["ttfb_ms"]["median"] = round(block["ttfb_ms"]["median"] * 0.8, 3)
        return compare_reports(baseline, candidate)

    def test_compare_svg_contains_legend_and_deltas(self):
        svg = render_compare_chart(self._result())
        self.assertIn("Baseline", svg)
        self.assertIn("Candidate — faster", svg)
        self.assertIn("Candidate — slower", svg)
        self.assertIn("Verdict: improved", svg)
        self.assertIn("ms", svg)
        self.assertTrue(svg.rstrip().endswith("</svg>"))

    def test_compare_svg_escapes_labels(self):
        result = self._result()
        result["baseline"]["label"] = "a<b>&c"
        svg = render_compare_chart(result)
        self.assertNotIn("a<b>", svg)
        self.assertIn("a&lt;b&gt;&amp;c", svg)

    def test_compare_svg_handles_missing_values(self):
        result = self._result()
        result["by_category"]["ghost"] = {
            "baseline_median_ttfb_ms": None,
            "candidate_median_ttfb_ms": None,
            "direction": "n/a",
        }
        svg = render_compare_chart(result)
        self.assertIn("ghost", svg)
        self.assertIn("n/a", svg)


if __name__ == "__main__":
    unittest.main()
