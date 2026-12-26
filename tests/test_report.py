"""Tests for Markdown/JSON report rendering."""

from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.report import _fmt, render_markdown, write_reports  # noqa: E402
from bench.runner import RunConfig, run_benchmark  # noqa: E402


def sample_report(simulated: bool = True) -> dict:
    cfg = RunConfig(mode="offline", dataset_path=None, limit=2, sample_rate=8000, label="report-test")
    report = run_benchmark(cfg)
    if not simulated:
        report = copy.deepcopy(report)
        report["mode"] = "live"
        report["simulated"] = False
        report.pop("disclaimer", None)
        report["settings"]["voice_id"] = "real-voice"
        for row in report["results"]:
            row["simulated"] = False
    return report


class MarkdownTests(unittest.TestCase):
    def test_offline_report_has_mock_banner(self):
        md = render_markdown(sample_report(True))
        self.assertIn("OFFLINE MOCK RUN", md)
        self.assertIn("not** a measurement of the Cartesia API", md)
        self.assertIn("## Overall", md)
        self.assertIn("## By category", md)
        self.assertIn("## Method", md)
        self.assertIn("Median TTFB grade", md)

    def test_live_report_has_no_mock_banner(self):
        md = render_markdown(sample_report(False))
        self.assertNotIn("OFFLINE MOCK", md)
        self.assertIn("`live`", md)
        self.assertIn("real-voice", md)

    def test_markdown_escapes_pipes(self):
        report = sample_report(True)
        report["results"][0]["focus"] = "a | b"
        md = render_markdown(report)
        self.assertIn("a \\| b", md)

    def test_error_section_rendered(self):
        report = sample_report(True)
        report["results"].append(
            {
                "sentence_id": "num_01",
                "category": "numbers",
                "focus": "x",
                "rep": 1,
                "status": "error",
                "error": "boom [REDACTED]",
                "ttfb_ms": None,
                "total_ms": None,
                "audio_seconds": None,
                "rtf": None,
                "realtime_x": None,
                "audio_bytes": 0,
                "simulated": False,
                "ttfb_grade": "unknown",
            }
        )
        md = render_markdown(report)
        self.assertIn("## Errors", md)
        self.assertIn("boom [REDACTED]", md)

    def test_fmt(self):
        self.assertEqual(_fmt(None), "—")
        self.assertEqual(_fmt(12.345, 2), "12.35")
        self.assertEqual(_fmt(1234), "1,234")
        self.assertEqual(_fmt("abc"), "abc")


class WriteReportsTests(unittest.TestCase):
    def test_writes_md_and_json(self):
        report = sample_report(True)
        with tempfile.TemporaryDirectory() as tmp:
            paths = write_reports(report, tmp, formats=("md", "json"))
            self.assertEqual(set(paths), {"md", "json"})
            md = Path(paths["md"]).read_text(encoding="utf-8")
            self.assertIn("OFFLINE MOCK", md)
            loaded = json.loads(Path(paths["json"]).read_text(encoding="utf-8"))
            self.assertEqual(loaded["tool"], "cartesia-ko-voice-bench")
            self.assertTrue(loaded["simulated"])

    def test_single_format_and_errors(self):
        report = sample_report(True)
        with tempfile.TemporaryDirectory() as tmp:
            paths = write_reports(report, tmp, formats=("json",))
            self.assertEqual(set(paths), {"json"})
            self.assertFalse((Path(tmp) / "report.md").exists())
            with self.assertRaises(ValueError):
                write_reports(report, tmp, formats=("pdf",))
            with self.assertRaises(ValueError):
                write_reports(report, tmp, formats=())


if __name__ == "__main__":
    unittest.main()
