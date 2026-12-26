"""Minimal stdlib Cartesia TTS client that measures TTFB and total latency.

Endpoints used (see https://docs.cartesia.ai/api-reference/tts/):
  * ``POST /tts/bytes`` — one-shot audio response (default ``wav`` / ``pcm_s16le``)
  * ``POST /tts/sse``   — Server-Sent Events with base64 PCM chunks (streaming)

Only the Python standard library is used, so the benchmark has zero runtime
dependencies. The API key never appears in reprs, logs or exception messages.
"""

from __future__ import annotations

import base64
import http.client
import json
import ssl
import time
from dataclasses import dataclass, field
from typing import Any, Iterable, Iterator
from urllib.parse import urlsplit

from . import __version__
from .models import SynthesisResult
from .redact import redact
from .wavutil import wav_duration_seconds

DEFAULT_API_URL = "https://api.cartesia.ai/tts/bytes"
DEFAULT_SSE_URL = "https://api.cartesia.ai/tts/sse"
DEFAULT_MODEL_ID = "sonic-3.6"
DEFAULT_CARTESIA_VERSION = "2026-08-14"
DEFAULT_LANGUAGE = "ko"


class CartesiaError(RuntimeError):
    """Base error for Cartesia calls."""


class CartesiaConfigError(CartesiaError):
    """Invalid or missing configuration (for example an absent API key)."""


class CartesiaAPIError(CartesiaError):
    """The API answered with a non-2xx status. The message is already redacted."""

    def __init__(self, status: int, message: str):
        self.status = status
        self.message = message
        super().__init__(f"Cartesia API error (HTTP {status}): {message}")


@dataclass(frozen=True)
class CartesiaConfig:
    """Connection and synthesis settings for one benchmark run."""

    api_key: str = field(repr=False, default="")
    voice_id: str = ""
    model_id: str = DEFAULT_MODEL_ID
    language: str = DEFAULT_LANGUAGE
    cartesia_version: str = DEFAULT_CARTESIA_VERSION
    sample_rate: int = 44100
    container: str = "wav"
    encoding: str = "pcm_s16le"
    api_url: str = DEFAULT_API_URL
    timeout_seconds: float = 60.0
    speed: float = 1.0
    volume: float = 1.0

    def validate(self) -> None:
        if not self.api_key:
            raise CartesiaConfigError(
                "CARTESIA_API_KEY is not set. Export it (or point --api-key-env at another variable)."
            )
        if not self.voice_id:
            raise CartesiaConfigError("A voice id is required: pass --voice or set CARTESIA_VOICE_ID.")
        if not self.api_url.startswith(("https://", "http://")):
            raise CartesiaConfigError("api_url must start with http:// or https://")
        if self.sample_rate <= 0:
            raise CartesiaConfigError("sample_rate must be positive")
        if not 0.25 <= self.speed <= 3.0:
            raise CartesiaConfigError("speed must be between 0.25 and 3.0")
        if self.timeout_seconds <= 0:
            raise CartesiaConfigError("timeout must be positive")


def build_payload(
    config: CartesiaConfig,
    transcript: str,
    *,
    context_id: str | None = None,
    for_sse: bool = False,
) -> dict[str, Any]:
    """Build the JSON request body for ``/tts/bytes`` or ``/tts/sse``."""
    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("transcript must not be empty")
    payload: dict[str, Any] = {
        "model_id": config.model_id,
        "transcript": transcript,
        "voice": config.voice_id,
        "language": config.language,
        "output_format": {
            "container": "raw" if for_sse else config.container,
            "encoding": config.encoding,
            "sample_rate": config.sample_rate,
        },
        "generation_config": {"speed": config.speed, "volume": config.volume},
    }
    if context_id:
        payload["context_id"] = context_id
    return payload


def build_headers(
    config: CartesiaConfig,
    *,
    for_sse: bool = False,
) -> dict[str, str]:
    """Build request headers (includes the API key — never log the result)."""
    return {
        "Authorization": f"Bearer {config.api_key}",
        "Cartesia-Version": config.cartesia_version,
        "Content-Type": "application/json",
        "Accept": "text/event-stream" if for_sse else "*/*",
        "User-Agent": f"cartesia-ko-voice-bench/{__version__}",
    }


