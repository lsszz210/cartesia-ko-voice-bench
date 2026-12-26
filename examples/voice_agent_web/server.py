#!/usr/bin/env python3
"""Local web voice-agent starter: browser UI -> this server -> Cartesia TTS.

The API key stays on the server. Start it with:

    export CARTESIA_API_KEY=...
    export CARTESIA_VOICE_ID=...
    python examples/voice_agent_web/server.py --port 8765

Then open http://127.0.0.1:8765 in a browser.

This is a starter, not production: it binds localhost, has no authentication
and no rate limiting, and caps request bodies at 16 KB / 500 characters.
Add auth, HTTPS and rate limiting before exposing it to a network.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bench.client import (  # noqa: E402
    DEFAULT_API_URL,
    DEFAULT_CARTESIA_VERSION,
    DEFAULT_MODEL_ID,
    CartesiaClient,
    CartesiaConfig,
    CartesiaError,
)
from bench.redact import redact  # noqa: E402

HERE = Path(__file__).resolve().parent
MAX_BODY_BYTES = 16 * 1024
MAX_TEXT_CHARS = 500
CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; media-src 'self' blob:; "
    "base-uri 'none'; form-action 'none'"
)

ConfigFactory = Callable[[], CartesiaConfig]


def load_config() -> CartesiaConfig:
    """Read Cartesia settings from environment variables."""
    return CartesiaConfig(
        api_key=os.environ.get("CARTESIA_API_KEY", ""),
        voice_id=os.environ.get("CARTESIA_VOICE_ID", ""),
        model_id=os.environ.get("CARTESIA_MODEL_ID", DEFAULT_MODEL_ID),
        language=os.environ.get("CARTESIA_LANGUAGE", "ko"),
        cartesia_version=os.environ.get("CARTESIA_VERSION", DEFAULT_CARTESIA_VERSION),
        api_url=os.environ.get("CARTESIA_API_URL", DEFAULT_API_URL),
    )


def _json_bytes(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def make_handler(config_factory: ConfigFactory = load_config) -> type[BaseHTTPRequestHandler]:
    """Build the request handler class bound to ``config_factory``."""

    class Handler(BaseHTTPRequestHandler):
        server_version = "voice-agent-starter/1.0"
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args) -> None:  # keep stderr logging, no secrets
            sys.stderr.write("voice-agent: " + (fmt % args) + "\n")

        def _send(
            self,
            status: int,
            body: bytes,
            content_type: str,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if extra_headers:
                for key, value in extra_headers.items():
                    self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802 (http.server naming)
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                try:
                    body = (HERE / "index.html").read_bytes()
                except OSError:
                    self._send(500, _json_bytes({"error": "index.html is missing"}), "application/json; charset=utf-8")
                    return
                self._send(200, body, "text/html; charset=utf-8", {"Content-Security-Policy": CSP})
                return
            self._send(404, _json_bytes({"error": "not found"}), "application/json; charset=utf-8")

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path != "/api/tts":
                self._send(404, _json_bytes({"error": "not found"}), "application/json; charset=utf-8")
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if length <= 0 or length > MAX_BODY_BYTES:
                self._send(
                    413,
                    _json_bytes({"error": "request body must be 1 byte to 16 KB"}),
                    "application/json; charset=utf-8",
                )
                return
            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send(400, _json_bytes({"error": "invalid JSON"}), "application/json; charset=utf-8")
                return
            text = payload.get("text") if isinstance(payload, dict) else None
            if not isinstance(text, str) or not text.strip():
                self._send(400, _json_bytes({"error": "text is required"}), "application/json; charset=utf-8")
                return
            if len(text) > MAX_TEXT_CHARS:
                self._send(
                    400,
                    _json_bytes({"error": f"text is limited to {MAX_TEXT_CHARS} characters"}),
                    "application/json; charset=utf-8",
                )
                return
            try:
                config = config_factory()
                client = CartesiaClient(config)
                result = client.synthesize(text.strip())
            except CartesiaError as exc:
                message = redact(str(exc), [os.environ.get("CARTESIA_API_KEY", "")])
                self._send(
                    502,
                    _json_bytes({"error": message}),
                    "application/json; charset=utf-8",
                )
                return
            except Exception:  # pragma: no cover - defensive boundary
                traceback.print_exc()
                self._send(500, _json_bytes({"error": "internal error"}), "application/json; charset=utf-8")
                return
            self._send(
                200,
                result.audio,
                "audio/wav",
                {
                    "X-TTS-TTFB-Ms": f"{result.ttfb_seconds * 1000:.1f}",
                    "X-TTS-Total-Ms": f"{result.total_seconds * 1000:.1f}",
                    "X-Audio-Seconds": f"{result.audio_seconds or 0.0:.2f}",
                },
            )

    return Handler


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    config_factory: ConfigFactory = load_config,
) -> ThreadingHTTPServer:
    """Create the threading HTTP server (call ``serve_forever`` yourself)."""
    return ThreadingHTTPServer((host, port), make_handler(config_factory))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local web voice-agent starter backed by Cartesia TTS.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    try:
        load_config().validate()
    except CartesiaError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    server = create_server(args.host, args.port)
    print(f"voice-agent starter: http://{args.host}:{args.port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
