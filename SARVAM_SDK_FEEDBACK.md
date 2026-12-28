# Sarvam AI SDK & API Developer Feedback (NaamPsyche)

**SDK Tested:** `sarvamai==0.1.52` (`AsyncSarvamAI`, Python 3.12)
**Models Used:** `bulbul:v4-flash`, `saaras:v4`, `sarvam-prism`, `sarvam-105b`
**Usage Context:** Closed-loop 6-region `TTS → ASR` telephony test (`hi-IN`, `ta-IN`, `mr-IN`, `te-IN`, `kn-IN`, `en-IN`), probabilistic brand-name scoring, and bounded phonetic mutation across >300 live API calls (166-call early-proof suite, 117-call 15-case evaluation suite, and Vercel Production live checks).

---

## What Worked Well

1. **Reliable Async Concurrency (`AsyncSarvamAI`):** In the 166-call early-proof script (`backend/scripts/run_ep_spikes.py`), the acoustic sweep (`EP-02`) and separate `sarvam-prism` calibration sweep (`EP-05`) each ran under `asyncio.Semaphore(4)` (with `EP-04` benchmarking width `4` vs `6` on 6 regional voices and width `6` for mutation cells). Separately, the 117-call evaluation run (`backend/scripts/run_eval_set.py`) exercised the production `AcousticOrchestrator` (`asyncio.Semaphore(6)`) running 6 regional `bulbul:v4-flash` → `saaras:v4` pipelines alongside `sarvam-prism`. All sweeps completed cleanly with **zero unexpected `429` or `5xx` failures**.
2. **Real Acoustic Separation with 8 kHz Telephony (`bulbul:v4-flash` + `saaras:v4` `mode="translit"`):** Combining 8 kHz `mulaw` synthesis at `pace=1.2` with blind Roman-script transliteration (`keyterms` omitted) produced a strong, reproducible **47.9-point survival spread** between Indian-friendly names (99.2% mean) and awkward English consonant clusters (51.3% mean) without synthetic audio degradation tricks.
3. **Fast, Calibrated Decisions (`sarvam-prism` `/v2/systemone`):** `sdk.decisions.create(model="sarvam-prism", ...)` returned fast, well-calibrated probabilities (0.05–0.17 regional risk on benign Indian names) that integrated cleanly alongside the speech pipeline.
4. **Low-Latency Non-Reasoning Chat (`sarvam-105b`):** Setting `reasoning_effort="none"` on `chat.completions_v2` kept mutation proposal latency snappy enough for an interactive web loop.

---

## Concrete Friction Points & Suggestions

### 1. `bulbul:v4-flash` `output_audio_codec="mulaw"` Container Predictability for Browsers
- **Observed behavior:** Requesting `output_audio_codec="mulaw"` at `8000` Hz produces telephony audio that browsers cannot reliably play directly in HTML5 `<audio>` elements, and callers must defensively detect whether decoded base64 bytes are raw G.711 μ-law frames or a RIFF-wrapped format-code-`7` WAV container before transcoding to PCM16 WAV (`backend/app/core/audio.py`).
- **Impact:** Required writing and unit-testing a custom pure-Python G.711 μ-law→PCM16 WAV decoder (`ulaw_to_pcm16_wav`) so the exact same audio clip could be both transcribed by `saaras:v4` and played in Chrome/Safari/Firefox.
- **Suggestion:** Document the exact container/header contract for every `output_audio_codec` option in `text_to_speech.convert` docs, or offer a browser-playable `8kHz` telephony-filtered PCM WAV option.

### 2. Benign Indic Transliteration Orthography Variance in `saaras:v4` (`mode="translit"`)
- **Observed behavior:** Across the 6 regional languages, `saaras:v4` (`mode="translit"`) alternates standard Romanization conventions (e.g. `aa`/`a`, `ee`/`i`, `oo`/`u`, `th`/`t`, `sh`/`s`) for acoustically identical pronunciations.
- **Impact:** Naive character edit distance (CER) would unfairly penalize valid Indian names like `Shreeji`/`Shriji` or `Kaavya`/`Kavya`. We built a dedicated Indic romanization normalizer (`backend/app/core/scoring.py`) so benign spelling variants score 100% while true phonetic drift (`Xyliq` → `Sailik`, `Phyzix` → `five six`) stays clearly flagged.
- **Suggestion:** Document the canonical Romanization style expected from `mode="translit"`, or provide an optional canonicalized/phonetic transliteration flag.

### 3. Asymmetric Speaker ID Suffixes on `bulbul:v4-flash`
- **Observed behavior:** While locking our 6 regional personas in `sarvamai==0.1.52`, we noticed inconsistent naming suffixes across languages:
  - `ishita_mr_conversational` (`_conversational`)
  - `kavitha_te_conversation`, `chaitra_kn_conversation`, `simran_en_conversation` (`_conversation`)
- **Impact:** Minor integration friction when wiring regional presets programmatically; guessing `_conversational` vs `_conversation` causes validation errors until discovered experimentally.
- **Suggestion:** Standardize speaker ID suffixes across languages and expose a typed enum or `text_to_speech.list_speakers(model=...)` discovery helper in the Python SDK.

### 4. Strict Character-Constraint Enforcement on `sarvam-105b` (`chat.completions_v2`)
- **Observed behavior:** In evaluation case `C07` (`backend/scripts/run_eval_set.py`), when prompting `sarvam-105b` (`reasoning_effort="none"`) to generate phonetically resilient mutations avoiding `x/q/z/ph`, it proposed `Fixix` for `Phyzix` (survival still improved from `33.4%` → `76.7%`, `+43.3 pts`, though `'x'` appeared in the output).
- **Impact:** Required strict server-side regex/length validation and fallback guards around LLM output before spending live TTS/ASR re-test calls.
- **Suggestion:** Support grammar/regex-constrained JSON Schema structured outputs (`response_format={"type": "json_schema", ...}`) on `chat.completions_v2` so hard formatting and character constraints are enforced at decode time.

### 5. Programmatic Credit / Quota Visibility
- **Observed behavior:** Tracking remaining Sarvam Indus credits during bounded evaluation sweeps required manually refreshing the web creator studio dashboard; there was no response header or lightweight SDK endpoint to query remaining credits programmatically.
- **Impact:** We built a local `DailyCallBreaker` + `HTTP 402` zero-retry credit-pause latch (`backend/app/clients/sarvam.py`) as a defensive guardrail.
- **Suggestion:** Include remaining credit/quota metadata in response headers (or expose a lightweight `account.get_balance()` endpoint) so production apps can warn or degrade gracefully before hitting `HTTP 402`.
