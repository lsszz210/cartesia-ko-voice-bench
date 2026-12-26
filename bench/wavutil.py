"""Small WAV helpers with no third-party dependencies."""

from __future__ import annotations

import io
import wave


def wav_duration_seconds(data: bytes) -> float | None:
    """Return the duration of a WAV payload in seconds, or ``None`` if unparseable."""
    if not data:
        return None
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            frames = wav.getnframes()
            rate = wav.getframerate()
    except (wave.Error, EOFError, ValueError):
        return None
    if rate <= 0 or frames <= 0:
        return None
    return round(frames / rate, 4)


def pcm16le_to_wav(pcm: bytes, sample_rate: int, channels: int = 1) -> bytes:
    """Wrap raw little-endian 16-bit PCM in a RIFF/WAVE container."""
    if sample_rate <= 0:
        raise ValueError("sample_rate must be positive")
    if channels <= 0:
        raise ValueError("channels must be positive")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm)
    return buffer.getvalue()
