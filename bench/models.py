"""Shared data models."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SynthesisResult:
    """One synthesis call: audio bytes plus the timings measured around it."""

    audio: bytes
    container: str
    ttfb_seconds: float
    total_seconds: float
    audio_seconds: float | None
    simulated: bool = False
