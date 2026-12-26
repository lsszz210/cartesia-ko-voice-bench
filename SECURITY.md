# Security Policy

## Reporting

- Please report security issues privately through this repository's
  **Security → Report a vulnerability** tab. Do not open a public issue with a
  secret value inside it.
- If a secret was exposed, rotate it at the provider first, then send a
  redacted note (rule + file:line only).

## What this repository promises

- Zero runtime dependencies: everything under `bench/` uses only the Python
  3.11+ standard library.
- No telemetry: the tool only contacts the API URL you configure, and only
  when you run `--mode live` or one of the examples.
- No secrets in the repo: `scripts/scan_secrets.py` runs in CI on every push
  and scans for API-key shapes, private keys, emails, Korean phone numbers,
  business registration numbers and resident registration numbers.
- API keys are read from an environment variable (`CARTESIA_API_KEY` by
  default). They are never written to reports, printed in progress output or
  included in error messages — exception text is passed through
  `bench.redact.redact` first.
- CI uses `permissions: contents: read` and uploads no artifacts.

## Scope limits

- `scripts/scan_secrets.py` is a pattern-based safety net, not a guarantee.
  The person committing is still responsible for reviewing what they push.
- `examples/voice_agent_web/server.py` is a local starter (localhost bind, no
  authentication, no rate limiting). Do not expose it to a network without
  adding authentication, TLS and rate limiting.
