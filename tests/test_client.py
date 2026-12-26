"""Tests for the stdlib Cartesia client using a local HTTP stub (no external network)."""

from __future__ import annotations

import base64
import io
import json
import sys
import threading
import time
import unittest
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.client import (  # noqa: E402
    CartesiaAPIError,
    CartesiaClient,
    CartesiaConfig,
    CartesiaConfigError,
    CartesiaError,
    build_headers,
    build_payload,
    iter_sse_chunks,
    parse_sse_line,
)

FAKE_KEY = "sk_" + "car_" + "testkey" + "0" * 12
FAKE_VOICE = "00000000-0000-4000-8000-000000000000"


def make_wav(seconds: float = 0.5, rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


class StubState:
    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.status = 200
        self.wav = make_wav(0.5)
        self.first_chunk_delay = 0.06
        self.second_chunk_delay = 0.06
        self.error_body = b'{"error": "invalid key"}'
        self.sse_chunks = [b"\x01\x02" * 100, b"\x03\x04" * 100]


class StubHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:  # silence test output
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        state: StubState = self.server.state  # type: ignore[attr-defined]
        state.requests.append(
            {"path": self.path, "headers": dict(self.headers), "body": body}
        )
        if state.status != 200:
            self.send_response(state.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(state.error_body)))
            self.end_headers()
            self.wfile.write(state.error_body)
            return
        if self.path.startswith("/tts/sse"):
            lines = []
            for chunk in state.sse_chunks:
                event = {"type": "chunk", "data": base64.b64encode(chunk).decode(), "done": False}
                lines.append(f"data: {json.dumps(event)}\n\n".encode())
            lines.append(b'data: {"type": "done", "done": true}\n\n')
            payload = b"".join(lines)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            first = len(payload) // 2
            self.wfile.write(payload[:first])
            self.wfile.flush()
            time.sleep(state.second_chunk_delay)
            self.wfile.write(payload[first:])
            self.wfile.flush()
            return
        payload = state.wav
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        first = len(payload) // 2
        time.sleep(state.first_chunk_delay)
        self.wfile.write(payload[:first])
        self.wfile.flush()
        time.sleep(state.second_chunk_delay)
        self.wfile.write(payload[first:])
        self.wfile.flush()


class ClientTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state = StubState()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
        cls.server.state = cls.state  # type: ignore[attr-defined]
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        self.state.requests.clear()
        self.state.status = 200
        self.state.wav = make_wav(0.5)
        self.state.error_body = b'{"error": "invalid key"}'

    def config(self, path: str = "/tts/bytes", **overrides) -> CartesiaConfig:
        values = dict(
            api_key=FAKE_KEY,
            voice_id=FAKE_VOICE,
            api_url=f"http://127.0.0.1:{self.port}{path}",
            timeout_seconds=5.0,
        )
        values.update(overrides)
        return CartesiaConfig(**values)


class ConfigAndPayloadTests(unittest.TestCase):
    def test_config_validation(self):
        with self.assertRaises(CartesiaConfigError):
            CartesiaConfig(api_key="", voice_id="v").validate()
        with self.assertRaises(CartesiaConfigError):
            CartesiaConfig(api_key="k", voice_id="").validate()
        with self.assertRaises(CartesiaConfigError):
            CartesiaConfig(api_key="k", voice_id="v", api_url="ftp://x").validate()
        with self.assertRaises(CartesiaConfigError):
            CartesiaConfig(api_key="k", voice_id="v", sample_rate=0).validate()
        with self.assertRaises(CartesiaConfigError):
            CartesiaConfig(api_key="k", voice_id="v", speed=5.0).validate()
        with self.assertRaises(CartesiaConfigError):
            CartesiaConfig(api_key="k", voice_id="v", timeout_seconds=0).validate()

    def test_repr_hides_api_key(self):
        config = CartesiaConfig(api_key=FAKE_KEY, voice_id=FAKE_VOICE)
        self.assertNotIn(FAKE_KEY, repr(config))

    def test_build_payload_bytes(self):
        config = CartesiaConfig(api_key="k", voice_id=FAKE_VOICE, speed=1.0)
        payload = build_payload(config, "안녕하세요")
        self.assertEqual(payload["model_id"], "sonic-3.6")
        self.assertEqual(payload["transcript"], "안녕하세요")
        self.assertEqual(payload["voice"], FAKE_VOICE)
        self.assertEqual(payload["language"], "ko")
        self.assertEqual(payload["output_format"], {"container": "wav", "encoding": "pcm_s16le", "sample_rate": 44100})
        self.assertEqual(payload["generation_config"], {"speed": 1.0, "volume": 1.0})
        self.assertNotIn("context_id", payload)

    def test_build_payload_sse_uses_raw_container_and_context(self):
        config = CartesiaConfig(api_key="k", voice_id="v")
        payload = build_payload(config, "hi", context_id="ctx-1", for_sse=True)
        self.assertEqual(payload["output_format"]["container"], "raw")
        self.assertEqual(payload["context_id"], "ctx-1")

    def test_build_payload_rejects_empty_transcript(self):
        with self.assertRaises(ValueError):
            build_payload(CartesiaConfig(api_key="k", voice_id="v"), "  ")

    def test_build_headers(self):
        config = CartesiaConfig(api_key=FAKE_KEY, voice_id="v", cartesia_version="2026-08-14")
        headers = build_headers(config)
        self.assertEqual(headers["Authorization"], f"Bearer {FAKE_KEY}")
        self.assertEqual(headers["Cartesia-Version"], "2026-08-14")
        self.assertIn("User-Agent", headers)
        sse_headers = build_headers(config, for_sse=True)
        self.assertEqual(sse_headers["Accept"], "text/event-stream")


