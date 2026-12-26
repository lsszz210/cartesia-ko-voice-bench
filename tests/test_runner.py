"""Tests for benchmark orchestration."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.client import CartesiaConfigError  # noqa: E402
from bench.corpus import CorpusError  # noqa: E402
from bench.mock import MockClient  # noqa: E402
from bench.models import SynthesisResult  # noqa: E402
from bench.runner import RunConfig, build_client, run_benchmark  # noqa: E402


def write_dataset(directory: Path) -> Path:
    data = {
        "language": "ko",
        "sentences": [
            {"id": "s_1", "category": "numbers", "text": "만 원입니다.", "focus": "금액"},
            {"id": "s_2", "category": "dates", "text": "오늘은 월요일입니다.", "focus": "요일"},
            {"id": "s_3", "category": "numbers", "text": "두 번째 문장입니다.", "focus": "숫자"},
        ],
    }
    path = directory / "mini.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.dataset = write_dataset(self.tmp)

    def tearDown(self):
        self._tmp.cleanup()

    def test_offline_run_report_shape(self):
        cfg = RunConfig(
            mode="offline",
            dataset_path=str(self.dataset),
            repeats=2,
            sample_rate=8000,
            label="unit-test",
        )
        report = run_benchmark(cfg)
        self.assertEqual(report["mode"], "offline-mock")
        self.assertTrue(report["simulated"])
        self.assertIn("OFFLINE MOCK", report["disclaimer"])
        self.assertIn("NOT measurements", report["disclaimer"])
        self.assertEqual(report["label"], "unit-test")
        self.assertEqual(report["counts"], {"sentences": 3, "planned_measurements": 6, "measured": 6, "errors": 0})
        self.assertEqual(len(report["results"]), 6)
        self.assertEqual(report["summary"]["overall"]["count"], 6)
        self.assertEqual(set(report["summary"]["by_category"]), {"numbers", "dates"})
        self.assertEqual(report["settings"]["voice_id"], "mock-voice")
        self.assertNotIn("api_key", report["settings"])
        # JSON serialisable
        json.dumps(report, ensure_ascii=False)

    def test_category_filter_and_limit(self):
        cfg = RunConfig(
            mode="offline",
            dataset_path=str(self.dataset),
            categories=["numbers"],
            limit=1,
            sample_rate=8000,
        )
        report = run_benchmark(cfg)
        self.assertEqual(report["counts"]["sentences"], 1)
        self.assertEqual(report["results"][0]["sentence_id"], "s_1")

    def test_progress_callback_receives_lines(self):
        messages: list[str] = []
        cfg = RunConfig(mode="offline", dataset_path=str(self.dataset), sample_rate=8000)
        run_benchmark(cfg, progress=messages.append)
        self.assertEqual(len(messages), 3)
        self.assertIn("ttfb=", messages[0])

    def test_partial_failure_records_redacted_error(self):
        secret = "sk_car_" + "abcdefghijklmnop"

        class FlakyClient:
            simulated = False

            def __init__(self):
                self.calls = 0

            def synthesize(self, transcript, *, sentence_id=""):
                self.calls += 1
                if sentence_id == "s_2":
                    raise RuntimeError(f"boom {secret}")
                return SynthesisResult(audio=b"", container="wav", ttfb_seconds=0.1, total_seconds=0.2, audio_seconds=1.0, simulated=False)

        client = FlakyClient()
        cfg = RunConfig(mode="live", dataset_path=str(self.dataset), voice_id="v")
        report = run_benchmark(cfg, api_key=secret, client=client)
        self.assertEqual(report["mode"], "live")
        self.assertFalse(report["simulated"])
        self.assertNotIn("disclaimer", report)
        self.assertEqual(report["counts"]["measured"], 2)
        self.assertEqual(report["counts"]["errors"], 1)
        error_row = next(row for row in report["results"] if row["status"] == "error")
        self.assertEqual(error_row["sentence_id"], "s_2")
        self.assertNotIn(secret, error_row["error"])
        self.assertIn("[REDACTED]", error_row["error"])
        # rtf = total 0.2 / audio 1.0 = 0.2; realtime_x = 5.0
        ok_row = next(row for row in report["results"] if row["status"] == "ok")
        self.assertAlmostEqual(ok_row["rtf"], 0.2)
        self.assertAlmostEqual(ok_row["realtime_x"], 5.0)

    def test_warmup_calls_are_not_recorded(self):
        client = MockClient(sample_rate=8000)
        calls = {"n": 0}
        original = client.synthesize

        def counting(transcript, *, sentence_id=""):
            calls["n"] += 1
            return original(transcript, sentence_id=sentence_id)

        client.synthesize = counting  # type: ignore[method-assign]
        cfg = RunConfig(mode="offline", dataset_path=str(self.dataset), warmup=1, repeats=2, sample_rate=8000)
        report = run_benchmark(cfg, client=client)
        self.assertEqual(calls["n"], 3 * (1 + 2))
        self.assertEqual(report["counts"]["measured"], 6)

    def test_all_errors_reports_zero_measured(self):
        class BrokenClient:
            simulated = True

            def synthesize(self, transcript, *, sentence_id=""):
                raise RuntimeError("always fails")

        cfg = RunConfig(mode="offline", dataset_path=str(self.dataset))
        report = run_benchmark(cfg, client=BrokenClient())
        self.assertEqual(report["counts"]["measured"], 0)
        self.assertEqual(report["counts"]["errors"], 3)

    def test_validate_rejects_bad_settings(self):
        with self.assertRaises(ValueError):
            RunConfig(mode="offline", repeats=0).validate()
        with self.assertRaises(ValueError):
            RunConfig(mode="offline", warmup=-1).validate()
        with self.assertRaises(ValueError):
            RunConfig(mode="weird").validate()
        with self.assertRaises(ValueError):
            RunConfig(mode="offline", limit=0).validate()
        with self.assertRaises(ValueError):
            RunConfig(mode="offline", speed=9).validate()
        with self.assertRaises(ValueError):
            RunConfig(mode="offline", timeout_seconds=0).validate()

    def test_build_client_modes(self):
        self.assertIsInstance(build_client(RunConfig(mode="offline")), MockClient)
        with self.assertRaises(CartesiaConfigError):
            build_client(RunConfig(mode="live", voice_id="v"), api_key="")
        with self.assertRaises(CartesiaConfigError):
            build_client(RunConfig(mode="live", voice_id=""), api_key="k")
        with self.assertRaises(ValueError):
            build_client(RunConfig(mode="other"))

    def test_unknown_category_raises_corpus_error(self):
        cfg = RunConfig(mode="offline", dataset_path=str(self.dataset), categories=["weather"])
        with self.assertRaises(CorpusError):
            run_benchmark(cfg)


if __name__ == "__main__":
    unittest.main()
