"""Deterministic offline synthesizer for CI, unit tests and ``--mode offline`` dry runs.

The audio is a synthetic tone (never a real voice) and the timings are simulated
from a hash of the text. Reports label these runs as OFFLINE MOCK so the numbers
are never mistaken for measurements of the Cartesia API.
"""

from __future__ import annotations

import array
import hashlib
import io
import math
import re
import sys
import wave

from .models import SynthesisResult
from .wavutil import wav_duration_seconds

_DEFAULT_RATE = 44100
_TOKEN_RE = re.compile(r"[\uac00-\ud7a3]|[A-Za-z0-9]+")
_CHARS_PER_SECOND = 6.3  # ~Korean conversational narration pace (syllables/second)

# Keep the synthetic tone affordable: the pitch is generated per sample but the
# total duration is capped so a dry run over the full corpus stays quick.
_MAX_SYNTH_SECONDS = 12.0


def estimate_syllables(text: str) -> int:
    """Rough spoken-syllable count for Korean text with embedded Latin/digits."""
    count = 0
    for token in _TOKEN_RE.findall(text):
        if len(token) == 1 and "\uac00" <= token <= "\ud7a3":
            count += 1
        else:
            # Latin words / digit runs: ~2.5 characters per spoken syllable.
            count += max(1, round(len(token) / 2.5))
    return max(1, count)


def estimate_speech_seconds(text: str, chars_per_second: float = _CHARS_PER_SECOND) -> float:
    """Estimated spoken duration of ``text`` in seconds."""
    if chars_per_second <= 0:
        raise ValueError("chars_per_second must be positive")
    return round(max(0.8, estimate_syllables(text) / chars_per_second), 3)


class MockClient:
    """Offline stand-in for :class:`bench.client.CartesiaClient`."""

    mode = "offline-mock"
    simulated = True

    def __init__(self, *, sample_rate: int = _DEFAULT_RATE, speed: float = 1.0):
        if sample_rate <= 0:
            raise ValueError("sample_rate must be positive")
        if not 0.25 <= speed <= 3.0:
            raise ValueError("speed must be between 0.25 and 3.0")
        self.sample_rate = int(sample_rate)
        self.speed = float(speed)

    def synthesize(self, transcript: str, *, sentence_id: str = "") -> SynthesisResult:
        if not isinstance(transcript, str) or not transcript.strip():
            raise ValueError("transcript must not be empty")
        digest = hashlib.sha256((sentence_id + "\x00" + transcript).encode("utf-8")).digest()
        audio = self._render(transcript, digest)
        audio_seconds = wav_duration_seconds(audio)
        # Simulated timings (deterministic, realistic order of magnitude).
        ttfb_ms = 140.0 + (digest[0] % 80)  # 140-219 ms
        audio_ms = (audio_seconds or 0.0) * 1000.0
        simulated_rtf = 0.20 + (digest[1] % 10) / 100.0  # 0.20-0.29
        total_ms = ttfb_ms + audio_ms * simulated_rtf
        return SynthesisResult(
            audio=audio,
            container="wav",
            ttfb_seconds=ttfb_ms / 1000.0,
            total_seconds=total_ms / 1000.0,
            audio_seconds=audio_seconds,
            simulated=True,
        )

    def _render(self, text: str, digest: bytes) -> bytes:
        duration = min(_MAX_SYNTH_SECONDS, estimate_speech_seconds(text) / self.speed)
        frames = int(duration * self.sample_rate)
        base_freq = 170.0 + (digest[2] % 60)  # 170-229 Hz, speech-like fundamental
        syllable = 1.0 / _CHARS_PER_SECOND
        samples = array.array("h")
        append = samples.append
        two_pi = 2.0 * math.pi
        for index in range(frames):
            t = index / self.sample_rate
            phase = (t % syllable) / syllable
            gate = 1.0 if 0.12 <= phase <= 0.82 else 0.08
            vibrato = 1.0 + 0.004 * math.sin(two_pi * 5.0 * t)
            value = math.sin(two_pi * base_freq * vibrato * t) * gate
            append(int(32767 * 0.18 * value))
        if sys.byteorder == "big":  # WAV wants little-endian samples
            samples.byteswap()
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(self.sample_rate)
            wav.writeframes(samples.tobytes())
        return buffer.getvalue()
