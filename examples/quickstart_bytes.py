#!/usr/bin/env python3
"""Minimal Korean TTS quickstart with Cartesia ``/tts/bytes``.

Usage:
    export CARTESIA_API_KEY=...
    export CARTESIA_VOICE_ID=...        # find voice ids at https://play.cartesia.ai/voices
    python examples/quickstart_bytes.py "안녕하세요, 한국어 음성 합성 테스트입니다." out/hello.wav
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bench.client import (  # noqa: E402
    DEFAULT_CARTESIA_VERSION,
    DEFAULT_MODEL_ID,
    CartesiaClient,
    CartesiaConfig,
    CartesiaError,
)
from bench.metrics import compute_rtf  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    text = args[0] if args else "안녕하세요. 한국어 음성 합성 테스트입니다."
    out_path = Path(args[1] if len(args) > 1 else "out/quickstart.wav")
    config = CartesiaConfig(
        api_key=os.environ.get("CARTESIA_API_KEY", ""),
        voice_id=os.environ.get("CARTESIA_VOICE_ID", ""),
        model_id=os.environ.get("CARTESIA_MODEL_ID", DEFAULT_MODEL_ID),
        language="ko",
        cartesia_version=os.environ.get("CARTESIA_VERSION", DEFAULT_CARTESIA_VERSION),
        speed=1.0,
    )
    try:
        client = CartesiaClient(config)
    except CartesiaError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    try:
        result = client.synthesize(text)
    except CartesiaError as exc:
        print(f"request error: {exc}", file=sys.stderr)
        return 1
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(result.audio)
    rtf = compute_rtf(result.total_seconds, result.audio_seconds)
    print(f"saved: {out_path} ({len(result.audio):,} bytes, {result.audio_seconds or 0.0:.2f}s audio)")
    print(
        f"ttfb: {result.ttfb_seconds * 1000:.1f} ms | total: {result.total_seconds * 1000:.1f} ms"
        + (f" | rtf: {rtf:.3f}" if rtf else "")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
