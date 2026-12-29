# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/).

## [1.1.0] - 2026-12-29

### Added

- New `edge` corpus category with 6 sentences (36 total) for mixed currency/unit/version
  edge cases: `₩`/`US$` prices, percent/fraction/multiple, colon times, uppercase codes
  and product names, `A/S` and support numbers (`edge_01`–`edge_06`).
- `ko-voice-bench compare --baseline A.json --candidate B.json` — compares two benchmark
  reports: overall and per-category median/p95/mean TTFB, total latency, RTF and realtime
  speed deltas classified as `better` / `worse` / `same` (default tolerance
  `max(3 ms, 2 %)`; relative tolerance only for RTF and realtime speed), the 12 largest
  per-sentence changes, added/removed sentence ids, a `verdict` (`improved` / `regressed` /
  `unchanged` / `not-comparable`), and warnings when model, voice, sample rate, speed or
  mock/live mode differ.
- Dependency-free SVG charts (`bench/chart.py`): `report.svg` (median TTFB per category,
  grade colours, mock banner) and `compare.svg` (baseline vs candidate grouped bars).
- `--formats md,json,svg` for `run`; `--formats md,json,svg` and `--tolerance-ms` /
  `--tolerance-pct` for `compare`.
- `docs/methodology.md`: "Comparing runs" section describing deltas, tolerance and verdict.

### Changed

- Bundled dataset is now 36 sentences across 6 categories; `bench validate` reports
  `OK: 36 sentences across 6 categories`.
- CI offline smoke job also writes the SVG chart and runs a `compare` smoke test.
- Test suite grew from 113 to 141 tests (all offline).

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
