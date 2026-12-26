"""Benchmark orchestration: run the corpus against a live or offline client and build a report."""

from __future__ import annotations

import platform
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from . import TOOL_NAME, __version__
from .client import (
    DEFAULT_API_URL,
    DEFAULT_CARTESIA_VERSION,
    DEFAULT_LANGUAGE,
    DEFAULT_MODEL_ID,
    CartesiaClient,
    CartesiaConfig,
)
from .corpus import Sentence, filter_sentences, load_dataset
from .metrics import aggregate, compute_rtf, grade_ttfb
from .mock import MockClient
from .redact import redact

ProgressFn = Callable[[str], None]


@dataclass
class RunConfig:
    """Everything that shapes one benchmark run."""

    mode: str = "offline"  # "offline" (mock) or "live" (Cartesia API)
    dataset_path: str | None = None
    categories: list[str] = field(default_factory=list)
    sentence_ids: list[str] = field(default_factory=list)
    limit: int | None = None
    repeats: int = 1
    warmup: int = 0
    speed: float = 1.0
    sample_rate: int = 44100
    label: str = ""
    voice_id: str = ""
    model_id: str = DEFAULT_MODEL_ID
    language: str = DEFAULT_LANGUAGE
    cartesia_version: str = DEFAULT_CARTESIA_VERSION
    api_url: str = DEFAULT_API_URL
    timeout_seconds: float = 60.0

    def validate(self) -> None:
        if self.mode not in ("offline", "live"):
            raise ValueError(f"unknown mode: {self.mode!r} (expected 'offline' or 'live')")
        if self.repeats < 1:
            raise ValueError("repeats must be >= 1")
        if self.warmup < 0:
            raise ValueError("warmup must be >= 0")
        if self.limit is not None and self.limit < 1:
            raise ValueError("limit must be >= 1")
        if self.sample_rate <= 0:
            raise ValueError("sample_rate must be positive")
        if not 0.25 <= self.speed <= 3.0:
            raise ValueError("speed must be between 0.25 and 3.0")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout must be positive")


def build_client(cfg: RunConfig, *, api_key: str = "") -> CartesiaClient | MockClient:
    """Create the live or offline client for ``cfg``."""
    if cfg.mode == "offline":
        return MockClient(sample_rate=cfg.sample_rate, speed=cfg.speed)
    if cfg.mode == "live":
        config = CartesiaConfig(
            api_key=api_key,
            voice_id=cfg.voice_id,
            model_id=cfg.model_id,
            language=cfg.language,
            cartesia_version=cfg.cartesia_version,
            sample_rate=cfg.sample_rate,
            api_url=cfg.api_url,
            timeout_seconds=cfg.timeout_seconds,
            speed=cfg.speed,
        )
        return CartesiaClient(config)
    raise ValueError(f"unknown mode: {cfg.mode!r}")


def _ok_row(sentence: Sentence, rep: int, result: Any) -> dict[str, Any]:
    ttfb_ms = round(result.ttfb_seconds * 1000.0, 2)
    total_ms = round(result.total_seconds * 1000.0, 2)
    rtf = compute_rtf(result.total_seconds, result.audio_seconds)
    return {
        "sentence_id": sentence.id,
        "category": sentence.category,
        "focus": sentence.focus,
        "rep": rep,
        "status": "ok",
        "ttfb_ms": ttfb_ms,
        "total_ms": total_ms,
        "audio_seconds": result.audio_seconds,
        "rtf": round(rtf, 4) if rtf is not None else None,
        "realtime_x": round(1.0 / rtf, 2) if rtf else None,
        "audio_bytes": len(result.audio),
        "simulated": bool(result.simulated),
        "ttfb_grade": grade_ttfb(ttfb_ms),
    }


def _error_row(sentence: Sentence, rep: int, message: str) -> dict[str, Any]:
    return {
        "sentence_id": sentence.id,
        "category": sentence.category,
        "focus": sentence.focus,
        "rep": rep,
        "status": "error",
        "error": message,
        "ttfb_ms": None,
        "total_ms": None,
        "audio_seconds": None,
        "rtf": None,
        "realtime_x": None,
        "audio_bytes": 0,
        "simulated": False,
        "ttfb_grade": "unknown",
    }


def run_benchmark(
    cfg: RunConfig,
    *,
    api_key: str = "",
    client: CartesiaClient | MockClient | None = None,
    progress: ProgressFn | None = None,
) -> dict[str, Any]:
    """Run the selected sentences and return a JSON-serialisable report."""
    cfg.validate()
    sentences = filter_sentences(
        load_dataset(cfg.dataset_path),
        categories=cfg.categories,
        sentence_ids=cfg.sentence_ids,
        limit=cfg.limit,
    )
    if client is None:
        client = build_client(cfg, api_key=api_key)

    simulated = bool(getattr(client, "simulated", cfg.mode != "live"))
    results: list[dict[str, Any]] = []

    for sentence in sentences:
        for _ in range(cfg.warmup):
            try:
                client.synthesize(sentence.text, sentence_id=sentence.id)
            except Exception as exc:  # warm-up failures must not abort the run
                if progress:
                    progress(f"[warmup error] {sentence.id}: {redact(str(exc), [api_key])}")

    for sentence in sentences:
        for rep in range(1, cfg.repeats + 1):
            try:
                result = client.synthesize(sentence.text, sentence_id=sentence.id)
            except Exception as exc:
                message = redact(str(exc), [api_key])
                results.append(_error_row(sentence, rep, message))
                if progress:
                    progress(f"[error] {sentence.id} #{rep}: {message}")
                continue
            row = _ok_row(sentence, rep, result)
            results.append(row)
            if progress:
                rtf_text = f"{row['rtf']:.3f}" if row["rtf"] is not None else "n/a"
                progress(f"{sentence.id} #{rep}  ttfb={row['ttfb_ms']:.1f} ms  rtf={rtf_text}")

    measured = sum(1 for row in results if row["status"] == "ok")
    errors = len(results) - measured
    report: dict[str, Any] = {
        "tool": TOOL_NAME,
        "version": __version__,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "label": cfg.label,
        "mode": "offline-mock" if simulated else "live",
        "simulated": simulated,
        "environment": {"python": platform.python_version(), "platform": platform.system()},
        "settings": {
            "dataset": str(cfg.dataset_path) if cfg.dataset_path else "bundled:bench/data/sentences.ko.json",
            "model_id": cfg.model_id,
            "voice_id": cfg.voice_id or ("mock-voice" if simulated else ""),
            "language": cfg.language,
            "sample_rate": cfg.sample_rate,
            "speed": cfg.speed,
            "repeats": cfg.repeats,
            "warmup": cfg.warmup,
            "categories": list(cfg.categories),
            "sentence_ids": list(cfg.sentence_ids),
            "limit": cfg.limit,
        },
        "counts": {
            "sentences": len(sentences),
            "planned_measurements": len(sentences) * cfg.repeats,
            "measured": measured,
            "errors": errors,
        },
        "summary": aggregate(results),
        "results": results,
    }
    if simulated:
        report["disclaimer"] = (
            "OFFLINE MOCK RUN — synthetic audio with simulated timings. "
            "These numbers are NOT measurements of the Cartesia API."
        )
    return report
