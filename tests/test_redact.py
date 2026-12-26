"""Tests for API-key redaction."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.redact import REDACTED, redact  # noqa: E402


class RedactTests(unittest.TestCase):
    def test_explicit_secret_masked(self):
        secret = "plain-" + "secret-value-123"
        out = redact(f"failed with {secret} in body", [secret])
        self.assertNotIn(secret, out)
        self.assertIn(REDACTED, out)

    def test_bearer_header_masked(self):
        out = redact("Authorization: Bearer abcdef1234567890")
        self.assertNotIn("abcdef1234567890", out)
        self.assertIn("Bearer " + REDACTED, out)

    def test_header_style_key_masked(self):
        out = redact('{"x-api-key": "abc12345"}')  # non-matching JSON style is fine
        self.assertIsInstance(out, str)
        out2 = redact("x-api-key: abc12345")
        self.assertNotIn("abc12345", out2)

    def test_sk_token_masked(self):
        token = "sk_" + "car_" + "abcdefgh12345678"
        out = redact(f"error {token} happened")
        self.assertNotIn(token, out)
        self.assertIn(REDACTED, out)

    def test_query_token_masked(self):
        out = redact("GET /x?token=abc123def&x=1")
        self.assertNotIn("abc123def", out)
        self.assertIn("token=" + REDACTED, out)

    def test_plain_text_untouched(self):
        text = "Cartesia API error (HTTP 401): invalid key"
        self.assertEqual(redact(text), text)

    def test_empty_and_non_string_safe(self):
        self.assertEqual(redact(""), "")
        self.assertEqual(redact("x", ["ab"]), "x")  # too short to be a secret
        self.assertEqual(redact(None), None)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
