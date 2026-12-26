#!/usr/bin/env python3
"""Streaming Korean TTS quickstart with Cartesia ``/tts/sse``.

Measures time-to-first-audio-chunk (the latency that matters for a voice agent)
and writes the combined PCM chunks to a WAV file.

Usage:
    export CARTESIA_API_KEY=...
    export CARTESIA_VOICE_ID=...
    python examples/stream_sse.py "안녕하세요, 스트리밍 테스트입니다." out/stream.wav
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
from bench.wavutil import pcm16le_to_wav, wav_duration_seconds  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    text = args[0] if args else "안녕하세요. 스트리밍 음성 합성 테스트입니다."
    out_path = Path(args[1] if len(args) > 1 else "out/stream.wav")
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
        with client.open_stream(text) as stream:
            ttfb_seconds, pcm = stream.read_audio()
    except CartesiaError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    wav_bytes = pcm16le_to_wav(pcm, config.sample_rate)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(wav_bytes)
    audio_seconds = wav_duration_seconds(wav_bytes) or 0.0
    print(f"saved: {out_path} ({len(wav_bytes):,} bytes, {audio_seconds:.2f}s audio)")
    print(f"first audio chunk: {ttfb_seconds * 1000:.1f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
