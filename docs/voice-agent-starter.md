# Realtime voice-agent starter (web / phone)

The `examples/` folder holds the smallest useful pieces of a Korean realtime
voice agent backed by Cartesia Sonic.

| File | What it does | Needs API key |
| --- | --- | --- |
| `examples/quickstart_bytes.py` | One sentence → `/tts/bytes` → WAV file, prints TTFB / RTF | yes |
| `examples/stream_sse.py` | One sentence → `/tts/sse` → measures first-chunk latency, writes WAV | yes |
| `examples/voice_agent_web/server.py` + `index.html` | Localhost browser UI that plays Korean sentences; the key stays on the server | yes |

All three use [`bench.client.CartesiaClient`](../bench/client.py), so the
latency numbers they print are measured the same way as the benchmark.

## Web starter in 3 commands

```bash
export CARTESIA_API_KEY=...
export CARTESIA_VOICE_ID=...
python examples/voice_agent_web/server.py --port 8765
# then open http://127.0.0.1:8765
```

The browser sends `POST /api/tts` with `{"text": "..."}`. The server checks
the size (≤16 KB body, ≤500 characters), calls Cartesia, and returns
`audio/wav` with `X-TTS-TTFB-Ms`, `X-TTS-Total-Ms` and `X-Audio-Seconds`
headers. API errors are redacted before they are sent back.

The starter binds `127.0.0.1` only and has no authentication or rate limiting.
Add those (and TLS) before putting it behind a public address.

## Turning it into a phone agent

A telephone agent has three legs: **STT → LLM → TTS**, connected by a media
stream. Cartesia Sonic covers the TTS leg (and Cartesia also offers an STT API
and the Line voice-agent SDK). A typical architecture with Twilio:

```text
Caller ──PSTN──▶ Twilio number
                   │  Media Streams (WebSocket, μ-law 8 kHz audio)
                   ▼
            Your WebSocket bridge (public WSS URL)
                   │  1. buffer caller audio frames
                   │  2. STT  ──▶ text
                   │  3. LLM  ──▶ short Korean reply
                   │  4. Cartesia TTS (streaming) ──▶ PCM / μ-law audio frames
                   ▼
            Twilio Media Streams ◀── outbound audio frames ──▶ Caller
```

Practical notes:

- **Latency budget**: for a natural turn, aim for first audio (TTFB) within a
  few hundred milliseconds after the LLM reply starts. Use the streaming
  endpoint (`/tts/sse` or WebSocket) rather than waiting for a whole file.
- **Audio format**: Twilio Media Streams expects μ-law 8 kHz. Cartesia
  supports `ulaw`/`mu-law` output; if you stream PCM instead, transcode to
  μ-law 8 kHz before sending frames to Twilio.
- **Language**: send `language: "ko"` (`CartesiaConfig.language`) so Korean
  numbers and dates are normalised in Korean.
- **Long-running connections**: the WebSocket/SSE variants keep a context so
  you can send sentences incrementally as the LLM generates them.
- **Public URL**: Twilio must reach your bridge over the public internet
  (for example a small server on a cloud VM with a TLS-terminated WSS
  endpoint). The localhost web starter is not reachable from Twilio.

Reference implementations to read before building the phone bridge:

- [`cartesia-ai/cartesia-python`](https://github.com/cartesia-ai/cartesia-python) — official Python SDK (WebSocket contexts, streaming)
- [`cartesia-ai/line`](https://github.com/cartesia-ai/line) — Cartesia Line voice-agent SDK
- [`livekit-examples/cartesia-voice-agent`](https://github.com/livekit-examples/cartesia-voice-agent) — voice pipeline agent example

## Korean-specific tips

- Keep `speed` at 1.0 while evaluating; if the result is too slow for the
  format, apply a pitch-preserving time-stretch afterwards instead of baking a
  high speed into synthesis.
- Read the `focus` field of each package sentence (`bench/data/sentences.ko.json`)
  aloud with a reviewer: numbers, dates, loanwords and honorific endings are
  where Korean TTS most often slips.
- Test with real device audio (phone speaker / headset), not only desktop
  speakers.
