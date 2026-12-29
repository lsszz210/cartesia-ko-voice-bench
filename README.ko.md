# cartesia-ko-voice-bench

[Cartesia Sonic](https://cartesia.ai) 한국어 TTS의 **지연시간과 발음 품질을
점검하는 벤치마크 도구**와, 웹·전화용 **실시간 음성 에이전트 스타터 킷**입니다.
Python 표준 라이브러리만으로 동작합니다.

> **비공식 커뮤니티 프로젝트입니다.** Cartesia, Inc.와 제휴·보증 관계가 없습니다.
> "Cartesia", "Sonic"은 Cartesia, Inc.의 상표입니다. 이 도구로 만든 수치는 모두
> 사용자의 네트워크에서 측정한 값입니다.

[English README](README.md)

## 포함된 것

- **한국어 테스트 문장 36개** — 한국어 TTS가 가장 자주 실수하는 유형을 모았습니다:
  숫자·단위, 날짜, 영문 혼용(외래어), 존댓말·구어체, 긴 문장, 통화·단위·버전 혼용 엣지케이스
  (`bench/data/sentences.ko.json`).
- **TTFB / 전체 응답 / RTF 측정** — Cartesia `/tts/bytes`(와 스트리밍 첫 청크
  지연을 위한 `/tts/sse`)를 직접 호출합니다.
- **오프라인 모의 모드** — API 키 없이 CI·단위 테스트 100% 통과. 모의 리포트에는
  `OFFLINE MOCK` 배너와 `"simulated": true`가 붙어 실제 측정값과 섞이지 않습니다.
- **Markdown + JSON + SVG 리포트** — 전체 및 카테고리별 요약, 카테고리별 TTFB 막대 차트.
- **기준선 대비 비교(`compare`)** — 두 `report.json`을 비교해 지표별 `better/worse/same`
  판정, 카테고리·문장별 변화량, 비교 차트를 만듭니다.
- **스타터 킷** — 빠른 시작 예제, SSE 스트리밍 예제, API 키를 서버에만 두는
  로컬 웹 음성 에이전트 UI.
- **런타임 의존성 0** (Python 3.11+), MIT 라이선스, CI 비밀값·개인정보 스캔.

## 빠른 시작 (API 키 없이)

```bash
git clone https://github.com/lsszz210/cartesia-ko-voice-bench.git
cd cartesia-ko-voice-bench

python3 -m bench validate          # 36문장 데이터셋 검증
python3 -m bench list              # 문장·카테고리 보기
python3 -m bench run --mode offline --out-dir reports/offline-demo
```

`--mode offline`은 결정적인 톤(사람 목소리 아님)을 만들고 지연시간을 가정값으로
계산합니다. 데이터셋 → 클라이언트 → 지표 → 리포트까지 파이프라인 전체를 연습합니다.

```text
mode: offline-mock  measured: 36/36  errors: 0
median ttfb: 181.5 ms  |  median rtf: 0.294  |  median grade: green
NOTE: offline mock run — synthetic audio and simulated timings (not an API measurement).
md: reports/offline-demo/report.md
json: reports/offline-demo/report.json
```

## 실제 API 벤치마크

```bash
export CARTESIA_API_KEY=...        # 환경 변수에서만 읽습니다
export CARTESIA_VOICE_ID=...       # 보이스 ID는 https://play.cartesia.ai/voices 에서 확인

python3 -m bench run \
  --mode live \
  --model sonic-3.6 \
  --language ko \
  --repeats 2 --warmup 1 \
  --out-dir reports/live-$(date +%F)
```

| 옵션 | 기본값 | 설명 |
| --- | --- | --- |
| `--mode` | `offline` | `offline`(모의) 또는 `live`(Cartesia API) |
| `--repeats` | `1` | 문장당 측정 횟수 (안정적인 중앙값은 3회 이상 권장) |
| `--warmup` | `0` | 측정 전에 보내는 예비 호출 수 |
| `--category` | 전체 | `numbers,dates,loanwords,honorifics,long,edge` (반복·쉼표 구분 가능) |
| `--sentence` | 전체 | 문장 id로 선택, 예: `--sentence num_01` |
| `--limit` | 전체 | 앞에서 N문장만 실행 |
| `--speed` | `1.0` | 합성 속도 (비교 시 1.0 유지) |
| `--sample-rate` | `44100` | 출력 샘플레이트 (WAV, `pcm_s16le`) |
| `--out-dir` | `reports/latest` | `report.md`, `report.json`, `report.svg` 저장 위치 |
| `--api-key-env` | `CARTESIA_API_KEY` | 키가 담긴 환경 변수 이름 |
| `--formats` | `md,json` | 생성할 리포트 형식: `md,json,svg` |

`--api-url`, `--cartesia-version`, `--model`은 `CARTESIA_API_URL`,
`CARTESIA_VERSION`, `CARTESIA_MODEL_ID` 환경 변수로도 지정할 수 있습니다.

### 두 실행 비교 (기준선 vs 후보)

모델·보이스·속도를 바꾸기 전후의 `report.json`을 비교합니다:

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

`compare`는 기본 허용 오차 `max(3 ms, 기준값의 2%)`로 지표를
`better` / `worse` / `same`으로 분류하고, 카테고리별 중앙값 변화와 변화가 큰
문장 12개, 한쪽에만 있는 문장 목록을 보여 줍니다. 모의 실행과 실제 실행을
섞어 비교하면 `not-comparable`로 표시합니다. 옵션은 `--tolerance-ms`,
`--tolerance-pct`, `--formats md,json,svg`입니다.

### 지표 정의

- **TTFB** — 요청을 보낸 뒤 첫 오디오 바이트를 읽을 때까지의 시간.
- **전체 응답** — 응답 본문 전체를 다 받을 때까지의 시간(네트워크 전송 포함).
- **RTF** — 전체 응답 시간 ÷ 오디오 길이. 낮을수록 빠르며 1.0 미만이면 실시간보다 빠릅니다.
- **실시간 배속** — 오디오 길이 ÷ 전체 응답 시간(×).
- **TTFB 등급** — 중앙값 기준 `green` ≤ 300 ms, `amber` ≤ 600 ms, `red` > 600 ms.
  대화형 에이전트를 위한 이 프로젝트의 경험 기준이며 **Cartesia의 SLA가 아닙니다**.

자세한 측정 절차와 보고 양식은 [docs/methodology.md](docs/methodology.md)에 있습니다.

## 한국어 테스트 문장

`bench/data/sentences.ko.json` — 6개 카테고리 × 6문장 = 36문장:

| 카테고리 | 수 | 점검 포인트 | 예시 |
| --- | ---: | --- | --- |
| `numbers` | 6 | 쉼표 금액, 큰 수, `~` 범위, 전화번호, 소수, 호선·출구 | `오늘 특가는 15,900원이고, 48% 할인된 가격이에요.` |
| `dates` | 6 | 연·월·일·요일·시각, 하이픈 날짜, 해 넘어가는 마감일 | `2026년 12월 26일 토요일 오전 10시 30분에 시작해요.` |
| `loanwords` | 6 | 영문 약어, 브랜드 표기, 영·한 혼용, `$` 가격 | `이 API는 실시간 TTS와 STT를 모두 지원하고, WebSocket 연결도 가능해요.` |
| `honorifics` | 6 | 존댓말 의문문, 격식체, 구어체, 감사·요청 | `혹시 시간 괜찮으실 때 잠깐 통화 가능하실까요?` |
| `long` | 6 | 100자 이상 긴 문장의 호흡·강조·문장 끝 억양 | `아침에 일어나면 가장 먼저 따뜻한 물 한 잔을 마시고, …` |
| `edge` | 6 | 통화 기호(`₩`, `US$`), 퍼센트·분수, 콜론 시각, 영문 코드·제품명, `A/S`와 대표번호 | `가격은 ₩29,900원이고, 해외 배송은 US$24.99에요.` |

문장마다 `id`, `category`, `text`, `focus`(사람이 들어 볼 항목), `tags`가 있습니다.
문장 추가 방법은 [CONTRIBUTING.md](CONTRIBUTING.md)를 참고하세요.

## 음성 에이전트 스타터 킷

| 예제 | 설명 |
| --- | --- |
| [`examples/quickstart_bytes.py`](examples/quickstart_bytes.py) | 문장 하나 → `/tts/bytes` → `out/quickstart.wav`, TTFB·RTF 출력 |
| [`examples/stream_sse.py`](examples/stream_sse.py) | 문장 하나 → `/tts/sse` 스트리밍 → 첫 오디오 청크 지연 측정, WAV 저장 |
| [`examples/voice_agent_web/`](examples/voice_agent_web/) | 로컬 웹 UI: 한국어 입력 → 서버가 Cartesia 호출 → 오디오 재생, TTFB 표시 |

```bash
export CARTESIA_API_KEY=...  CARTESIA_VOICE_ID=...
python examples/quickstart_bytes.py "안녕하세요, 테스트입니다." out/hello.wav
python examples/stream_sse.py "안녕하세요, 스트리밍 테스트입니다." out/stream.wav
python examples/voice_agent_web/server.py --port 8765   # http://127.0.0.1:8765
```

웹 스타터는 로컬호스트에만 열리고, 요청 본문 16 KB·문장 500자로 제한하며,
API 키를 브라우저로 보내지 않습니다. 시작용 코드이므로 외부에 공개하기 전에
인증·TLS·요청 제한을 꼭 추가하세요.

**전화 에이전트**(Twilio Media Streams, STT → LLM → TTS, μ-law 8 kHz) 구성은
[docs/voice-agent-starter.md](docs/voice-agent-starter.md)에 정리했습니다.

## 명령으로 설치

```bash
pip install -e .          # 런타임 의존성 없음
ko-voice-bench validate
ko-voice-bench run --mode offline --limit 3 --sample-rate 16000
```

설치하지 않아도 저장소 루트에서 `python3 -m bench ...`로 바로 실행됩니다.

## 저장소 구성

```text
bench/
  cli.py         CLI: run / compare / list / validate
  client.py      표준 라이브러리 Cartesia 클라이언트 (/tts/bytes, /tts/sse), TTFB·전체 시간 측정
  corpus.py      데이터셋 스키마 검증·필터
  metrics.py     백분위, RTF, 실시간 배속, TTFB 등급
  mock.py        결정적 오프라인 모의 합성기
  runner.py      벤치마크 실행·리포트 조립
  report.py      Markdown + JSON 렌더링
  chart.py       의존성 없는 SVG 막대 차트 (리포트·비교)
  compare.py     기준선 대비 비교 계산 + Markdown/JSON/SVG 출력
  redact.py      로그·오류용 API 키 마스킹
  wavutil.py     WAV 길이 파싱 / PCM → WAV
  data/sentences.ko.json
examples/        빠른 시작, SSE 스트리밍, 로컬 웹 음성 에이전트
docs/            methodology.md, voice-agent-starter.md
scripts/         scan_secrets.py (CI 비밀값·개인정보 스캔)
tests/           unittest 모음 (오프라인, 로컬 HTTP 스텁 포함)
```

## 보안·개인정보

- API 키는 `CARTESIA_API_KEY`(또는 `--api-key-env`) 환경 변수에서만 읽고,
  설정 객체의 `repr()`에서 제외되며, 오류 메시지는 출력·리포트 작성 전에
  `bench.redact.redact`로 마스킹됩니다.
- `scripts/scan_secrets.py`가 저장소에서 API 키 형태, 개인키, 이메일, 한국
  전화번호, 사업자등록번호, 주민등록번호를 검사합니다. 푸시할 때마다 CI에서 돕니다.
- CI는 `permissions: contents: read`만 사용하고 아티팩트를 업로드하지 않습니다.
- 텔레메트리·분석 도구 없음. 사용자가 지정한 API 주소 외에는 아무 곳에도 보내지 않습니다.
- 리포트에 API 키나 요청 헤더를 남기지 않습니다.

## 설계 참고

공개된 관련 오픈소스를 구조와 범위 참고용으로만 살펴봤습니다(코드 복사 없음).

- [`cartesia-ai/cartesia-python`](https://github.com/cartesia-ai/cartesia-python) — 공식 클라이언트, `/tts/bytes`·`/tts/sse` 요청 형식 확인
- [`ai-ng/swift`](https://github.com/ai-ng/swift) — Cartesia 기반 음성 어시스턴트
- [`livekit-examples/cartesia-voice-agent`](https://github.com/livekit-examples/cartesia-voice-agent) — 음성 파이프라인 에이전트 예제

이 저장소가 다르게 잡은 점: 의존성 0, TTFB 우선 측정, 재현 가능한 한국어 문장 셋,
그리고 API 키 없이도 CI가 돌도록 명시적으로 표시되는 오프라인 모드입니다.

## 개발

```bash
python3 scripts/scan_secrets.py .
python3 -m unittest discover -s tests -v
python3 -m bench run --mode offline --limit 3 --sample-rate 16000 --out-dir /tmp/bench-smoke
```

[CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [CHANGELOG.md](CHANGELOG.md)

## 라이선스

MIT © 2026 Sangseon Lee (Human API Lab). [LICENSE](LICENSE)
