"""Tests for baseline-vs-candidate report comparison."""

from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.compare import (  # noqa: E402
    CompareError,
    compare_reports,
    load_report,
    render_compare_markdown,
    write_compare,
)
from bench.runner import RunConfig, run_benchmark  # noqa: E402


def offline_report(limit: int = 4, label: str = "offline") -> dict:
    cfg = RunConfig(mode="offline", limit=limit, sample_rate=8000, label=label)
    return run_benchmark(cfg)


def scaled(report: dict, factor: float) -> dict:
    """Return a copy with every TTFB/RTF number multiplied by ``factor``."""
    out = copy.deepcopy(report)
    for row in out["results"]:
        if row.get("status") != "ok":
            continue
        if row.get("ttfb_ms") is not None:
            row["ttfb_ms"] = round(row["ttfb_ms"] * factor, 2)
        if row.get("total_ms") is not None:
            row["total_ms"] = round(row["total_ms"] * factor, 2)
        if row.get("rtf") is not None:
            row["rtf"] = round(row["rtf"] * factor, 4)
        if row.get("realtime_x") is not None:
            row["realtime_x"] = round(row["realtime_x"] / factor, 2)
    overall = out["summary"]["overall"]
    for key in ("ttfb_ms", "total_ms"):
        for stat in ("mean", "median", "p95", "min", "max"):
            if overall[key][stat] is not None:
                overall[key][stat] = round(overall[key][stat] * factor, 3)
    if overall["rtf"]["median"] is not None:
        overall["rtf"]["median"] = round(overall["rtf"]["median"] * factor, 3)
    if overall["realtime_x"]["median"] is not None:
        overall["realtime_x"]["median"] = round(overall["realtime_x"]["median"] / factor, 3)
    for block in out["summary"]["by_category"].values():
        for stat in ("mean", "median", "p95", "min", "max"):
            if block["ttfb_ms"][stat] is not None:
                block["ttfb_ms"][stat] = round(block["ttfb_ms"][stat] * factor, 3)
        if block["rtf"]["median"] is not None:
            block["rtf"]["median"] = round(block["rtf"]["median"] * factor, 3)
    return out


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.base = offline_report(4)

    def test_identical_reports_are_unchanged(self):
        result = compare_reports(self.base, copy.deepcopy(self.base))
        self.assertEqual(result["verdict"], "unchanged")
        ttfb = result["overall"]["median_ttfb_ms"]
        self.assertEqual(ttfb["delta"], 0.0)
        self.assertEqual(ttfb["direction"], "same")
        self.assertEqual(result["sentence_counts"]["same"], 4)
        self.assertEqual(result["sentence_counts"]["better"], 0)
        self.assertEqual(result["sentence_counts"]["worse"], 0)
        self.assertEqual(result["warnings"], [])

    def test_faster_candidate_is_improved(self):
        result = compare_reports(self.base, scaled(self.base, 0.8))
        self.assertEqual(result["verdict"], "improved")
        ttfb = result["overall"]["median_ttfb_ms"]
        self.assertEqual(ttfb["direction"], "better")
        self.assertLess(ttfb["delta"], 0)
        self.assertAlmostEqual(ttfb["candidate"], round(ttfb["baseline"] * 0.8, 4), places=3)
        self.assertEqual(result["sentence_counts"]["better"], 4)
        # realtime speed goes the other way (higher is better) — still "better"
        self.assertEqual(result["overall"]["median_realtime_x"]["direction"], "better")

    def test_slower_candidate_is_regressed(self):
        result = compare_reports(self.base, scaled(self.base, 1.3))
        self.assertEqual(result["verdict"], "regressed")
        self.assertEqual(result["overall"]["median_ttfb_ms"]["direction"], "worse")
        self.assertEqual(result["sentence_counts"]["worse"], 4)

    def test_tolerance_marks_small_delta_same(self):
        result = compare_reports(self.base, scaled(self.base, 1.005), tolerance_ms=3.0, tolerance_pct=2.0)
        self.assertEqual(result["verdict"], "unchanged")
        self.assertEqual(result["overall"]["median_ttfb_ms"]["direction"], "same")
        self.assertEqual(result["sentence_counts"]["same"], 4)

    def test_zero_tolerance_flags_any_change(self):
        result = compare_reports(self.base, scaled(self.base, 1.001), tolerance_ms=0.0, tolerance_pct=0.0)
        self.assertEqual(result["verdict"], "regressed")

    def test_mock_vs_live_is_not_comparable(self):
        live = copy.deepcopy(self.base)
        live["simulated"] = False
        live["mode"] = "live"
        live.pop("disclaimer", None)
        for row in live["results"]:
            row["simulated"] = False
        result = compare_reports(self.base, live)
        self.assertEqual(result["verdict"], "not-comparable")
        self.assertTrue(any("not comparable" in warning for warning in result["warnings"]))

    def test_settings_differences_are_warned(self):
        candidate = copy.deepcopy(self.base)
        candidate["settings"]["model_id"] = "sonic-other"
        candidate["settings"]["voice_id"] = "other-voice"
        candidate["settings"]["sample_rate"] = 16000
        result = compare_reports(self.base, candidate)
        joined = " | ".join(result["warnings"])
        self.assertIn("settings.model_id", joined)
        self.assertIn("settings.voice_id", joined)
        self.assertIn("settings.sample_rate", joined)

    def test_added_and_removed_sentences(self):
        candidate = offline_report(2)
        result = compare_reports(self.base, candidate)
        self.assertEqual(result["sentence_counts"]["shared"], 2)
        self.assertEqual(len(result["sentence_counts"]["removed"]), 2)
        self.assertTrue(any("sentence count differs" in w for w in result["warnings"]))

    def test_category_table_and_grade(self):
        result = compare_reports(self.base, scaled(self.base, 0.8))
        self.assertIn("numbers", result["by_category"])
        block = result["by_category"]["numbers"]
        self.assertEqual(block["direction"], "better")
        self.assertLess(block["delta_ms"], 0)
        self.assertEqual(block["candidate_grade"], "green")

    def test_negative_tolerance_rejected(self):
        with self.assertRaises(CompareError):
            compare_reports(self.base, self.base, tolerance_ms=-1)
        with self.assertRaises(CompareError):
            compare_reports(self.base, self.base, tolerance_pct=-1)


