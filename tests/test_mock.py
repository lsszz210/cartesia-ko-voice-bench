"""Tests for the deterministic offline mock synthesizer."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.mock import MockClient, estimate_speech_seconds, estimate_syllables  # noqa: E402
from bench.wavutil import pcm16le_to_wav, wav_duration_seconds  # noqa: E402


class EstimationTests(unittest.TestCase):
    def test_hangul_counts_one_syllable_each(self):
        self.assertEqual(estimate_syllables("안녕하세요"), 5)

    def test_latin_and_digits_counted(self):
        self.assertGreaterEqual(estimate_syllables("API 123"), 2)
        self.assertGreater(estimate_syllables("Application programming interface"), 4)

    def test_empty_text_still_positive(self):
        self.assertGreaterEqual(estimate_syllables(""), 1)

    def test_longer_text_longer_estimate(self):
        short = estimate_speech_seconds("안녕하세요.")
        long_text = estimate_speech_seconds("안녕하세요. " * 10)
        self.assertGreater(long_text, short)
        self.assertGreaterEqual(short, 0.8)

    def test_invalid_chars_per_second(self):
        with self.assertRaises(ValueError):
            estimate_speech_seconds("안녕", chars_per_second=0)


class MockClientTests(unittest.TestCase):
    def test_returns_valid_wav(self):
        client = MockClient(sample_rate=16000)
        result = client.synthesize("오늘 특가는 15,900원이고, 48% 할인된 가격이에요.", sentence_id="num_01")
        self.assertTrue(result.simulated)
        self.assertEqual(result.container, "wav")
        self.assertEqual(result.audio[:4], b"RIFF")
        duration = wav_duration_seconds(result.audio)
        self.assertIsNotNone(duration)
        self.assertGreater(duration, 0.5)
        self.assertAlmostEqual(result.audio_seconds, duration, places=4)

    def test_is_deterministic(self):
        client = MockClient(sample_rate=8000)
        first = client.synthesize("테스트 문장입니다.", sentence_id="t_1")
        second = client.synthesize("테스트 문장입니다.", sentence_id="t_1")
        self.assertEqual(first.audio, second.audio)
        self.assertEqual(first.ttfb_seconds, second.ttfb_seconds)
        self.assertEqual(first.total_seconds, second.total_seconds)

    def test_different_text_or_id_differs(self):
        client = MockClient(sample_rate=8000)
        a = client.synthesize("테스트 문장입니다.", sentence_id="t_1")
        b = client.synthesize("다른 문장입니다.", sentence_id="t_2")
        self.assertNotEqual(a.ttfb_seconds, b.ttfb_seconds)
        self.assertNotEqual(a.audio, b.audio)

    def test_timings_are_sensible(self):
        client = MockClient(sample_rate=8000)
        result = client.synthesize("안녕하세요, 반갑습니다.", sentence_id="x")
        self.assertGreater(result.ttfb_seconds, 0.1)
        self.assertLess(result.ttfb_seconds, 0.3)
        self.assertGreater(result.total_seconds, result.ttfb_seconds)
        self.assertLess(result.total_seconds, 5.0)

    def test_speed_shortens_audio(self):
        normal = MockClient(sample_rate=8000, speed=1.0).synthesize("안녕하세요, 반갑습니다.")
        fast = MockClient(sample_rate=8000, speed=2.0).synthesize("안녕하세요, 반갑습니다.")
        self.assertLess(fast.audio_seconds, normal.audio_seconds)

    def test_empty_transcript_rejected(self):
        with self.assertRaises(ValueError):
            MockClient().synthesize("   ")

    def test_invalid_settings_rejected(self):
        with self.assertRaises(ValueError):
            MockClient(sample_rate=0)
        with self.assertRaises(ValueError):
            MockClient(speed=5.0)


class WavUtilTests(unittest.TestCase):
    def test_duration_and_roundtrip(self):
        pcm = b"\x00\x00" * 8000  # 1 second of 16-bit mono at 8 kHz
        wav = pcm16le_to_wav(pcm, 8000)
        self.assertAlmostEqual(wav_duration_seconds(wav), 1.0, places=3)

    def test_invalid_wav_returns_none(self):
        self.assertIsNone(wav_duration_seconds(b"not a wav"))
        self.assertIsNone(wav_duration_seconds(b""))

    def test_pcm16le_to_wav_validates(self):
        with self.assertRaises(ValueError):
            pcm16le_to_wav(b"\x00\x00", 0)
        with self.assertRaises(ValueError):
            pcm16le_to_wav(b"\x00\x00", 8000, channels=0)


if __name__ == "__main__":
    unittest.main()
