# Methodology

This document describes exactly what `cartesia-ko-voice-bench` measures and
how to report the numbers honestly.

## What is measured

| Metric | Definition | Unit | Better when |
| --- | --- | --- | --- |
| TTFB | Time from sending the HTTP request until the **first audio byte** has been read | ms | lower |
| Total request | Time from sending the request until the **complete audio body** has been read (includes network transfer) | ms | lower |
| Audio duration | Duration read from the WAV header (`frames / sample_rate`) | s | — |
| RTF | `total_request_time / audio_duration` | ratio | lower (below 1.0 = faster than real time) |
| Realtime speed | `audio_duration / total_request_time` (the inverse of RTF) | × | higher |

- Percentiles use linear interpolation between closest ranks (the common
  `numpy.percentile` default).
- Per-category summaries include successful calls only; failures are listed in
  the report's Errors section.
- Non-WAV containers (for example `mp3`) have no duration parsed by the
  stdlib, so RTF is reported as `n/a`. Use `wav` / `pcm_s16le` for benchmark
  runs.

## TTFB grade heuristic

`green` ≤ 300 ms, `amber` ≤ 600 ms, `red` > 600 ms, applied to the **median**
TTFB. These thresholds are a convenience for conversational voice agents and
are **this project's heuristic**, not a Cartesia SLA or an official target.
State them as such whenever the grade is quoted.

## Run settings

- `--repeats N` runs each sentence N times and aggregates all measurements.
  For a stable number use `--repeats 3` or more.
- `--warmup N` sends N requests per sentence before recording, so connection
  setup and cold-start effects do not dominate the median. Warm-up calls still
  consume API characters.
- `--speed 1.0` (default) is recommended for benchmark runs: speed changes
  both audio duration and RTF, so compare runs only at the same speed.
- `--sample-rate 44100` with `container: wav`, `encoding: pcm_s16le` is the
  default output format.
- The HTTP client is `http.client` from the standard library: one new
  connection per call, no keep-alive reuse. That is deliberate — every call
  includes a fresh TLS handshake, which matches a cold request and is
  reproducible. Do not compare these numbers with a keep-alive benchmark from
  another tool.

## Offline mock mode (`--mode offline`)

The offline mode exists so CI and unit tests can run without an API key:

- Audio is a **synthetic tone** (sine wave gated per syllable), never a real voice.
- Timings are **simulated deterministically** from a SHA-256 hash of the text
  (TTFB 140–219 ms, RTF 0.20–0.29).
- Reports produced in this mode carry `"mode": "offline-mock"`,
  `"simulated": true`, a `disclaimer` field and a visible banner in Markdown.

Never quote offline numbers as Cartesia results. They only prove the pipeline
works.

## Environment disclosure

A report records the tool version, Python version, OS name, model id, voice
id, language, sample rate, speed, repeats and warm-up count. It does not record
your network location or hostname. When publishing a live report, also mention
the region of the machine that ran it (for example "Seoul, KR") and the time
(UTC) — both materially affect TTFB.

## Comparing runs

`ko-voice-bench compare` diffs two `report.json` files (baseline and candidate):

- Compared metrics: median/p95/mean TTFB, median total request time, median RTF,
  median realtime speed, and total audio seconds (informational).
- A metric is `same` when |Δ| ≤ max(`tolerance_ms`, |baseline| × `tolerance_pct` ÷ 100)
  (defaults: 3 ms and 2 %). RTF and realtime speed use the relative tolerance only.
  Otherwise the direction is `better`/`worse` — lower is better for latency and RTF,
  higher is better for realtime speed.
- The overall `verdict` follows the median TTFB direction: `improved`, `regressed` or
  `unchanged`. If one report is an offline mock and the other is live, the verdict is
  `not-comparable` and a warning is emitted.
- Warnings are also emitted when model id, voice id, language, sample rate, speed or the
  number of sentences differ between the two runs.
- Per-sentence values are medians over successful measurements, sorted by |Δ|.
- Charts (`report.svg`, `compare.svg`) are plain SVG with no dependencies; offline runs
  stay labelled `OFFLINE MOCK`.

## Suggested reporting template

```text
Model: sonic-3.6  Voice: <voice id>  Language: ko  Output: wav/pcm_s16le 44.1 kHz
Run: 2026-12-26, Seoul KR, Python 3.12, repeats=3, warmup=1
TTFB median / p95: 412 ms / 688 ms
RTF median: 0.31 (3.2× real time)
Sentences: 36 (6 per category, including edge), errors: 0
```

## What this tool does not measure

- Pronunciation quality or naturalness — that is a human listening review; the
  `focus` field in each sentence tells the reviewer what to listen for.
- End-to-end agent latency (STT + LLM + TTS). This tool measures the TTS call
  only.
- Server-side inference time separately from network time. TTFB includes both.
