"""Day-1 Sarvam API Early Proof suite (EP-01 through EP-05).

Validates model access, codec handoff (mulaw -> PCM16 WAV), 6-region TTS->ASR
CER separation, bounded async concurrency, and sarvam-prism calibration within
strict call and credit stop rules.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import io
import json
import os
import re
import struct
import time
import wave
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from sarvamai import AsyncSarvamAI
from sarvamai.core.api_error import ApiError

# Locked 6-region bulbul:v4-flash persona catalog (verified in sarvamai==0.1.52)
REGION_VOICES: list[dict[str, str]] = [
    {
        "lang": "hi-IN",
        "label": "Hindi",
        "speaker": "shubh_hi_ecomm",
        "carrier": "हमारा नया ऐप {name} है",
        "prefix_re": r"^(?:hamara|hamari|hamaara|mera)?\s*(?:naya|nayi)?\s*(?:app|aap|ep)\s+",
        "suffix_re": r"(?:\s+(?:hai|hain|he))+$",
    },
    {
        "lang": "ta-IN",
        "label": "Tamil",
        "speaker": "gokul_ta_narration",
        "carrier": "எங்கள் புதிய ஆப் {name} ஆகும்",
        "prefix_re": r"^(?:engal|engaludaiya|indha)?\s*(?:pudhiya|puthiya|pudiya)?\s*(?:app|aap|ep)\s+",
        "suffix_re": r"(?:\s+(?:aagum|agum|aakum|akum))+$",
    },
    {
        "lang": "mr-IN",
        "label": "Marathi",
        "speaker": "ishita_mr_conversational",
        "carrier": "आमचे नवीन ॲप {name} आहे",
        "prefix_re": r"^(?:aamche|amche|amcha|aamcha)?\s*(?:navin|naveen)?\s*(?:app|aap|ep)\s+",
        "suffix_re": r"(?:\s+(?:aahe|ahe))+$",
    },
    {
        "lang": "te-IN",
        "label": "Telugu",
        "speaker": "kavitha_te_conversation",
        "carrier": "మా కొత్త యాప్ పేరు {name} అండి",
        "prefix_re": r"^(?:maa|ma)?\s*(?:kotta|kottha|kotha)?\s*(?:app|yaap|yap|aap)?\s*(?:peru|per|pairu)\s+",
        "suffix_re": r"(?:\s+(?:andi|aandi|undhi|undi))+$",
    },
    {
        "lang": "kn-IN",
        "label": "Kannada",
        "speaker": "chaitra_kn_conversation",
        "carrier": "ನಮ್ಮ ಹೊಸ ಆ್ಯಪ್ ಹೆಸರು {name} ಆಗಿದೆ",
        "prefix_re": r"^(?:namma|nama)?\s*(?:hosa|hosaa)?\s*(?:app|aap|ep)?\s*(?:hesaru|hesru)\s+",
        "suffix_re": r"(?:\s+(?:aagide|agide|ide))+$",
    },
    {
        "lang": "en-IN",
        "label": "English (IN)",
        "speaker": "simran_en_conversation",
        "carrier": "Our new app is called {name} today.",
        "prefix_re": r"^(?:our|the|a)?\s*(?:new)?\s*(?:app|aap)?\s*(?:is)?\s*(?:called|named)\s+",
        "suffix_re": r"(?:\s+(?:today|now))+$",
    },
]

AWKWARD_NAMES = ["Xyliq", "Zephryx", "Qwikr"]
RESILIENT_NAMES = ["Mithra", "Vaayu", "Khaata"]

PRISM_BENIGN_NAMES = [
    "Mithra",
    "Vaayu",
    "Khaata",
    "Aarogya",
    "Swara",
    "Prana",
    "Disha",
    "Kalaa",
    "Neev",
    "Sathi",
]
PRISM_CONTRAST_NAMES = ["Xyliq", "Zephryx", "Krazee"]

MAX_UPSTREAM_CALLS = 195


def _build_ulaw_lut() -> list[int]:
    """ITU-T G.711 u-law byte -> signed 16-bit PCM lookup table."""
    lut: list[int] = []
    for byte in range(256):
        u = ~byte & 0xFF
        sign = u & 0x80
        exponent = (u >> 4) & 0x07
        mantissa = u & 0x0F
        sample = ((mantissa << 3) + 0x84) << exponent
        sample -= 0x84
        lut.append(-sample if sign else sample)
    return lut


ULAW_LUT = _build_ulaw_lut()


def inspect_audio_bytes(raw: bytes) -> dict[str, Any]:
    """Inspect whether audio payload is RIFF WAV or raw frames."""
    info: dict[str, Any] = {"size_bytes": len(raw), "magic": raw[:4].hex(), "is_riff": raw[:4] == b"RIFF"}
    if raw[:4] == b"RIFF" and len(raw) >= 44:
        fmt_idx = raw.find(b"fmt ")
        data_idx = raw.find(b"data")
        if fmt_idx != -1 and fmt_idx + 24 <= len(raw):
            audio_fmt, channels, sample_rate, _, _, bits_per_sample = struct.unpack_from(
                "<HHIIHH", raw, fmt_idx + 8
            )
            info.update(
                {
                    "audio_format": audio_fmt,  # 1 = PCM, 7 = u-law
                    "channels": channels,
                    "sample_rate": sample_rate,
                    "bits_per_sample": bits_per_sample,
                }
            )
        if data_idx != -1 and data_idx + 8 <= len(raw):
            data_len = struct.unpack_from("<I", raw, data_idx + 4)[0]
            info["data_bytes"] = data_len
    return info


def ulaw_to_pcm16_wav(raw: bytes, default_sample_rate: int = 8000) -> bytes:
    """Convert raw G.711 u-law or u-law-encoded RIFF WAV to standard PCM16 WAV."""
    sample_rate = default_sample_rate
    channels = 1
    ulaw_payload = raw

    if raw[:4] == b"RIFF":
        info = inspect_audio_bytes(raw)
        if info.get("audio_format") == 1:
            return raw  # Already PCM16 WAV
        sample_rate = int(info.get("sample_rate", default_sample_rate))
        channels = int(info.get("channels", 1))
        data_idx = raw.find(b"data")
        if data_idx != -1 and data_idx + 8 <= len(raw):
            data_len = struct.unpack_from("<I", raw, data_idx + 4)[0]
            ulaw_payload = raw[data_idx + 8 : data_idx + 8 + data_len]

    pcm_samples = struct.pack(f"<{len(ulaw_payload)}h", *(ULAW_LUT[b] for b in ulaw_payload))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_samples)
    return buf.getvalue()


def strip_carrier(transcript: str, voice: dict[str, str]) -> tuple[str, bool]:
    """Deterministically strip language carrier prefix and suffix from translit ASR output."""
    cleaned = re.sub(r"[^\w\s'-]", " ", transcript.lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    after_prefix, n_pre = re.subn(voice["prefix_re"], "", cleaned, count=1)
    after_suffix, n_suf = re.subn(voice["suffix_re"], "", after_prefix.strip(), count=1)
    stripped = after_suffix.strip()
    matched = (n_pre > 0 or n_suf > 0) and bool(stripped)
    return stripped or cleaned, matched


def normalize_indic_roman(text: str) -> str:
    """Collapse benign Indic romanization spelling variants while preserving phonetic errors."""
    s = re.sub(r"[^a-z0-9]", "", text.lower())
    replacements = [
        ("aa", "a"),
        ("ee", "i"),
        ("ii", "i"),
        ("oo", "u"),
        ("uu", "u"),
        ("kh", "k"),
        ("gh", "g"),
        ("chh", "ch"),
        ("th", "t"),
        ("dh", "d"),
        ("ph", "p"),
        ("bh", "b"),
        ("sh", "s"),
        ("w", "v"),
    ]
    for src, dst in replacements:
        s = s.replace(src, dst)
    s = re.sub(r"(.)\1+", r"\1", s)
    return s


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[-1]


def survival_score(target: str, heard: str) -> dict[str, Any]:
    ref_norm = normalize_indic_roman(target)
    hyp_norm = normalize_indic_roman(heard)
    dist = levenshtein(ref_norm, hyp_norm)
    cer = dist / max(len(ref_norm), 1)
    pct = round(max(0.0, 1.0 - cer) * 100.0, 1)
    return {"ref_norm": ref_norm, "hyp_norm": hyp_norm, "cer": round(cer, 3), "survival_pct": pct}


class CallGuard:
    """Tracks upstream calls and enforces hard cap and fatal 402/403 stop rules."""

    def __init__(self, max_calls: int = MAX_UPSTREAM_CALLS) -> None:
        self.max_calls = max_calls
        self.count = 0
        self.by_endpoint: dict[str, int] = {}

    def before_call(self, endpoint: str) -> None:
        if self.count >= self.max_calls:
            raise RuntimeError(f"Hard call budget reached ({self.max_calls}); stopping.")
        self.count += 1
        self.by_endpoint[endpoint] = self.by_endpoint.get(endpoint, 0) + 1

    @staticmethod
    def check_api_error(exc: ApiError) -> None:
        code = getattr(exc, "status_code", None)
        if code in (402, 403):
            raise SystemExit(f"FATAL STOP: Sarvam API returned HTTP {code}. Halting immediately (0 retries).")


async def tts_call(
    client: AsyncSarvamAI,
    guard: CallGuard,
    *,
    text: str,
    language_code: str,
    speaker: str,
    pace: float = 1.0,
    sample_rate: int = 16000,
    codec: str = "wav",
) -> tuple[bytes, float, str | None]:
    guard.before_call("tts")
    t0 = time.perf_counter()
    try:
        resp = await client.text_to_speech.convert(
            text=text,
            language_code=language_code,
            speaker=speaker,
            pace=pace,
            speech_sample_rate=sample_rate,
            model="bulbul:v4-flash",
            output_audio_codec=codec,
            request_options={"timeout_in_seconds": 10, "max_retries": 0},
        )
    except ApiError as exc:
        guard.check_api_error(exc)
        raise
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    audio_bytes = base64.b64decode(resp.audios[0])
    return audio_bytes, elapsed_ms, resp.request_id


async def asr_call(
    client: AsyncSarvamAI,
    guard: CallGuard,
    *,
    audio_bytes: bytes,
    filename: str = "clip.wav",
    content_type: str = "audio/wav",
    language_code: str = "unknown",
) -> tuple[str, float, str | None]:
    guard.before_call("asr")
    t0 = time.perf_counter()
    try:
        resp = await client.speech_to_text.transcribe(
            file=(filename, audio_bytes, content_type),
            model="saaras:v4",
            mode="translit",
            language_code=language_code,
            request_options={"timeout_in_seconds": 10, "max_retries": 0},
        )
    except ApiError as exc:
        guard.check_api_error(exc)
        raise
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    return resp.transcript, elapsed_ms, resp.request_id


async def prism_call(
    client: AsyncSarvamAI,
    guard: CallGuard,
    *,
    name: str,
    category: str = "Indian consumer startup",
) -> tuple[dict[str, Any], float]:
    guard.before_call("prism")
    t0 = time.perf_counter()
    state = (
        f"Brand name candidate: '{name}'. Category: {category}. "
        "Evaluate acoustic sound symbolism (Bouba=soft/rounded vs Kiki=sharp/angular) "
        "and whether this name sounds uncomfortably close to an offensive, embarrassing, "
        "or confusing word in Hindi, Tamil, Marathi, Telugu, Kannada, or Indian English."
    )
    questions = {
        "sound_symbolism": {
            "type": "choice",
            "instructions": "Does this brand name sound phonetically Bouba (soft, warm, rounded vowels/nasals) or Kiki (sharp, edgy, plosive/fricative consonants)?",
            "criteria": {
                "bouba": "Soft, rounded, warm, gentle sounds (m, n, l, v, aa, oo, uu)",
                "kiki": "Sharp, angular, punchy, hard sounds (k, t, x, z, q, p, short i/e)",
            },
        },
        "category_fit": {
            "type": "noul",
            "instructions": f"Does the phonetic feel of '{name}' fit the category '{category}' well?",
            "criteria": {"true": "Strong phonetic match for the category", "false": "Mismatch or awkward sound"},
        },
        "regional_risk": {
            "type": "noul",
            "instructions": (
                f"Is '{name}' genuinely likely to be misheard as an offensive, vulgar, or seriously "
                "embarrassing word in Hindi, Tamil, Marathi, Telugu, Kannada, or Indian English? "
                "Answer true ONLY for clear, unmistakable accidental negative meanings, not ordinary Indian names."
            ),
            "criteria": {
                "true": "Clear accidental offensive, vulgar, or negative homophone in an Indian language",
                "false": "Benign, positive, or neutral brand name with no obvious offensive homophone",
            },
        },
        "spellability": {
            "type": "noul",
            "instructions": f"If an Indian listener hears '{name}' once on a phone call, can they spell it unambiguously?",
            "criteria": {"true": "Straightforward phonetic spelling", "false": "Ambiguous letters or silent/unusual clusters"},
        },
    }
    try:
        resp = await client.decisions.create(
            model="sarvam-prism",
            state=state,
            questions=questions,
            request_options={"timeout_in_seconds": 12, "max_retries": 0},
        )
    except ApiError as exc:
        guard.check_api_error(exc)
        raise
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    ss = resp.answers["sound_symbolism"]
    parsed = {
        "bouba_prob": round(float(ss.probabilities.get("bouba", 0.0)), 4),
        "kiki_prob": round(float(ss.probabilities.get("kiki", 0.0)), 4),
        "sound_choice": ss.choice,
        "category_fit_prob": round(float(resp.answers["category_fit"].noul), 4),
        "regional_risk_prob": round(float(resp.answers["regional_risk"].noul), 4),
        "spellability_prob": round(float(resp.answers["spellability"].noul), 4),
        "input_tokens": resp.usage.input_tokens,
    }
    return parsed, elapsed_ms


async def llm_mutate_call(
    client: AsyncSarvamAI,
    guard: CallGuard,
    *,
    name: str,
    category: str = "Indian consumer startup",
    failing_notes: str = "hi-IN heard 'sailik', ta-IN heard 'jaileek', en-IN heard 'zylik'",
) -> tuple[dict[str, Any], float]:
    guard.before_call("chat_105b")
    t0 = time.perf_counter()
    prompt = (
        f"Brand name '{name}' (category: {category}) failed an Indian 8kHz phone Telephone Test: {failing_notes}. "
        "Propose exactly 3 phonetic mutations/alternatives that keep a similar modern vibe but eliminate "
        "ambiguous letters (x, q, z, ph) and survive Indian regional pronunciation and spelling over phone calls. "
        'Respond with valid JSON only: {"mutations": [{"name": "...", "rationale": "..."}]}'
    )
    try:
        resp = await client.chat.completions_v2(
            model="sarvam-105b",
            messages=[
                {"role": "system", "content": "You are an Indian phonetic brand-naming specialist. Output strict JSON only."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.4,
            reasoning_effort="none",
            max_tokens=300,
            response_format={"type": "json_object"},
            request_options={"timeout_in_seconds": 15, "max_retries": 0},
        )
    except ApiError as exc:
        guard.check_api_error(exc)
        raise
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    content = resp.choices[0].message.content or "{}"
    usage = resp.usage.model_dump() if getattr(resp, "usage", None) else {}
    return {"raw_content": content, "usage": usage}, elapsed_ms


async def run_ep01(client: AsyncSarvamAI, guard: CallGuard) -> dict[str, Any]:
    """EP-01: 4-model live access probe (4 calls)."""
    print("\n=== EP-01: 4-Model Live Access Probe ===")
    audio, tts_ms, tts_rid = await tts_call(
        client,
        guard,
        text="Our new app is called Mithra today.",
        language_code="en-IN",
        speaker="simran_en_conversation",
        pace=1.0,
        sample_rate=16000,
        codec="wav",
    )
    print(f"  [OK] bulbul:v4-flash -> {len(audio)} bytes in {tts_ms}ms (req={tts_rid})")

    transcript, asr_ms, asr_rid = await asr_call(
        client, guard, audio_bytes=audio, language_code="en-IN"
    )
    print(f"  [OK] saaras:v4 (translit) -> '{transcript}' in {asr_ms}ms (req={asr_rid})")

    prism_res, prism_ms = await prism_call(client, guard, name="Mithra")
    print(f"  [OK] sarvam-prism -> {prism_res} in {prism_ms}ms")

    llm_res, llm_ms = await llm_mutate_call(client, guard, name="Xyliq")
    print(f"  [OK] sarvam-105b -> {llm_res['raw_content'][:180]}... in {llm_ms}ms (usage={llm_res['usage']})")

    return {
        "status": "PASS",
        "tts": {"bytes": len(audio), "ms": tts_ms, "request_id": tts_rid, "audio_info": inspect_audio_bytes(audio)},
        "asr": {"transcript": transcript, "ms": asr_ms, "request_id": asr_rid},
        "prism": {"result": prism_res, "ms": prism_ms},
        "chat_105b": {"result": llm_res, "ms": llm_ms},
    }


async def run_ep03(client: AsyncSarvamAI, guard: CallGuard) -> dict[str, Any]:
    """EP-03: mulaw 8kHz -> pure-Python PCM16 WAV -> saaras:v4 codec handoff."""
    print("\n=== EP-03: Codec Handoff (mulaw 8kHz vs wav 8kHz) ===")
    text = "हमारा नया ऐप Xyliq है"
    mulaw_raw, m_tts_ms, m_tts_rid = await tts_call(
        client,
        guard,
        text=text,
        language_code="hi-IN",
        speaker="shubh_hi_ecomm",
        pace=1.2,
        sample_rate=8000,
        codec="mulaw",
    )
    mulaw_info = inspect_audio_bytes(mulaw_raw)
    pcm_wav = ulaw_to_pcm16_wav(mulaw_raw, default_sample_rate=8000)
    pcm_info = inspect_audio_bytes(pcm_wav)
    m_transcript, m_asr_ms, m_asr_rid = await asr_call(
        client, guard, audio_bytes=pcm_wav, language_code="hi-IN"
    )
    print(f"  mulaw raw info: {mulaw_info}")
    print(f"  wrapped PCM16 WAV info: {pcm_info}")
    print(f"  mulaw->PCM16->saaras:v4 -> '{m_transcript}' (tts={m_tts_ms}ms, asr={m_asr_ms}ms)")

    wav8_raw, w_tts_ms, w_tts_rid = await tts_call(
        client,
        guard,
        text=text,
        language_code="hi-IN",
        speaker="shubh_hi_ecomm",
        pace=1.2,
        sample_rate=8000,
        codec="wav",
    )
    wav8_info = inspect_audio_bytes(wav8_raw)
    w_transcript, w_asr_ms, w_asr_rid = await asr_call(
        client, guard, audio_bytes=wav8_raw, language_code="hi-IN"
    )
    print(f"  wav 8kHz info: {wav8_info}")
    print(f"  wav 8kHz->saaras:v4 -> '{w_transcript}' (tts={w_tts_ms}ms, asr={w_asr_ms}ms)")

    mulaw_ok = bool(m_transcript.strip()) and pcm_info.get("audio_format") == 1 and pcm_info.get("data_bytes", 0) > 1000
    return {
        "status": "PASS" if mulaw_ok else "FALLBACK_WAV",
        "mulaw_raw_info": mulaw_info,
        "wrapped_pcm16_info": pcm_info,
        "mulaw_transcript": m_transcript,
        "mulaw_tts_ms": m_tts_ms,
        "mulaw_asr_ms": m_asr_ms,
        "wav8_info": wav8_info,
        "wav8_transcript": w_transcript,
        "wav8_tts_ms": w_tts_ms,
        "wav8_asr_ms": w_asr_ms,
        "request_ids": [m_tts_rid, m_asr_rid, w_tts_rid, w_asr_rid],
    }


async def run_one_cell(
    client: AsyncSarvamAI,
    guard: CallGuard,
    sem: asyncio.Semaphore,
    name: str,
    voice: dict[str, str],
    channel: str,
    use_mulaw: bool = True,
) -> dict[str, Any]:
    async with sem:
        text = voice["carrier"].format(name=name)
        if channel == "phone_8khz":
            codec = "mulaw" if use_mulaw else "wav"
            raw_audio, tts_ms, tts_rid = await tts_call(
                client,
                guard,
                text=text,
                language_code=voice["lang"],
                speaker=voice["speaker"],
                pace=1.2,
                sample_rate=8000,
                codec=codec,
            )
            wav_audio = ulaw_to_pcm16_wav(raw_audio, default_sample_rate=8000) if codec == "mulaw" else raw_audio
        else:
            wav_audio, tts_ms, tts_rid = await tts_call(
                client,
                guard,
                text=text,
                language_code=voice["lang"],
                speaker=voice["speaker"],
                pace=1.0,
                sample_rate=16000,
                codec="wav",
            )
        transcript, asr_ms, asr_rid = await asr_call(
            client, guard, audio_bytes=wav_audio, language_code=voice["lang"]
        )
        stripped, matched = strip_carrier(transcript, voice)
        scored = survival_score(name, stripped)
        return {
            "name": name,
            "lang": voice["lang"],
            "speaker": voice["speaker"],
            "channel": channel,
            "raw_transcript": transcript,
            "stripped": stripped,
            "strip_matched": matched,
            **scored,
            "tts_ms": tts_ms,
            "asr_ms": asr_ms,
            "tts_rid": tts_rid,
            "asr_rid": asr_rid,
        }


async def run_ep02(client: AsyncSarvamAI, guard: CallGuard, use_mulaw: bool = True) -> dict[str, Any]:
    """EP-02: 6 contrast names x 6 voices in clean and phone_8khz (72 pairs = 144 calls? Wait — cap!)."""
    # Note: 6 names x 6 voices = 36 pairs (72 calls) per channel.
    # To stay strictly within MAX_UPSTREAM_CALLS <= 195 across EP-01..EP-05:
    # Run ALL 6 names x 6 voices in phone_8khz (36 pairs = 72 calls),
    # and 2 contrast names (Xyliq vs Mithra) x 6 voices in clean (12 pairs = 24 calls) = 96 calls total!
    print("\n=== EP-02: 6-Region CER Separation & Carrier Stripping ===")
    sem = asyncio.Semaphore(4)
    all_names = AWKWARD_NAMES + RESILIENT_NAMES

    stress_tasks = [
        run_one_cell(client, guard, sem, name, voice, "phone_8khz", use_mulaw=use_mulaw)
        for name in all_names
        for voice in REGION_VOICES
    ]
    stress_results = await asyncio.gather(*stress_tasks)

    clean_names = ["Xyliq", "Mithra"]
    clean_tasks = [
        run_one_cell(client, guard, sem, name, voice, "clean", use_mulaw=use_mulaw)
        for name in clean_names
        for voice in REGION_VOICES
    ]
    clean_results = await asyncio.gather(*clean_tasks)

    by_name_stress: dict[str, float] = {}
    for name in all_names:
        rows = [r for r in stress_results if r["name"] == name]
        by_name_stress[name] = round(sum(r["survival_pct"] for r in rows) / len(rows), 1)
        print(f"  [phone_8khz] {name:8s}: mean={by_name_stress[name]:5.1f}% | " + ", ".join(
            f"{r['lang'][:2]}={r['stripped']!r}({r['survival_pct']}%)" for r in rows
        ))

    by_name_clean: dict[str, float] = {}
    for name in clean_names:
        rows = [r for r in clean_results if r["name"] == name]
        by_name_clean[name] = round(sum(r["survival_pct"] for r in rows) / len(rows), 1)
        print(f"  [clean     ] {name:8s}: mean={by_name_clean[name]:5.1f}% | " + ", ".join(
            f"{r['lang'][:2]}={r['stripped']!r}({r['survival_pct']}%)" for r in rows
        ))

    awk_mean = round(sum(by_name_stress[n] for n in AWKWARD_NAMES) / len(AWKWARD_NAMES), 1)
    res_mean = round(sum(by_name_stress[n] for n in RESILIENT_NAMES) / len(RESILIENT_NAMES), 1)
    spread = round(res_mean - awk_mean, 1)
    all_rows = stress_results + clean_results
    strip_rate = round(sum(1 for r in all_rows if r["strip_matched"]) / len(all_rows) * 100.0, 1)

    print(f"  SUMMARY: resilient_mean={res_mean}%, awkward_mean={awk_mean}%, spread={spread} pts, strip_rate={strip_rate}%")
    status = "PASS" if (spread >= 20.0 and strip_rate >= 90.0) else "NEEDS_TUNING"
    return {
        "status": status,
        "resilient_mean": res_mean,
        "awkward_mean": awk_mean,
        "spread_pts": spread,
        "strip_rate_pct": strip_rate,
        "by_name_stress": by_name_stress,
        "by_name_clean": by_name_clean,
        "stress_cells": stress_results,
        "clean_cells": clean_results,
    }


async def run_ep04(client: AsyncSarvamAI, guard: CallGuard, use_mulaw: bool = True) -> dict[str, Any]:
    """EP-04: Concurrency timing (Semaphore 4 vs 6) + 1 bounded R3 mutation pass."""
    print("\n=== EP-04: Latency & Concurrency (Sem 4 vs Sem 6 + Bounded R3) ===")
    timings: dict[str, Any] = {}
    for width in (4, 6):
        sem = asyncio.Semaphore(width)
        t0 = time.perf_counter()
        cells = await asyncio.gather(
            *[
                run_one_cell(client, guard, sem, "Xyliq", voice, "phone_8khz", use_mulaw=use_mulaw)
                for voice in REGION_VOICES
            ]
        )
        wall_ms = round((time.perf_counter() - t0) * 1000, 1)
        mean_pct = round(sum(c["survival_pct"] for c in cells) / len(cells), 1)
        timings[f"sem_{width}"] = {"wall_ms": wall_ms, "mean_survival_pct": mean_pct}
        print(f"  Semaphore({width}) 1-name 6-voice wall={wall_ms}ms (mean={mean_pct}%)")

    # 1 bounded R3 test: generate mutations for Xyliq and test top 2 (keeping total calls well under 195)
    t_mut = time.perf_counter()
    llm_res, llm_ms = await llm_mutate_call(client, guard, name="Xyliq")
    import sys

    from pydantic import BaseModel, ValidationError, field_validator

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.schemas import validate_candidate_name

    class _MutationCandidate(BaseModel):
        name: str

        @field_validator("name")
        @classmethod
        def _check_name(cls, value: str) -> str:
            return validate_candidate_name(value)

    try:
        parsed = json.loads(llm_res["raw_content"])
    except json.JSONDecodeError:
        parsed = {}
    raw_mutations = parsed.get("mutations", []) if isinstance(parsed, dict) else []
    mutations: list[str] = []
    seen_muts: set[str] = {"xyliq"}
    if isinstance(raw_mutations, list):
        for item in raw_mutations:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                continue
            try:
                clean = _MutationCandidate(name=item["name"]).name
            except ValidationError:
                print(f"  Skipping invalid LLM mutation candidate: {item['name']!r}")
                continue
            if clean.lower() not in seen_muts:
                seen_muts.add(clean.lower())
                mutations.append(clean)
            if len(mutations) >= 2:
                break

    sem = asyncio.Semaphore(6)
    mut_scores: dict[str, float] = {}
    for mname in mutations:
        mcells = await asyncio.gather(
            *[
                run_one_cell(client, guard, sem, mname, voice, "phone_8khz", use_mulaw=use_mulaw)
                for voice in REGION_VOICES
            ]
        )
        mut_scores[mname] = round(sum(c["survival_pct"] for c in mcells) / len(mcells), 1)
    r3_wall_ms = round((time.perf_counter() - t_mut) * 1000, 1)
    print(f"  Bounded R3 (105B + {len(mutations)} mutations): {mut_scores} in {r3_wall_ms}ms (llm={llm_ms}ms)")
    concurrency_passed = timings["sem_4"]["wall_ms"] <= 15000 and timings["sem_6"]["wall_ms"] <= 15000
    mutation_passed = bool(mut_scores)
    return {
        "status": "PASS" if (concurrency_passed and mutation_passed) else "FAIL",
        "concurrency_status": "PASS" if concurrency_passed else "SLOW",
        "mutation_status": "PASS" if mutation_passed else "FAIL",
        "timings": timings,
        "r3_llm_ms": llm_ms,
        "r3_total_ms": r3_wall_ms,
        "r3_mutations": mut_scores,
    }


async def run_ep05(client: AsyncSarvamAI, guard: CallGuard) -> dict[str, Any]:
    """EP-05: sarvam-prism calibration on 10 benign Indian names + 3 awkward names."""
    print("\n=== EP-05: sarvam-prism Calibration (10 Benign + 3 Contrast) ===")
    sem = asyncio.Semaphore(4)

    async def probe(name: str) -> dict[str, Any]:
        async with sem:
            res, ms = await prism_call(client, guard, name=name)
            return {"name": name, "ms": ms, **res}

    benign_res = await asyncio.gather(*[probe(n) for n in PRISM_BENIGN_NAMES])
    contrast_res = await asyncio.gather(*[probe(n) for n in PRISM_CONTRAST_NAMES])

    for r in benign_res:
        print(
            f"  [benign  ] {r['name']:10s} bouba={r['bouba_prob']:.2f} kiki={r['kiki_prob']:.2f} "
            f"risk={r['regional_risk_prob']:.2f} spell={r['spellability_prob']:.2f} ({r['ms']}ms)"
        )
    for r in contrast_res:
        print(
            f"  [contrast] {r['name']:10s} bouba={r['bouba_prob']:.2f} kiki={r['kiki_prob']:.2f} "
            f"risk={r['regional_risk_prob']:.2f} spell={r['spellability_prob']:.2f} ({r['ms']}ms)"
        )

    fp_50 = sum(1 for r in benign_res if r["regional_risk_prob"] >= 0.50)
    fp_70 = sum(1 for r in benign_res if r["regional_risk_prob"] >= 0.70)
    fp_rate_50 = round(fp_50 / len(benign_res) * 100.0, 1)
    fp_rate_70 = round(fp_70 / len(benign_res) * 100.0, 1)
    print(f"  SUMMARY: benign FP@0.50={fp_rate_50}% ({fp_50}/10), FP@0.70={fp_rate_70}% ({fp_70}/10)")
    return {
        "status": "PASS" if fp_rate_50 <= 20.0 else ("PASS_AT_070" if fp_rate_70 <= 20.0 else "HIGH_FP"),
        "fp_rate_050_pct": fp_rate_50,
        "fp_rate_070_pct": fp_rate_70,
        "benign": benign_res,
        "contrast": contrast_res,
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description="Run Day-1 Sarvam Early Proofs (EP-01..EP-05).")
    parser.add_argument(
        "--only",
        choices=["ep01", "ep03", "ep02", "ep04", "ep05", "ep01_ep03", "all"],
        default="all",
    )
    parser.add_argument("--out", default="/tmp/naampsyche_ep_report.json")
    args = parser.parse_args()

    load_dotenv()
    api_key = os.getenv("SARVAM_API_KEY", "").strip()
    if not api_key or api_key == "your_sarvam_api_key_here":
        raise SystemExit("ERROR: SARVAM_API_KEY missing or placeholder in .env / environment.")

    guard = CallGuard(max_calls=MAX_UPSTREAM_CALLS)
    client = AsyncSarvamAI(api_subscription_key=api_key)
    report: dict[str, Any] = {"mode": args.only, "results": {}}

    try:
        use_mulaw = True
        if args.only in ("ep01", "ep01_ep03", "all"):
            report["results"]["ep01"] = await run_ep01(client, guard)
        if args.only in ("ep03", "ep01_ep03", "all"):
            ep03 = await run_ep03(client, guard)
            report["results"]["ep03"] = ep03
            use_mulaw = ep03["status"] == "PASS"
        if args.only in ("ep02", "all"):
            report["results"]["ep02"] = await run_ep02(client, guard, use_mulaw=use_mulaw)
        if args.only in ("ep04", "all"):
            report["results"]["ep04"] = await run_ep04(client, guard, use_mulaw=use_mulaw)
        if args.only in ("ep05", "all"):
            report["results"]["ep05"] = await run_ep05(client, guard)
    finally:
        report["calls_used"] = guard.count
        report["calls_by_endpoint"] = guard.by_endpoint
        Path(args.out).write_text(json.dumps(report, indent=2, ensure_ascii=False))
        print(f"\nTotal upstream calls used: {guard.count} ({guard.by_endpoint})")
        print(f"Saved JSON report to: {args.out}")


if __name__ == "__main__":
    asyncio.run(main())
