"""Bounded async Sarvam AI client with strict timeouts, retry guards, 402 pause latch, and daily credit shield."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import contextvars
import json
import logging
import os
import random
import time
from collections.abc import Awaitable, Callable, Iterator
from datetime import UTC, datetime
from typing import Any, TypeVar

import httpx
from sarvamai import AsyncSarvamAI
from sarvamai.core.api_error import ApiError

from app.core.audio import ulaw_to_pcm16_wav
from app.schemas import (
    PRISM_DISCLAIMER,
    ChannelType,
    FailingCellSummary,
    ModeDisclosure,
    PrismAssessment,
    RiskLevel,
)

logger = logging.getLogger("naampsyche.sarvam")

T = TypeVar("T")

TTS_TIMEOUT_S = 8.0
ASR_TIMEOUT_S = 8.0
PRISM_TIMEOUT_S = 10.0
LLM_TIMEOUT_S = 12.0
CREDIT_PAUSE_COOLDOWN_S = 300.0

NON_RETRYABLE_STATUS_CODES = frozenset({400, 401, 402, 403, 404, 422})
RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})

_RUN_CALL_COUNTER: contextvars.ContextVar[list[int] | None] = contextvars.ContextVar(
    "naampsyche_run_call_counter", default=None
)


class SarvamClientError(Exception):
    """Sanitized upstream error without leaking secrets or raw stack traces."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 503,
        request_id: str | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.request_id = request_id
        self.retryable = retryable


class SarvamPaymentRequiredError(SarvamClientError):
    """HTTP 402 — Sarvam credits exhausted; stop immediately with zero retries."""


class SarvamAuthError(SarvamClientError):
    """HTTP 401/403 — invalid server API key; stop immediately with zero retries."""


class SarvamDailyLimitError(SarvamClientError):
    """Process-level daily upstream call cap exceeded."""


class DailyCallBreaker:
    """Process-wide daily call counter guarding Indus credits against runaway loops or abuse."""

    def __init__(self, max_calls_per_day: int | None = None) -> None:
        env_cap = int(os.getenv("MAX_UPSTREAM_CALLS_PER_DAY", "600"))
        self.max_calls_per_day = max(1, max_calls_per_day if max_calls_per_day is not None else env_cap)
        self._day_key: str = self._today()
        self._count: int = 0

    @staticmethod
    def _today() -> str:
        return datetime.now(UTC).strftime("%Y-%m-%d")

    @property
    def calls_today(self) -> int:
        if self._day_key != self._today():
            self._day_key = self._today()
            self._count = 0
        return self._count

    def consume(self, count: int = 1) -> None:
        today = self._today()
        if self._day_key != today:
            self._day_key = today
            self._count = 0
        if self._count + count > self.max_calls_per_day:
            raise SarvamDailyLimitError(
                f"Daily upstream call cap ({self.max_calls_per_day}) reached. Try again later.",
                status_code=429,
                retryable=False,
            )
        self._count += count


def classify_risk_level(prob: float) -> RiskLevel:
    if prob >= 0.70:
        return "HIGH"
    if prob >= 0.40:
        return "MODERATE"
    return "LOW"


def _extract_request_id(exc: ApiError) -> str | None:
    headers = getattr(exc, "headers", None)
    if isinstance(headers, dict):
        for key in ("x-request-id", "X-Request-Id", "request-id"):
            if headers.get(key):
                return str(headers[key])
    body = getattr(exc, "body", None)
    if isinstance(body, dict) and body.get("request_id"):
        return str(body["request_id"])
    return None


