"""Integration tests for the localhost web voice-agent starter (examples/voice_agent_web)."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bench.client import CartesiaConfig, CartesiaConfigError  # noqa: E402

FAKE_KEY = "sk_" + "car_" + "testkey" + "0" * 12


def load_server_module():
    path = ROOT / "examples" / "voice_agent_web" / "server.py"
    spec = importlib.util.spec_from_file_location("voice_agent_server", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def make_wav() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(8000)
        wav.writeframes(b"\x00\x00" * 800)
    return buf.getvalue()


class StubCartesia(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        self.rfile.read(length)
        payload = make_wav()
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class VoiceAgentServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server_mod = load_server_module()
        cls.stub = ThreadingHTTPServer(("127.0.0.1", 0), StubCartesia)
        cls.stub_port = cls.stub.server_address[1]
        cls.stub_thread = threading.Thread(target=cls.stub.serve_forever, daemon=True)
        cls.stub_thread.start()

        def config_factory() -> CartesiaConfig:
            return CartesiaConfig(
                api_key=FAKE_KEY,
                voice_id="voice-1",
                api_url=f"http://127.0.0.1:{cls.stub_port}/tts/bytes",
                timeout_seconds=5.0,
            )

        cls.app = cls.server_mod.create_server("127.0.0.1", 0, config_factory)
        cls.port = cls.app.server_address[1]
        cls.thread = threading.Thread(target=cls.app.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.app.shutdown()
        cls.app.server_close()
        cls.thread.join(timeout=2)
        cls.stub.shutdown()
        cls.stub.server_close()
        cls.stub_thread.join(timeout=2)

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def post_json(self, path: str, payload: dict) -> tuple[int, dict, bytes]:
        request = urllib.request.Request(
            self.url(path),
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, dict(response.headers), response.read()
        except urllib.error.HTTPError as error:
            return error.code, dict(error.headers), error.read()

    def test_index_page_served_with_csp(self):
        with urllib.request.urlopen(self.url("/"), timeout=5) as response:
            body = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
            self.assertIn("text/html", response.headers.get("Content-Type", ""))
            self.assertIn("Content-Security-Policy", response.headers)
            self.assertIn("말하기", body)

    def test_tts_endpoint_returns_audio_and_headers(self):
        status, headers, body = self.post_json("/api/tts", {"text": "안녕하세요"})
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Content-Type"), "audio/wav")
        self.assertEqual(body, make_wav())
        self.assertIn("X-TTS-TTFB-Ms", headers)
        self.assertIn("X-TTS-Total-Ms", headers)
        self.assertIn("X-Audio-Seconds", headers)
        self.assertNotIn(FAKE_KEY, json.dumps(headers))

    def test_empty_text_rejected(self):
        status, _, body = self.post_json("/api/tts", {"text": "   "})
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(body))

    def test_too_long_text_rejected(self):
        status, _, _ = self.post_json("/api/tts", {"text": "가" * 501})
        self.assertEqual(status, 400)

    def test_invalid_json_rejected(self):
        request = urllib.request.Request(
            self.url("/api/tts"), data=b"{bad json", headers={"Content-Type": "application/json"}, method="POST"
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(request, timeout=5)
        self.assertEqual(ctx.exception.code, 400)

    def test_unknown_path_404(self):
        status, _, _ = self.post_json("/api/nope", {"text": "hi"})
        self.assertEqual(status, 404)

    def test_config_error_returns_redacted_502(self):
        def failing_config() -> CartesiaConfig:
            raise CartesiaConfigError("CARTESIA_API_KEY is not set")

        server = self.server_mod.create_server("127.0.0.1", 0, failing_config)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/tts",
                data=json.dumps({"text": "hi"}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(request, timeout=5)
            self.assertEqual(ctx.exception.code, 502)
            payload = json.loads(ctx.exception.read())
            self.assertIn("CARTESIA_API_KEY", payload["error"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
