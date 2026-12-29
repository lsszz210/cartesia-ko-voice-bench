"""Tests for the CLI (offline paths only — no external network)."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.cli import main  # noqa: E402


def run_cli(argv: list[str], env: dict[str, str] | None = None) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    base_env = {
        "CARTESIA_API_KEY": "",
        "CARTESIA_VOICE_ID": "",
        "CARTESIA_API_URL": "",
        "CARTESIA_MODEL_ID": "",
        "CARTESIA_VERSION": "",
    }
    if env:
        base_env.update(env)
    with mock.patch.dict(os.environ, base_env, clear=False):
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class CliTests(unittest.TestCase):
    def test_validate_ok(self):
        code, out, _ = run_cli(["validate"])
        self.assertEqual(code, 0)
        self.assertIn("OK: 36 sentences", out)
        self.assertIn("numbers: 6", out)
        self.assertIn("edge: 6", out)

    def test_validate_missing_dataset(self):
        code, _, err = run_cli(["validate", "--dataset", "/nonexistent.json"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)

    def test_list_all_and_filtered(self):
        code, out, _ = run_cli(["list", "--category", "dates"])
        self.assertEqual(code, 0)
        self.assertIn("date_01", out)
        self.assertNotIn("num_01", out)

    def test_offline_run_writes_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run_cli(
                [
                    "run",
                    "--mode",
                    "offline",
                    "--limit",
                    "2",
                    "--sample-rate",
                    "16000",
                    "--out-dir",
                    tmp,
                    "--quiet",
                ]
            )
            self.assertEqual(code, 0, err)
            self.assertIn("mode: offline-mock", out)
            self.assertIn("NOTE: offline mock run", out)
            md = (Path(tmp) / "report.md").read_text(encoding="utf-8")
            data = json.loads((Path(tmp) / "report.json").read_text(encoding="utf-8"))
            self.assertIn("OFFLINE MOCK", md)
            self.assertEqual(data["counts"]["measured"], 2)
            self.assertTrue(data["simulated"])

    def test_offline_run_with_category_and_sentence(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run_cli(
                [
                    "run",
                    "--mode",
                    "offline",
                    "--category",
                    "dates",
                    "--sentence",
                    "date_01,date_02",
                    "--sample-rate",
                    "16000",
                    "--out-dir",
                    tmp,
                    "--quiet",
                ]
            )
            self.assertEqual(code, 0, err)
            data = json.loads((Path(tmp) / "report.json").read_text(encoding="utf-8"))
            self.assertEqual([r["sentence_id"] for r in data["results"]], ["date_01", "date_02"])

    def test_offline_run_with_svg_chart(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run_cli(
                [
                    "run",
                    "--mode",
                    "offline",
                    "--limit",
                    "2",
                    "--sample-rate",
                    "16000",
                    "--out-dir",
                    tmp,
                    "--formats",
                    "md,json,svg",
                    "--quiet",
                ]
            )
            self.assertEqual(code, 0, err)
            self.assertIn("svg:", out)
            svg = (Path(tmp) / "report.svg").read_text(encoding="utf-8")
            self.assertIn("<svg", svg)
            self.assertIn("OFFLINE MOCK", svg)

    def test_compare_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_dir, cand_dir, cmp_dir = root / "base", root / "cand", root / "cmp"
            code, _, err = run_cli(
                ["run", "--mode", "offline", "--limit", "2", "--sample-rate", "16000",
                 "--out-dir", str(base_dir), "--label", "base", "--quiet"]
            )
            self.assertEqual(code, 0, err)
            code, _, err = run_cli(
                ["run", "--mode", "offline", "--limit", "2", "--sample-rate", "16000",
                 "--out-dir", str(cand_dir), "--label", "cand", "--quiet"]
            )
            self.assertEqual(code, 0, err)
            code, out, err = run_cli(
                [
                    "compare",
                    "--baseline",
                    str(base_dir / "report.json"),
                    "--candidate",
                    str(cand_dir / "report.json"),
                    "--out-dir",
                    str(cmp_dir),
                ]
            )
            self.assertEqual(code, 0, err)
            self.assertIn("verdict: unchanged", out)
            self.assertTrue((cmp_dir / "compare.md").exists())
            self.assertTrue((cmp_dir / "compare.json").exists())
            self.assertTrue((cmp_dir / "compare.svg").exists())
            data = json.loads((cmp_dir / "compare.json").read_text(encoding="utf-8"))
            self.assertEqual(data["baseline"]["label"], "base")
            self.assertEqual(data["candidate"]["label"], "cand")

    def test_compare_missing_report_returns_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = run_cli(
                ["compare", "--baseline", "/nonexistent/a.json", "--candidate", "/nonexistent/b.json", "--out-dir", tmp]
            )
            self.assertEqual(code, 2)
            self.assertIn("error:", err)

    def test_live_requires_api_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = run_cli(
                ["run", "--mode", "live", "--voice", "v1", "--limit", "1", "--out-dir", tmp]
            )
            self.assertEqual(code, 2)
            self.assertIn("CARTESIA_API_KEY", err)

    def test_live_requires_voice(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = run_cli(
                ["run", "--mode", "live", "--limit", "1", "--out-dir", tmp],
                env={"CARTESIA_API_KEY": "dummy-key-value-for-validation"},
            )
            self.assertEqual(code, 2)
            self.assertIn("voice", err.lower())

    def test_invalid_options_return_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            cases = [
                ["run", "--mode", "offline", "--repeats", "0", "--out-dir", tmp],
                ["run", "--mode", "offline", "--speed", "9", "--out-dir", tmp],
                ["run", "--mode", "offline", "--category", "weather", "--out-dir", tmp],
                ["run", "--mode", "offline", "--formats", "pdf", "--out-dir", tmp],
            ]
            for argv in cases:
                with self.subTest(argv=argv):
                    code, _, err = run_cli(argv + ["--quiet"])
                    self.assertEqual(code, 2)
                    self.assertIn("error:", err)


if __name__ == "__main__":
    unittest.main()
