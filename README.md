# NaamPsyche

**Empirical Indian Acoustic & Phonetic Brand-Naming Lab** — test candidate brand names through a closed-loop 6-region `TTS → ASR` Telephone Test, inspect letter-level pronunciation drift, score sound symbolism and regional risk, and auto-mutate weak spellings until they survive.

- **Live Public Demo (No Login):** https://naampsyche.vercel.app/
- **Hackathon Track:** `Open Initiative` — [Sarvam Year-End Hackathon](https://www.sarvam.ai/year-end-hackathon)
- **License:** [MIT](./LICENSE)
- **Sarvam SDK Developer Feedback:** [SARVAM_SDK_FEEDBACK.md](./SARVAM_SDK_FEEDBACK.md)

---

## Why NaamPsyche?

Founders, indie hackers, D2C builders, and creators usually shortlist brand names silently on a screen. In India's multilingual, voice-first market — phone calls, podcasts, WhatsApp voice notes, and regional accents — names with awkward consonant clusters (`Xyliq`, `Phyzix`, `Zephryx`) collapse when spoken aloud across Hindi, Tamil, Marathi, Telugu, Kannada, and Indian English.

**10-Second Demo Loop:**
1. Open **https://naampsyche.vercel.app/** and click **Try Xyliq vs Mithra** (or enter 1–5 names in **8kHz Phone Call** mode).
2. Listen to real regional audio from `bulbul:v4-flash` and inspect blind `saaras:v4` transcripts with letter-level red/green diff spans.
3. Click any weak regional cell for **Name Surgery** (edit one syllable and re-test just that voice), or click **Fix My Name** to let `sarvam-105b` propose phonetic mutations and automatically re-score the top `<=3` live.

---

## Architecture & Data Flow

```mermaid
flowchart LR
    U[Browser SPA<br/>React + Vite + Tailwind + shadcn/ui] -->|HTTPS same-origin| EDGE[Vercel CDN / FastAPI StaticFiles]
    EDGE -->|/assets/* & /| SPA[Static Vite Bundle]
    EDGE -->|/api/*| API[FastAPI ASGI<br/>api/index.py · backend/app/main.py]

    API --> RL[Per-IP Rate Limiter<br/>+ Daily Call Breaker]
    RL --> ORCH[AcousticOrchestrator<br/>asyncio.Semaphore 6 + SHA-1 Single-Flight LRU]

    ORCH -->|1. Carrier sentence| TTS[Sarvam bulbul:v4-flash<br/>6 Regional Personas · 8kHz mulaw / 16kHz wav]
    TTS -->|Pure-Python G.711 -> PCM16 WAV| AUD[Playable WAV<br/>Inline data URI on Vercel / /api/audio/sha1 in Docker]
    AUD -->|2. Blind translit, no keyterms| ASR[Sarvam saaras:v4<br/>mode=translit]
    ASR -->|3. Deterministic carrier strip<br/>+ Romanization-aware CER| SCORE[Survival Score & Diff Spans]

    ORCH -->|4. Sound symbolism & risk| PRISM[Sarvam sarvam-prism<br/>POST /v2/systemone]
    API -->|/api/fix-my-name| MUT[BoundedMutator<br/>Sarvam sarvam-105b · capped <=3 live re-tests]
    MUT --> ORCH
```

---

## Meaningful Sarvam AI Integration (4 Models)

| Sarvam Model | SDK Surface (`sarvamai>=0.1.52`) | Role in NaamPsyche | Key Implementation Detail |
|---|---|---|---|
| **`bulbul:v4-flash`** | `AsyncSarvamAI.text_to_speech.convert` | Synthesizes candidate names inside 4 regional carrier presets across 6 Indian languages | Locked 6-region persona panel (`shubh_hi_ecomm`, `gokul_ta_narration`, `ishita_mr_conversational`, `kavitha_te_conversation`, `chaitra_kn_conversation`, `simran_en_conversation`); supports **Clean Room** (`16 kHz WAV`, `pace=1.0`) and **8kHz Phone Call** (`8 kHz mulaw`, `pace=1.2`, pure-Python μ-law→PCM16 WAV decoding, labeled `8 kHz WAV` fallback) |
| **`saaras:v4`** | `AsyncSarvamAI.speech_to_text.transcribe` | Blind acoustic listener (`mode="translit"`) measuring what a human/ASR actually hears | `keyterms` is strictly omitted so ASR cannot cheat by biasing toward the candidate spelling; deterministic carrier stripping + Indic romanization-aware CER prevents false penalties on benign spelling variants (`aa`/`a`, `ee`/`i`, `th`/`t`) |
| **`sarvam-prism`** | `AsyncSarvamAI.decisions.create` | Evaluates Bouba-Kiki sound symbolism, category fit, accidental regional-meaning risk, and spellability | Returns calibrated probabilistic scores with explicit UI disclaimers (informational only — not legal/trademark clearance) |
| **`sarvam-105b`** | `AsyncSarvamAI.chat.completions_v2` | Generates phonetically resilient Indian-friendly spelling mutations (`Fix My Name`) | Uses `reasoning_effort="none"` for low latency; server strictly validates and hard-caps live re-tests at `<=3` candidates per request |

---

## Verification & Empirical Results

| Check Scope | Mode | Verified Result |
|---|---|---|
| Unit & integration test suite (`pytest`) | `OFFLINE` (mocked Sarvam client) | **40/40 passed** (carrier stripping, romanization CER, μ-law→PCM16 WAV, SHA-1 single-flight LRU, `402` zero-retry credit pause, `504` partial-cell isolation, rate limits, inline audio guard, Vercel ASGI entrypoint) |
| Static checks & frontend production build | `OFFLINE` | `ruff check backend api` PASS · `npx tsc --noEmit` PASS · `vite build` PASS · multi-stage Docker container smoke test PASS |
| 15-case evaluation suite (`backend/scripts/run_eval_set.py`) | `LIVE` (117/120 calls) + `OFFLINE_SIMULATED` | **15/15 strict pass**: resilient Indian names (`Vaayu`, `Khaata`, `Aarogya`, `Swara`) averaged **99.2%** vs awkward English names (`Zephryx`, `Qwikr`, `Phyzix`) at **51.3%** (**47.9-pt** separation); **100%** carrier stripping across 48 live clips; `Fix My Name` lifted `Phyzix` from **33.4%** → **76.7%** (`+43.3 pts`); simulated `504` returned `PARTIAL` and simulated `402` halted with `0` retries |
| Public HTTPS deployment (`https://naampsyche.vercel.app/`) | `DEPLOYED` (logged out, rev `46c6d10`) | `GET /api/health` (`LIVE`, `phone_8khz_mulaw`), `GET /api/presets` (4 presets, 6 voices), SPA & CDN assets (secret scan clean), live `Xyliq` 6-region Telephone Test (`COMPLETE`, 6/6 playable WAV clips) & live Name Surgery retest PASS; headless Chrome desktop (`1280×800`) & mobile (`390×844`) zero overflow / zero console errors / `Escape` drawer close PASS |

---

## Honest Disclosures & Known Limitations

- **Mode Badges (`LIVE` / `FIXTURE` / `FALLBACK` / `PARTIAL`):** Every run surfaces an explicit badge in the UI and API response. When `SARVAM_API_KEY` is unset, `GET /api/health` reports `FIXTURE` and the UI displays browser-generated fixture results; direct requests to `/api/telephone-test` (or other live run endpoints) reach the unconfigured client and return an authentication error (`HTTP 503`). If 8 kHz `mulaw` synthesis fails with a transient codec error, the pipeline falls back to labeled 8 kHz WAV (`FALLBACK`). If individual regional voices time out, surviving voices still render (`PARTIAL`) with per-cell retry.
- **Probabilistic Risk Disclaimer:** `sarvam-prism` Bouba-Kiki and regional-meaning risk outputs are probabilistic model estimates, **not** legal advice, trademark clearance, or IP India/MCA search.
- **Stateless Serverless Audio & Ephemeral Cache:** On Vercel Hobby Free, `INLINE_AUDIO_DATA_URI=true` embeds playable WAV clips directly as `data:audio/wav;base64,...` up to a cumulative inline-audio budget of `2,500,000` characters (`~2.5 MB` of base64 data URIs across cells, not a total HTTP response-size cap). Any clip that exceeds this cumulative inline-audio budget remains an `/api/audio/{sha1}` URL, which can return `HTTP 404` if routed to a different serverless instance without that in-memory cache entry. In Docker / single-instance mode (`INLINE_AUDIO_DATA_URI=false`), clips are served from the in-memory SHA-1 LRU cache at `/api/audio/{sha1}` and clear on process restart (re-run the test to regenerate audio URLs).
- **Rate Limits & Credit Protection:** Default caps are `IP_RATE_LIMIT_PER_10M=10` requests per client IP per 10 minutes for `/api/telephone-test` and `/api/name-surgery/retest`, a separate default cap of `4` requests per client IP per 10 minutes for `/api/fix-my-name` (not controlled by `IP_RATE_LIMIT_PER_10M`), and `MAX_UPSTREAM_CALLS_PER_DAY=600` upstream Sarvam calls per runtime instance, plus an automatic `HTTP 402` zero-retry credit pause latch.
- **AI Assistance & Open-Source Reuse:** Built solo with AI-assisted coding and manual architectural/verification review. Built on open-source libraries including FastAPI, Pydantic, httpx, `sarvamai`, React, Vite, Tailwind CSS, shadcn/ui, and Lucide icons. No proprietary datasets or scraped trademark databases are used.

---

## Local Development

### Prerequisites
- Python `3.12+`
- Node.js `22+` and `npm`
- A Sarvam AI API key (`SARVAM_API_KEY`) for `LIVE` mode (optional — app runs in `FIXTURE` mode without it)

### 1. Configure Environment
```bash
cp .env.example .env
# For LIVE mode: set SARVAM_API_KEY=... in .env (server-side only; never commit .env)
# For keyless FIXTURE previews: remove or clear SARVAM_API_KEY in .env (do not leave the placeholder value)
```

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `SARVAM_API_KEY` | For `LIVE` mode | *(unset → `FIXTURE`)* | Server-side Sarvam AI API subscription key |
| `PORT` | No | `7860` | Uvicorn listening port (Docker/local) |
| `MAX_UPSTREAM_CALLS_PER_DAY` | No | `600` | Daily upstream Sarvam call circuit breaker |
| `IP_RATE_LIMIT_PER_10M` | No | `10` | Per-IP 10-minute limit for Telephone Test & Name Surgery (does not change the `Fix My Name` default of `4`/10m) |
| `TRUST_PROXY_HEADERS` | No | `false` (`true` on Vercel) | Trust `X-Forwarded-For` behind reverse proxy |
| `INLINE_AUDIO_DATA_URI` | No | `false` (`true` on Vercel) | Embed WAV data URIs in JSON for stateless hosts |
| `GIT_SHA` | No | `dev` | Revision string exposed by `GET /api/health` |

### 2. Run Backend & Frontend
```bash
# Backend (Terminal 1)
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
(cd backend && ../.venv/bin/uvicorn app.main:app --reload --port 8000)

# Frontend (Terminal 2)
cd frontend
npm ci
npm run dev
```

### 3. Run Verification Checks
```bash
# Backend unit & integration tests (offline, zero API credits)
(cd backend && ../.venv/bin/pytest -q)

# Lint & TypeScript checks (install ruff once in a fresh venv)
.venv/bin/pip install ruff
.venv/bin/ruff check backend api
(cd frontend && npx tsc --noEmit && npm run build)
```

---

## Deployment

### Option A: Vercel Hobby Free (Production Host)
The repository includes [`vercel.json`](./vercel.json), [`api/index.py`](./api/index.py), and root [`requirements.txt`](./requirements.txt):
- **Framework Preset:** `Other` (`"framework": null` in `vercel.json`)
- **Build Command / Output:** `cd frontend && npm ci && npm run build` → `frontend/dist`
- **API Function:** `api/index.py` (Python 3.12 ASGI, `maxDuration: 60`, `includeFiles: backend/app/**`)
- **Manual Deploy Control:** `git.deploymentEnabled: false` prevents unexpected auto-deploys on push; trigger releases manually from Vercel Dashboard → **Deployments → Create Deployment**.
- Set `SARVAM_API_KEY` (and optional limits) in Vercel **Project Settings → Environment Variables**.

### Option B: Multi-Stage Docker Container (Host-Agnostic)
```bash
docker build --build-arg GIT_SHA=$(git rev-parse --short HEAD) -t naampsyche .
docker run --rm -p 7860:7860 -e SARVAM_API_KEY="$SARVAM_API_KEY" naampsyche
# Open http://localhost:7860
```

---

## Troubleshooting

- **App shows `FIXTURE` instead of `LIVE`:** Confirm `SARVAM_API_KEY` is set in `.env` (local) or host Environment Variables (Vercel/Docker) and check `GET /api/health`.
- **`HTTP 402` or credit pause message:** Your Sarvam credit balance is exhausted; NaamPsyche halts upstream retries immediately (`0` retries on `402`) to protect your account.
- **`HTTP 429` rate-limit message:** Wait for the `Retry-After` window (defaults: `10` requests per 10 minutes per IP for Telephone Test / Name Surgery via `IP_RATE_LIMIT_PER_10M`, and `4` requests per 10 minutes per IP for `Fix My Name` — changing `IP_RATE_LIMIT_PER_10M` does not alter the `Fix My Name` limit) or adjust `IP_RATE_LIMIT_PER_10M` / `MAX_UPSTREAM_CALLS_PER_DAY` for private instances.
- **Audio clip fails to play after server restart (Docker/local):** In-memory `/api/audio/{sha1}` entries reset on restart; re-run the Telephone Test to synthesize fresh clips.
- **Vercel Preview URL asks for login:** Vercel Hobby enables Vercel Authentication on Preview URLs by default; use the public Production URL (**https://naampsyche.vercel.app/**).