def _split_url(url: str) -> tuple[str, str, int | None, str]:
    """Return ``(scheme, host, port, path_with_query)`` with basic validation."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise CartesiaConfigError("api_url must be an absolute http(s) URL")
    path = parts.path or "/"
    if parts.query:
        path = f"{path}?{parts.query}"
    return parts.scheme, parts.hostname, parts.port, path


def _open_connection(scheme: str, host: str, port: int | None, timeout: float) -> http.client.HTTPConnection:
    if scheme == "https":
        return http.client.HTTPSConnection(
            host, port or 443, timeout=timeout, context=ssl.create_default_context()
        )
    return http.client.HTTPConnection(host, port or 80, timeout=timeout)


class CartesiaClient:
    """Calls ``/tts/bytes`` and measures the first-byte and total latency."""

    mode = "live"
    simulated = False

    def __init__(self, config: CartesiaConfig):
        config.validate()
        self._config = config

    @property
    def config(self) -> CartesiaConfig:
        return self._config

    def synthesize(self, transcript: str, *, sentence_id: str = "") -> SynthesisResult:
        """Synthesize one transcript and return audio plus measured timings.

        ``ttfb_seconds`` is the time from sending the request until the first
        audio byte has been read; ``total_seconds`` is the time until the full
        response body has been read.
        """
        cfg = self._config
        scheme, host, port, path = _split_url(cfg.api_url)
        body = json.dumps(
            build_payload(cfg, transcript), ensure_ascii=False
        ).encode("utf-8")
        headers = build_headers(cfg)
        headers["Content-Length"] = str(len(body))

        connection = _open_connection(scheme, host, port, cfg.timeout_seconds)
        started = time.perf_counter()
        chunks: list[bytes] = []
        try:
            connection.request("POST", path, body=body, headers=headers)
            response = connection.getresponse()
            if not 200 <= response.status < 300:
                raw = response.read(4096).decode("utf-8", errors="replace")
                raise CartesiaAPIError(response.status, redact(raw, [cfg.api_key])[:400])
            first = response.read(1)
            ttfb = time.perf_counter() - started
            if not first:
                raise CartesiaError("Cartesia returned an empty audio response")
            chunks.append(first)
            while True:
                chunk = response.read(8192)
                if not chunk:
                    break
                chunks.append(chunk)
            total = time.perf_counter() - started
        except CartesiaAPIError:
            raise
        except CartesiaError:
            raise
        except (OSError, http.client.HTTPException) as exc:
            raise CartesiaError(redact(f"request failed: {exc}", [cfg.api_key])) from None
        finally:
            connection.close()

        audio = b"".join(chunks)
        audio_seconds = wav_duration_seconds(audio) if cfg.container == "wav" else None
        return SynthesisResult(
            audio=audio,
            container=cfg.container,
            ttfb_seconds=ttfb,
            total_seconds=total,
            audio_seconds=audio_seconds,
            simulated=False,
        )

    def open_stream(self, transcript: str, *, context_id: str | None = None) -> "SseStream":
        """Open an SSE request and return a context manager yielding ``(ttfb, audio_bytes)``."""
        cfg = self._config
        sse_url = DEFAULT_SSE_URL if cfg.api_url == DEFAULT_API_URL else cfg.api_url
        scheme, host, port, path = _split_url(sse_url)
        body = json.dumps(
            build_payload(cfg, transcript, context_id=context_id, for_sse=True),
            ensure_ascii=False,
        ).encode("utf-8")
        headers = build_headers(cfg, for_sse=True)
        headers["Content-Length"] = str(len(body))
        return SseStream(scheme, host, port, path, body, headers, cfg)


class SseStream:
    """A tiny context manager around one ``/tts/sse`` streaming request."""

    def __init__(
        self,
        scheme: str,
        host: str,
        port: int | None,
        path: str,
        body: bytes,
        headers: dict[str, str],
        config: CartesiaConfig,
    ):
        self._scheme = scheme
        self._host = host
        self._port = port
        self._path = path
        self._body = body
        self._headers = headers
        self._config = config
        self._connection: http.client.HTTPConnection | None = None
        self._started = 0.0

    def __enter__(self) -> "SseStream":
        self._connection = _open_connection(
            self._scheme, self._host, self._port, self._config.timeout_seconds
        )
        self._started = time.perf_counter()
        try:
            self._connection.request("POST", self._path, body=self._body, headers=self._headers)
        except (OSError, http.client.HTTPException) as exc:
            self._connection.close()
            self._connection = None
            raise CartesiaError(
                redact(f"request failed: {exc}", [self._config.api_key])
            ) from None
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def read_audio(self) -> tuple[float, bytes]:
        """Consume the SSE stream and return ``(ttfb_seconds, pcm_bytes)``."""
        if self._connection is None:
            raise CartesiaError("SseStream must be used as a context manager")
        try:
            response = self._connection.getresponse()
        except (OSError, http.client.HTTPException) as exc:
            raise CartesiaError(redact(f"request failed: {exc}", [self._config.api_key])) from None
        if not 200 <= response.status < 300:
            raw = response.read(4096).decode("utf-8", errors="replace")
            raise CartesiaAPIError(response.status, redact(raw, [self._config.api_key])[:400])
        chunks: list[bytes] = []
        ttfb: float | None = None
        try:
            for raw_line in response:
                if isinstance(raw_line, bytes):
                    line = raw_line.decode("utf-8", errors="replace").strip()
                else:
                    line = raw_line.strip()
                for chunk in parse_sse_line(line):
                    if ttfb is None:
                        ttfb = time.perf_counter() - self._started
                    chunks.append(chunk)
        except (OSError, http.client.HTTPException) as exc:
            raise CartesiaError(redact(f"stream failed: {exc}", [self._config.api_key])) from None
        if ttfb is None:
            raise CartesiaError("SSE stream ended without any audio chunks")
        return ttfb, b"".join(chunks)


def parse_sse_line(line: str) -> Iterator[bytes]:
    """Yield decoded PCM chunks from one SSE ``data:`` line.

    Cartesia events look like ``data: {"type": "chunk", "data": "<base64>", ...}``
    followed by ``data: {"type": "done", "done": true, ...}``. Error events raise
    :class:`CartesiaError`.
    """
    if not line or line.startswith(":") or not line.startswith("data:"):
        return
    data = line[len("data:") :].strip()
    if not data or data == "[DONE]":
        return
    try:
        event = json.loads(data)
    except json.JSONDecodeError:
        return
    if not isinstance(event, dict):
        return
    if event.get("type") == "error":
        message = str(event.get("message") or event.get("title") or "stream error")
        raise CartesiaError(redact(message))
    payload = event.get("data")
    if isinstance(payload, str) and payload:
        try:
            decoded = base64.b64decode(payload, validate=True)
        except ValueError:
            return
        if decoded:
            yield decoded


def iter_sse_chunks(lines: Iterable[str]) -> Iterator[bytes]:
    """Convenience generator over pre-read SSE lines (useful for tests)."""
    for line in lines:
        yield from parse_sse_line(line.strip() if isinstance(line, str) else str(line).strip())