class SarvamClient:
    """Async Sarvam AI service client for bulbul:v4-flash, saaras:v4, sarvam-prism, and sarvam-105b."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        sdk_client: AsyncSarvamAI | None = None,
        daily_breaker: DailyCallBreaker | None = None,
        retry_base_delay_s: float = 0.5,
        credit_pause_cooldown_s: float = CREDIT_PAUSE_COOLDOWN_S,
    ) -> None:
        resolved_key = (api_key if api_key is not None else os.getenv("SARVAM_API_KEY", "")).strip()
        self._sdk: AsyncSarvamAI | None = sdk_client or (
            AsyncSarvamAI(api_subscription_key=resolved_key) if resolved_key else None
        )
        self.daily_breaker = daily_breaker or DailyCallBreaker()
        self.retry_base_delay_s = retry_base_delay_s
        self.credit_pause_cooldown_s = credit_pause_cooldown_s
        self._credits_paused_until: float = 0.0
        self.total_upstream_calls: int = 0

    @property
    def is_configured(self) -> bool:
        return self._sdk is not None

    @property
    def is_credit_paused(self) -> bool:
        return time.monotonic() < self._credits_paused_until

    @contextlib.contextmanager
    def track_run_calls(self) -> Iterator[list[int]]:
        """Context-local upstream call counter isolated to the owning run across concurrent requests."""
        counter = [0]
        token = _RUN_CALL_COUNTER.set(counter)
        try:
            yield counter
        finally:
            _RUN_CALL_COUNTER.reset(token)

    def _record_upstream_attempt(self) -> None:
        self.daily_breaker.consume(1)
        self.total_upstream_calls += 1
        counter = _RUN_CALL_COUNTER.get()
        if counter is not None:
            counter[0] += 1

    def _check_credit_pause(self) -> None:
        if self.is_credit_paused:
            raise SarvamPaymentRequiredError(
                "Sarvam credits exhausted (HTTP 402). Live requests are temporarily paused.",
                status_code=402,
                retryable=False,
            )

    def _require_sdk(self) -> AsyncSarvamAI:
        if self._sdk is None:
            raise SarvamAuthError(
                "Server SARVAM_API_KEY is not configured.",
                status_code=503,
                retryable=False,
            )
        return self._sdk

    async def _call_with_retry(
        self,
        operation: str,
        fn: Callable[[], Awaitable[T]],
    ) -> T:
        """Execute one Sarvam API call with max 1 jittered retry on 429/5xx/connect/timeout only."""
        self._check_credit_pause()
        for attempt in range(2):
            self._check_credit_pause()
            self._record_upstream_attempt()
            try:
                return await fn()
            except ApiError as exc:
                status = int(getattr(exc, "status_code", 503) or 503)
                req_id = _extract_request_id(exc)
                if status == 402:
                    self._credits_paused_until = time.monotonic() + self.credit_pause_cooldown_s
                    logger.error("Sarvam %s halted: HTTP 402 (request_id=%s)", operation, req_id)
                    raise SarvamPaymentRequiredError(
                        "Sarvam credits exhausted (HTTP 402). Live requests paused.",
                        status_code=402,
                        request_id=req_id,
                        retryable=False,
                    ) from exc
                if status in (401, 403):
                    logger.error("Sarvam %s auth error: HTTP %s (request_id=%s)", operation, status, req_id)
                    raise SarvamAuthError(
                        f"Sarvam API authentication failed (HTTP {status}).",
                        status_code=status,
                        request_id=req_id,
                        retryable=False,
                    ) from exc
                if status in NON_RETRYABLE_STATUS_CODES:
                    raise SarvamClientError(
                        f"Sarvam {operation} rejected request (HTTP {status}).",
                        status_code=status,
                        request_id=req_id,
                        retryable=False,
                    ) from exc
                if attempt == 0 and status in RETRYABLE_STATUS_CODES:
                    jitter = random.uniform(0.8, 1.2)
                    await asyncio.sleep(self.retry_base_delay_s * jitter)
                    continue
                logger.warning("Sarvam %s failed: HTTP %s (request_id=%s)", operation, status, req_id)
                raise SarvamClientError(
                    f"Sarvam {operation} temporarily unavailable (HTTP {status}).",
                    status_code=status,
                    request_id=req_id,
                    retryable=status in RETRYABLE_STATUS_CODES,
                ) from exc
            except (httpx.TimeoutException, httpx.ConnectError, TimeoutError) as exc:
                if attempt == 0:
                    jitter = random.uniform(0.8, 1.2)
                    await asyncio.sleep(self.retry_base_delay_s * jitter)
                    continue
                logger.warning("Sarvam %s timed out/disconnected after retry", operation)
                raise SarvamClientError(
                    f"Sarvam {operation} timed out.",
                    status_code=504,
                    retryable=True,
                ) from exc
        raise SarvamClientError(f"Sarvam {operation} failed unexpectedly.", status_code=503)

    async def synthesize_tts(
        self,
        *,
        text: str,
        language_code: str,
        speaker: str,
        channel: ChannelType,
        fallback_wav: bool = False,
    ) -> tuple[bytes, str, ModeDisclosure, float, str | None]:
        """Synthesize regional carrier speech via bulbul:v4-flash and return browser-playable WAV."""
        sdk = self._require_sdk()
        if channel == "clean":
            codec = "wav"
            sample_rate = 16000
            pace = 1.0
            channel_applied = "clean_16khz_wav"
            mode_disclosure: ModeDisclosure = "LIVE"
        elif fallback_wav:
            codec = "wav"
            sample_rate = 8000
            pace = 1.2
            channel_applied = "phone_8khz_wav_fallback"
            mode_disclosure = "FALLBACK"
        else:
            codec = "mulaw"
            sample_rate = 8000
            pace = 1.2
            channel_applied = "phone_8khz_mulaw"
            mode_disclosure = "LIVE"

        t0 = time.perf_counter()
        resp = await self._call_with_retry(
            "tts",
            lambda: sdk.text_to_speech.convert(
                text=text,
                language_code=language_code,
                speaker=speaker,
                pace=pace,
                speech_sample_rate=sample_rate,
                model="bulbul:v4-flash",
                output_audio_codec=codec,
                request_options={"timeout_in_seconds": int(TTS_TIMEOUT_S), "max_retries": 0},
            ),
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        raw_bytes = base64.b64decode(resp.audios[0])
        wav_bytes = ulaw_to_pcm16_wav(raw_bytes, default_sample_rate=sample_rate) if codec == "mulaw" else raw_bytes
        return wav_bytes, channel_applied, mode_disclosure, elapsed_ms, resp.request_id

    async def transcribe_asr(
        self,
        *,
        wav_bytes: bytes,
        language_code: str,
    ) -> tuple[str, float, str | None]:
        """Run blind saaras:v4 Roman-script transliteration (keyterms strictly omitted)."""
        sdk = self._require_sdk()
        t0 = time.perf_counter()
        resp = await self._call_with_retry(
            "asr",
            lambda: sdk.speech_to_text.transcribe(
                file=("clip.wav", wav_bytes, "audio/wav"),
                model="saaras:v4",
                mode="translit",
                language_code=language_code,
                request_options={"timeout_in_seconds": int(ASR_TIMEOUT_S), "max_retries": 0},
            ),
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return resp.transcript, elapsed_ms, resp.request_id

    async def evaluate_prism(
        self,
        *,
        name: str,
        category: str,
    ) -> PrismAssessment:
        """Run synchronous sarvam-prism /v2/systemone for Bouba-Kiki, category fit, risk, spellability."""
        sdk = self._require_sdk()
        state = (
            f"Brand name candidate: '{name}'. Category: {category}. "
            "Evaluate acoustic sound symbolism (Bouba=soft/rounded vs Kiki=sharp/angular) "
            "and whether this name sounds uncomfortably close to an offensive, embarrassing, "
            "or confusing word in Hindi, Tamil, Marathi, Telugu, Kannada, or Indian English."
        )
        questions: dict[str, Any] = {
            "sound_symbolism": {
                "type": "choice",
                "instructions": (
                    "Does this brand name sound phonetically Bouba (soft, warm, rounded vowels/nasals) "
                    "or Kiki (sharp, angular, plosive/fricative consonants)?"
                ),
                "criteria": {
                    "bouba": "Soft, rounded, warm, gentle sounds (m, n, l, v, aa, oo, uu)",
                    "kiki": "Sharp, angular, punchy, hard sounds (k, t, x, z, q, p, short i/e)",
                },
            },
            "category_fit": {
                "type": "noul",
                "instructions": f"Does the phonetic feel of '{name}' fit the category '{category}' well?",
                "criteria": {
                    "true": "Strong phonetic match for the category",
                    "false": "Mismatch or awkward sound",
                },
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
                "criteria": {
                    "true": "Straightforward phonetic spelling",
                    "false": "Ambiguous letters or silent/unusual clusters",
                },
            },
        }
        t0 = time.perf_counter()
        resp = await self._call_with_retry(
            "prism",
            lambda: sdk.decisions.create(
                model="sarvam-prism",
                state=state,
                questions=questions,
                request_options={"timeout_in_seconds": int(PRISM_TIMEOUT_S), "max_retries": 0},
            ),
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        ss = resp.answers["sound_symbolism"]
        bouba = round(float(ss.probabilities.get("bouba", 0.5)), 4)
        kiki = round(float(ss.probabilities.get("kiki", 0.5)), 4)
        risk = round(float(resp.answers["regional_risk"].noul), 4)
        return PrismAssessment(
            status="OK",
            bouba_prob=bouba,
            kiki_prob=kiki,
            sound_choice="bouba" if ss.choice == "bouba" else ("kiki" if ss.choice == "kiki" else "unknown"),
            category_fit_prob=round(float(resp.answers["category_fit"].noul), 4),
            regional_risk_prob=risk,
            regional_risk_level=classify_risk_level(risk),
            spellability_prob=round(float(resp.answers["spellability"].noul), 4),
            disclaimer=PRISM_DISCLAIMER,
            latency_ms=elapsed_ms,
        )

    async def generate_mutations(
        self,
        *,
        name: str,
        category: str,
        failing_cells: list[FailingCellSummary],
        max_mutations: int = 3,
    ) -> list[dict[str, str]]:
        """Propose <=3 phonetically resilient mutations via sarvam-105b with reasoning_effort=none."""
        sdk = self._require_sdk()
        bounded = max(1, min(3, max_mutations))
        drift_summary = (
            "; ".join(f"{c.lang} heard '{c.heard}' ({c.survival_pct:.0f}%)" for c in failing_cells[:6])
            or "weak phone-call survival across Indian regional accents"
        )
        prompt = (
            f"Brand name '{name}' (category: {category}) lost clarity in an Indian 8kHz phone Telephone Test: "
            f"{drift_summary}. Propose {bounded} short phonetic mutations or crisp brand alternatives that keep "
            "a memorable founder-friendly feel while eliminating ambiguous consonants (x, q, z, ph) and surviving "
            "Hindi, Tamil, Marathi, Telugu, Kannada, and Indian English speech-to-text. "
            'Return strict JSON only: {"mutations": [{"name": "...", "rationale": "..."}]}'
        )
        resp = await self._call_with_retry(
            "chat_105b",
            lambda: sdk.chat.completions_v2(
                model="sarvam-105b",
                messages=[
                    {
                        "role": "system",
                        "content": "You are an Indian phonetic brand-naming specialist. Output strict JSON only.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.4,
                reasoning_effort="none",
                max_tokens=400,
                response_format={"type": "json_object"},
                request_options={"timeout_in_seconds": int(LLM_TIMEOUT_S), "max_retries": 0},
            ),
        )
        content = resp.choices[0].message.content or "{}"
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            logger.warning("Sarvam chat_105b returned invalid JSON for mutations")
            return []
        if not isinstance(parsed, dict):
            return []
        raw_items = parsed.get("mutations")
        if not isinstance(raw_items, list):
            return []
        results: list[dict[str, str]] = []
        for item in raw_items:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                results.append(
                    {
                        "name": item["name"].strip(),
                        "rationale": str(item.get("rationale", "")).strip()[:200],
                    }
                )
        return results
