# Web voice-agent starter (local)

A two-file starter that turns typed Korean text into speech with Cartesia Sonic:

- `server.py` — stdlib HTTP server. Keeps `CARTESIA_API_KEY` on the server and
  proxies `POST /api/tts` to Cartesia `/tts/bytes`.
- `index.html` — browser UI: type a sentence, press **말하기**, hear the audio.

## Run

```bash
export CARTESIA_API_KEY=...
export CARTESIA_VOICE_ID=...
python examples/voice_agent_web/server.py --port 8765
# open http://127.0.0.1:8765
```

Optional environment variables: `CARTESIA_MODEL_ID` (default `sonic-3.6`),
`CARTESIA_LANGUAGE` (default `ko`), `CARTESIA_VERSION`, `CARTESIA_API_URL`.

## What is intentionally minimal

- Binds `127.0.0.1` by default; no authentication and no rate limiting.
- Request body capped at 16 KB; text capped at 500 characters.
- Returns latency headers `X-TTS-TTFB-Ms`, `X-TTS-Total-Ms`, `X-Audio-Seconds`.
- API errors are redacted before they are returned to the browser.

For a telephone agent (Twilio / Media Streams, WebSocket streaming, STT + LLM
turns), see [`docs/voice-agent-starter.md`](../../docs/voice-agent-starter.md).
