# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-26

### Added

- Korean benchmark corpus (`bench/data/sentences.ko.json`): 30 sentences across
  `numbers`, `dates`, `loanwords`, `honorifics` and `long`.
- Stdlib-only Cartesia client for `/tts/bytes` (TTFB + total latency) and
  `/tts/sse` (first-chunk latency), with WAV duration parsing.
- Offline mock synthesizer (`--mode offline`) for CI and dry runs. Reports are
  clearly labelled `OFFLINE MOCK` and `simulated: true`.
- Metrics: linear-interpolation percentiles, mean/median/p95/min/max, RTF,
  realtime speed (×) and a documented TTFB grade heuristic.
- Markdown + JSON reports (`report.md`, `report.json`).
- CLI: `ko-voice-bench run | list | validate` (also `python -m bench ...`).
- Starter kit: `examples/quickstart_bytes.py`, `examples/stream_sse.py`, and
  `examples/voice_agent_web/` (localhost browser UI, API key kept server-side).
- Docs: methodology, voice-agent starter notes, security policy, contributing guide.
- CI: unit tests on Python 3.11/3.12, secret/PII scan, offline CLI smoke run,
  `permissions: contents: read`, no artifact uploads.