class LiveClientTests(ClientTestBase):
    def test_sends_expected_request(self):
        client = CartesiaClient(self.config())
        client.synthesize("안녕하세요, 테스트입니다.")
        self.assertEqual(len(self.state.requests), 1)
        request = self.state.requests[0]
        self.assertEqual(request["path"], "/tts/bytes")
        self.assertEqual(request["headers"].get("Authorization"), f"Bearer {FAKE_KEY}")
        self.assertTrue(request["headers"].get("Cartesia-Version"))
        self.assertEqual(request["headers"].get("Content-Type"), "application/json")
        self.assertIn("안녕하세요".encode("utf-8"), request["body"])

    def test_measures_ttfb_total_and_duration(self):
        client = CartesiaClient(self.config())
        result = client.synthesize("안녕하세요")
        self.assertFalse(result.simulated)
        self.assertEqual(result.container, "wav")
        self.assertGreaterEqual(result.ttfb_seconds, 0.05)
        self.assertGreaterEqual(result.total_seconds - result.ttfb_seconds, 0.04)
        self.assertAlmostEqual(result.audio_seconds or 0.0, 0.5, places=2)
        self.assertEqual(len(result.audio), len(make_wav(0.5)))

    def test_non_2xx_raises_redacted_error(self):
        self.state.status = 401
        self.state.error_body = (
            '{"error": "invalid api key ' + FAKE_KEY + ' (Authorization: Bearer ' + FAKE_KEY + ')"}'
        ).encode("utf-8")
        client = CartesiaClient(self.config())
        with self.assertRaises(CartesiaAPIError) as ctx:
            client.synthesize("안녕하세요")
        self.assertEqual(ctx.exception.status, 401)
        message = str(ctx.exception)
        self.assertNotIn(FAKE_KEY, message)
        self.assertIn("[REDACTED]", message)

    def test_empty_body_raises(self):
        self.state.wav = b""
        client = CartesiaClient(self.config())
        with self.assertRaises(CartesiaError):
            client.synthesize("안녕하세요")

    def test_connection_error_is_wrapped(self):
        config = self.config(api_url="http://127.0.0.1:1/tts/bytes", timeout_seconds=1.0)
        client = CartesiaClient(config)
        with self.assertRaises(CartesiaError) as ctx:
            client.synthesize("안녕하세요")
        self.assertNotIn(FAKE_KEY, str(ctx.exception))

    def test_sse_stream(self):
        client = CartesiaClient(self.config(path="/tts/sse"))
        with client.open_stream("안녕하세요") as stream:
            ttfb, pcm = stream.read_audio()
        self.assertGreater(ttfb, 0.0)
        self.assertEqual(pcm, b"".join(self.state.sse_chunks))
        request = self.state.requests[0]
        self.assertEqual(request["path"], "/tts/sse")
        self.assertEqual(request["headers"].get("Accept"), "text/event-stream")
        payload = request["body"].decode("utf-8")
        self.assertIn('"container": "raw"', payload)


class SseParsingTests(unittest.TestCase):
    def test_parse_chunk_line(self):
        data = base64.b64encode(b"hello").decode()
        line = 'data: {"type": "chunk", "data": "' + data + '", "done": false}'
        self.assertEqual(list(parse_sse_line(line)), [b"hello"])

    def test_ignores_non_data_and_blank(self):
        self.assertEqual(list(parse_sse_line("")), [])
        self.assertEqual(list(parse_sse_line(": keep-alive")), [])
        self.assertEqual(list(parse_sse_line("event: message")), [])
        self.assertEqual(list(parse_sse_line("data: [DONE]")), [])
        self.assertEqual(list(parse_sse_line("data: not-json")), [])
        self.assertEqual(list(parse_sse_line('data: {"type": "done", "done": true}')), [])

    def test_error_event_raises(self):
        with self.assertRaises(CartesiaError):
            list(parse_sse_line('data: {"type": "error", "message": "bad key sk_car_' + "x" * 16 + '"}'))

    def test_invalid_base64_ignored(self):
        self.assertEqual(list(parse_sse_line('data: {"type": "chunk", "data": "!!!notbase64!!!"}')), [])

    def test_iter_sse_chunks(self):
        data1 = base64.b64encode(b"a").decode()
        data2 = base64.b64encode(b"b").decode()
        lines = [
            f'data: {{"type": "chunk", "data": "{data1}"}}',
            "",
            f'data: {{"type": "chunk", "data": "{data2}"}}',
        ]
        self.assertEqual(list(iter_sse_chunks(lines)), [b"a", b"b"])


if __name__ == "__main__":
    unittest.main()