class CompareMarkdownTests(unittest.TestCase):
    def test_markdown_sections_and_verdict(self):
        base = offline_report(3)
        result = compare_reports(base, scaled(base, 0.8))
        md = render_compare_markdown(result)
        self.assertIn("# Benchmark comparison", md)
        self.assertIn("**Verdict: `improved`**", md)
        self.assertIn("OFFLINE MOCK DATA INCLUDED", md)
        self.assertIn("## Overall", md)
        self.assertIn("## By category", md)
        self.assertIn("## Largest per-sentence changes", md)
        self.assertIn("## Method", md)

    def test_markdown_lists_added_sentences_and_escapes(self):
        base = offline_report(2)
        candidate = copy.deepcopy(base)
        candidate["results"][0] = {
            "sentence_id": "edge_01",
            "category": "edge",
            "focus": "a | b",
            "rep": 1,
            "status": "ok",
            "ttfb_ms": 100.0,
            "total_ms": 200.0,
            "audio_seconds": 1.0,
            "rtf": 0.2,
            "realtime_x": 5.0,
            "audio_bytes": 10,
            "simulated": True,
            "ttfb_grade": "green",
        }
        result = compare_reports(base, candidate)
        md = render_compare_markdown(result)
        self.assertIn("Added in candidate: `edge_01`", md)
        self.assertIn("Removed (not in candidate): `num_01`", md)

    def test_mock_vs_live_markdown_warning(self):
        base = offline_report(2)
        live = copy.deepcopy(base)
        live["simulated"] = False
        live["mode"] = "live"
        result = compare_reports(base, live)
        md = render_compare_markdown(result)
        self.assertIn("not-comparable", md)
        self.assertIn("⚠", md)


class CompareFileTests(unittest.TestCase):
    def test_load_report_errors(self):
        with self.assertRaises(CompareError):
            load_report("/nonexistent/report.json")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text("{oops", encoding="utf-8")
            with self.assertRaises(CompareError):
                load_report(path)
            path.write_text(json.dumps({"summary": {}, "results": [], "settings": {}}), encoding="utf-8")
            with self.assertRaises(CompareError):
                load_report(path)
            path.write_text(json.dumps([]), encoding="utf-8")
            with self.assertRaises(CompareError):
                load_report(path)

    def test_write_compare_all_formats(self):
        base = offline_report(2)
        result = compare_reports(base, scaled(base, 0.8))
        with tempfile.TemporaryDirectory() as tmp:
            written = write_compare(result, tmp)
            self.assertEqual(set(written), {"md", "json", "svg"})
            data = json.loads(Path(written["json"]).read_text(encoding="utf-8"))
            self.assertEqual(data["verdict"], "improved")
            svg = Path(written["svg"]).read_text(encoding="utf-8")
            self.assertIn("Baseline vs candidate", svg)
            self.assertTrue(Path(written["md"]).exists())

    def test_write_compare_format_errors(self):
        base = offline_report(1)
        result = compare_reports(base, base)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(CompareError):
                write_compare(result, tmp, formats=("pdf",))
            with self.assertRaises(CompareError):
                write_compare(result, tmp, formats=())


if __name__ == "__main__":
    unittest.main()
