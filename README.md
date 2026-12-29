# cartesia-ko-voice-bench

Korean TTS **latency and pronunciation benchmark** for [Cartesia Sonic](https://cartesia.ai),
plus a tiny **realtime voice-agent starter kit** (web / phone notes) — built with the
Python standard library only.

> **Unofficial community project.** Not affiliated with or endorsed by Cartesia, Inc.
> "Cartesia" and "Sonic" are trademarks of Cartesia, Inc. All numbers you produce with
> this tool are your own measurements on your own network.

[한국어 안내는 README.ko.md](README.ko.md)

## What you get

- **36 Korean test sentences** covering the things Korean TTS gets wrong most often:
  numbers/units, dates, English–Korean code-switching, honorific/spoken register,
  long-form prosody, and mixed currency/unit/version/code edge cases (`bench/data/sentences.ko.json`).
- **TTFB / total latency / RTF measurement** against Cartesia `/tts/bytes`
  (and `/tts/sse` for first-chunk streaming latency).
- **Offline mock mode** — no API key needed. CI and unit tests run 100% offline.
  Mock reports are labelled `OFFLINE MOCK` with `"simulated": true` so they can
  never be mistaken for real API numbers.
- **Markdown + JSON + SVG reports** with overall and per-category summaries and a
  dependency-free TTFB bar chart.
- **Baseline comparison (`compare`)** — diff two `report.json` files into per-metric
  `better`/`worse`/`same` verdicts, per-category and per-sentence deltas, and a comparison chart.
- **Starter kit** — quickstart, streaming example, and a localhost web voice-agent UI
  where the API key stays server-side.
- **Zero runtime dependencies** (Python 3.11+), MIT license, secret/PII scan in CI.

## Quick start (no API key)

```bash
git clone https://github.com/lsszz210/cartesia-ko-voice-bench.git
cd cartesia-ko-voice-bench

python3 -m bench validate          # sanity-check the 36-sentence dataset
python3 -m bench list              # show sentences and categories
python3 -m bench run --mode offline --out-dir reports/offline-demo
```

`--mode offline` synthesizes a deterministic tone (not a voice) and simulates the
timings. It exercises the whole pipeline: corpus → client → metrics → report.

```text
mode: offline-mock  measured: 36/36  errors: 0
median ttfb: 181.5 ms  |  median rtf: 0.294  |  median grade: green
NOTE: offline mock run — synthetic audio and simulated timings (not an API measurement).
md: reports/offline-demo/report.md
json: reports/offline-demo/report.json
```

## Live benchmark

```bash
export CARTESIA_API_KEY=...        # read from the environment only
export CARTESIA_VOICE_ID=...       # find voice ids at https://play.cartesia.ai/voices

python3 -m bench run \
  --mode live \
  --model sonic-3.6 \
  --language ko \
  --repeats 2 --warmup 1 \
  --out-dir reports/live-$(date +%F)
```

Useful flags:

| Flag | Default | Meaning |
| --- | --- | --- |
| `--mode` | `offline` | `offline` (mock) or `live` (Cartesia API) |
| `--repeats` | `1` | Measurements per sentence (use ≥3 for stable medians) |
| `--warmup` | `0` | Unrecorded calls per sentence before measuring |
| `--category` | all | Repeatable / comma-separated: `numbers,dates,loanwords,honorifics,long,edge` |
| `--sentence` | all | Repeatable sentence id, e.g. `--sentence num_01` |
| `--limit` | all | Take only the first N sentences |
| `--speed` | `1.0` | Synthesis speed (keep at 1.0 when comparing runs) |
| `--sample-rate` | `44100` | Output sample rate (WAV, `pcm_s16le`) |
| `--out-dir` | `reports/latest` | Where `report.md`, `report.json` and `report.svg` are written |
| `--api-key-env` | `CARTESIA_API_KEY` | Name of the environment variable holding the key |
| `--formats` | `md,json` | Report formats to write: `md,json,svg` |

`--api-url`, `--cartesia-version` and `--model` can also come from the
`CARTESIA_API_URL`, `CARTESIA_VERSION` and `CARTESIA_MODEL_ID` environment variables.

### Compare two runs (baseline vs candidate)

Use `compare` before and after a model, voice or speed change:

```bash
python3 -m bench run --mode live --voice <old> --out-dir reports/base
python3 -m bench run --mode live --voice <new> --out-dir reports/cand
python3 -m bench compare \
  --baseline reports/base/report.json \
  --candidate reports/cand/report.json \
  --out-dir reports/compare
```

```text
verdict: improved
median ttfb: 198.4 ms -> 171.2 ms (-27.2 ms)  direction=better
md: reports/compare/compare.md
json: reports/compare/compare.json
svg: reports/compare/compare.svg
```

By default a metric is `same` when |Δ| ≤ max(3 ms, 2 % of baseline); otherwise it is
`better`/`worse` in the preferred direction (lower is better, except realtime speed).
The report lists per-category medians, the 12 largest per-sentence changes, and
sentences present in only one report. Comparing a mock run with a live run is flagged
`not-comparable`. Options: `--tolerance-ms`, `--tolerance-pct`, `--formats md,json,svg`.

### What the report looks like

```markdown
# Korean TTS benchmark report — Cartesia Sonic (`sonic-3.6`)

| Field | Value |
| --- | --- |
| Mode | `live` |
| Sentences measured | 36 / 36 |
| Errors | 0 |

## Overall

| Metric | Mean | Median | p95 | Min | Max |
| --- | ---: | ---: | ---: | ---: | ---: |
| TTFB (ms) | ... | ... | ... | ... | ... |
| Total request (ms) | ... | ... | ... | ... | ... |
| Audio duration (s) | ... | ... | ... | ... | ... |
| RTF (synthesis ÷ audio) | ... | ... | ... | ... | ... |
| Realtime speed (audio ÷ synthesis, ×) | ... | ... | ... | ... | ... |

## By category
| Category | n | TTFB median (ms) | TTFB p95 (ms) | RTF median | Audio total (s) | Median grade |
...
```

Definitions (full details in [docs/methodology.md](docs/methodology.md)):

- **TTFB** — request sent → first audio byte read.
- **RTF** — total request time ÷ audio duration (lower is better; `< 1.0` is faster than real time).
- **Realtime speed** — audio duration ÷ total request time.
- **TTFB grade** — `green` ≤ 300 ms, `amber` ≤ 600 ms, `red` > 600 ms on the median.
  This is a heuristic for conversational agents, **not** a Cartesia SLA.

## Korean test corpus

`bench/data/sentences.ko.json` — 36 sentences, 6 per category:

| Category | Count | What it stresses | Example |
| --- | ---: | --- | --- |
| `numbers` | 6 | Comma amounts, 큰 수, `~` ranges, phone numbers, decimals, line/exit numbers | `오늘 특가는 15,900원이고, 48% 할인된 가격이에요.` |
| `dates` | 6 | Full dates, weekday/time, hyphenated dates, year rollover | `2026년 12월 26일 토요일 오전 10시 30분에 시작해요.` |
| `loanwords` | 6 | English–Korean code-switching, acronyms, brand names, `$` prices | `이 API는 실시간 TTS와 STT를 모두 지원하고, WebSocket 연결도 가능해요.` |
| `honorifics` | 6 | Polite endings, questions, spoken/casual register | `혹시 시간 괜찮으실 때 잠깐 통화 가능하실까요?` |
| `long` | 6 | Breathing, emphasis, sentence-final intonation over 100+ characters | `아침에 일어나면 가장 먼저 따뜻한 물 한 잔을 마시고, …` |
| `edge` | 6 | Currency symbols (`₩`, `US$`), percent/fraction/multiple, colon times, uppercase codes & product names, `A/S` and support numbers | `가격은 ₩29,900원이고, 해외 배송은 US$24.99에요.` |

Each entry has an `id`, `category`, `text`, `focus` (what a human listener should
judge) and `tags`. See [CONTRIBUTING.md](CONTRIBUTING.md) to add sentences.

## Voice-agent starter kit

| Example | Description |
| --- | --- |
| [`examples/quickstart_bytes.py`](examples/quickstart_bytes.py) | One sentence → `/tts/bytes` → `out/quickstart.wav`, prints TTFB and RTF |
| [`examples/stream_sse.py`](examples/stream_sse.py) | One sentence → `/tts/sse` streaming → measures first audio chunk, writes WAV |
| [`examples/voice_agent_web/`](examples/voice_agent_web/) | Localhost web UI: type Korean text → server-side Cartesia call → audio player, with live TTFB meter |

```bash
export CARTESIA_API_KEY=...  CARTESIA_VOICE_ID=...
python examples/quickstart_bytes.py "안녕하세요, 테스트입니다." out/hello.wav
python examples/stream_sse.py "안녕하세요, 스트리밍 테스트입니다." out/stream.wav
python examples/voice_agent_web/server.py --port 8765   # http://127.0.0.1:8765
```

The web starter binds localhost, caps requests at 16 KB / 500 characters, and
never sends the API key to the browser. It is a starter, not a hardened server:
add authentication, TLS and rate limiting before exposing it.

For a **phone agent** (Twilio Media Streams, STT → LLM → TTS, μ-law 8 kHz) see
[docs/voice-agent-starter.md](docs/voice-agent-starter.md).

## Install as a command

```bash
pip install -e .          # no runtime dependencies
ko-voice-bench validate
ko-voice-bench run --mode offline --limit 3 --sample-rate 16000
```

Without installing you can always run `python3 -m bench ...` from the repository root.

## Repository layout

```text
bench/
  cli.py         CLI: run / compare / list / validate
  client.py      stdlib Cartesia client (/tts/bytes, /tts/sse), TTFB + total timing
  corpus.py      dataset schema validation and filtering
  metrics.py     percentiles, RTF, realtime speed, TTFB grade
  mock.py        deterministic offline synthesizer
  runner.py      benchmark orchestration and report assembly
  report.py      Markdown + JSON rendering
  chart.py       dependency-free SVG bar charts (report + comparison)
  compare.py     baseline-vs-candidate comparison, Markdown/JSON/SVG output
  redact.py      API-key masking for logs and errors
  wavutil.py     WAV duration parsing / PCM → WAV
  data/sentences.ko.json
examples/        quickstart, SSE streaming, localhost web voice-agent starter
docs/            methodology.md, voice-agent-starter.md
scripts/         scan_secrets.py (CI secret/PII scan)
tests/           unittest suite (offline; includes a local HTTP stub for the client)
```

## Security & privacy

- The API key is read from `CARTESIA_API_KEY` (or `--api-key-env`), is excluded
  from `repr()` of the config object, and is redacted from every error message
  before it is printed or written to a report.
- `scripts/scan_secrets.py` scans the repository for API-key shapes, private
  keys, emails, Korean phone numbers, business registration numbers and resident
  registration numbers. It runs in CI on every push.
- CI uses `permissions: contents: read` and uploads no artifacts.
- No telemetry, no analytics, no data sent anywhere except the API URL you configure.
- Reports never include the API key or request headers.

## Prior art & design notes

Before writing this, a few public projects were reviewed for structure and
scope (nothing was copied):

- [`cartesia-ai/cartesia-python`](https://github.com/cartesia-ai/cartesia-python) —
  official client; used to confirm the `/tts/bytes` and `/tts/sse` request shapes.
- [`ai-ng/swift`](https://github.com/ai-ng/swift) — fast voice assistant built on Cartesia.
- [`livekit-examples/cartesia-voice-agent`](https://github.com/livekit-examples/cartesia-voice-agent) —
  voice pipeline agent example.

Design choices that differ from those projects: zero dependencies, TTFB-first
measurement, a reproducible Korean corpus, and an explicitly-labelled offline
mode so CI never needs a key.

## Development

```bash
python3 scripts/scan_secrets.py .
python3 -m unittest discover -s tests -v
python3 -m bench run --mode offline --limit 3 --sample-rate 16000 --out-dir /tmp/bench-smoke
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and [CHANGELOG.md](CHANGELOG.md).

## License

MIT © 2026 Sangseon Lee (Human API Lab). See [LICENSE](LICENSE).
