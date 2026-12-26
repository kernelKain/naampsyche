"""Offline mocked integration tests for u-law->WAV, SHA-1 single-flight LRU, partial failures, and 402 stop (CHK-02)."""

from __future__ import annotations

import asyncio
import struct
from typing import Any

import pytest
from app.clients.sarvam import (
    DailyCallBreaker,
    SarvamClient,
    SarvamClientError,
    SarvamPaymentRequiredError,
)
from app.core.audio import AudioLRUCache, CachedClip, ulaw_to_pcm16_wav
from app.core.orchestrator import AcousticOrchestrator
from app.schemas import (
    PRISM_DISCLAIMER,
    ChannelType,
    ModeDisclosure,
    NameSurgeryRetestRequest,
    PrismAssessment,
    TelephoneTestRequest,
)


class FakeSarvamClient(SarvamClient):
    """Deterministic async mock of SarvamClient for zero-credit CHK-02 integration tests."""

    def __init__(
        self,
        *,
        fail_langs: dict[str, Exception] | None = None,
        tts_delay_s: float = 0.0,
        daily_cap: int = 600,
    ) -> None:
        super().__init__(api_key="fake-test-key", daily_breaker=DailyCallBreaker(daily_cap), retry_base_delay_s=0.0)
        self.fail_langs = fail_langs or {}
        self.tts_delay_s = tts_delay_s
        self.tts_calls = 0
        self.asr_calls = 0
        self.prism_calls = 0

    async def synthesize_tts(
        self,
        *,
        text: str,
        language_code: str,
        speaker: str,
        channel: ChannelType,
        fallback_wav: bool = False,
    ) -> tuple[bytes, str, ModeDisclosure, float, str | None]:
        self._record_upstream_attempt()
        self.tts_calls += 1
        if self.tts_delay_s:
            await asyncio.sleep(self.tts_delay_s)
        if language_code in self.fail_langs:
            raise self.fail_langs[language_code]

        raw_ulaw = bytes([0xFF, 0x7F, 0x80, 0x00] * 100)
        wav_bytes = ulaw_to_pcm16_wav(raw_ulaw, default_sample_rate=8000)
        if channel == "clean":
            return wav_bytes, "clean_16khz_wav", "LIVE", 5.0, "req_tts"
        if fallback_wav:
            return wav_bytes, "phone_8khz_wav_fallback", "FALLBACK", 5.0, "req_tts"
        return wav_bytes, "phone_8khz_mulaw", "LIVE", 5.0, "req_tts"

    async def transcribe_asr(
        self,
        *,
        wav_bytes: bytes,
        language_code: str,
    ) -> tuple[str, float, str | None]:
        self._record_upstream_attempt()
        self.asr_calls += 1
        # Deterministic realistic translit transcripts per language
        by_lang = {
            "hi-IN": "Hamara naya app {word} hai.",
            "ta-IN": "Engal pudhiya app {word} aagum.",
            "mr-IN": "Aamche navin app {word} aahe.",
            "te-IN": "Maa kotta app peru {word} andi.",
            "kn-IN": "Namma hosa app hesaru {word} aagide.",
            "en-IN": "Our new app is called {word} today.",
        }
        return by_lang[language_code].format(word=self._current_word), 5.0, "req_asr"

    async def evaluate_prism(self, *, name: str, category: str) -> PrismAssessment:
        self._record_upstream_attempt()
        self.prism_calls += 1
        is_kiki = name.lower() == "xyliq"
        return PrismAssessment(
            status="OK",
            bouba_prob=0.05 if is_kiki else 0.92,
            kiki_prob=0.95 if is_kiki else 0.08,
            sound_choice="kiki" if is_kiki else "bouba",
            category_fit_prob=0.60 if is_kiki else 0.80,
            regional_risk_prob=0.15,
            regional_risk_level="LOW",
            spellability_prob=0.10 if is_kiki else 0.70,
            disclaimer=PRISM_DISCLAIMER,
            latency_ms=4.0,
        )

    _current_word = "Mithra"


class WordAwareFakeClient(FakeSarvamClient):
    """Fake client that maps carrier text back to realistic ASR outputs per candidate name."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._last_heard_by_wav: dict[int, str] = {}

    async def synthesize_tts(
        self,
        *,
        text: str,
        language_code: str,
        speaker: str,
        channel: ChannelType,
        fallback_wav: bool = False,
    ) -> tuple[bytes, str, ModeDisclosure, float, str | None]:
        wav_bytes, ch, disc, ms, rid = await super().synthesize_tts(
            text=text,
            language_code=language_code,
            speaker=speaker,
            channel=channel,
            fallback_wav=fallback_wav,
        )
        # Encode deterministic drift for Xyliq vs clean survival for Mithra
        tag = b"X" if "Xyliq" in text else b"M"
        tagged = wav_bytes + tag
        return tagged, ch, disc, ms, rid

    async def transcribe_asr(
        self,
        *,
        wav_bytes: bytes,
        language_code: str,
    ) -> tuple[str, float, str | None]:
        self._current_word = "Zylic" if wav_bytes.endswith(b"X") else "Mitra"
        return await super().transcribe_asr(wav_bytes=wav_bytes, language_code=language_code)


def test_ulaw_to_pcm16_wav_produces_valid_riff_pcm16() -> None:
    raw = bytes(range(256))
    wav = ulaw_to_pcm16_wav(raw, default_sample_rate=8000)
    assert wav[:4] == b"RIFF"
    assert wav[8:12] == b"WAVE"
    fmt_idx = wav.find(b"fmt ")
    audio_fmt, channels, sample_rate, _, _, bps = struct.unpack_from("<HHIIHH", wav, fmt_idx + 8)
    assert audio_fmt == 1  # PCM
    assert channels == 1
    assert sample_rate == 8000
    assert bps == 16


def test_lru_cache_enforces_entry_and_byte_limits() -> None:
    cache = AudioLRUCache(max_entries=2, max_bytes=4096)
    for idx in range(3):
        cache.put(
            CachedClip(
                sha1=f"{idx:040x}",
                audio_bytes=b"a" * 512,
                raw_transcript="ok",
                channel_applied="phone_8khz_mulaw",
                mode_disclosure="LIVE",
            )
        )
    assert cache.entry_count == 2
    assert cache.get(f"{0:040x}") is None  # Oldest evicted
    assert cache.get(f"{2:040x}") is not None


async def test_full_run_ranks_names_and_cache_hit_uses_zero_repeat_tts_asr() -> None:
    client = WordAwareFakeClient()
    cache = AudioLRUCache()
    orch = AcousticOrchestrator(client, cache, semaphore_width=6)

    req = TelephoneTestRequest(names=["Xyliq", "Mithra"], preset_id="startup", channel="phone_8khz")
    first = await orch.run_telephone_test(req)
    assert first.status == "COMPLETE"
    assert first.mode_disclosure == "LIVE"
    assert first.results[0].name == "Mithra"
    assert first.results[0].rank == 1
    assert first.results[0].overall_survival_pct == 100.0
    assert first.results[1].name == "Xyliq"
    assert first.results[1].rank == 2
    assert first.results[1].overall_survival_pct < 80.0
    assert first.results[0].prism is not None
    assert first.results[0].prism.disclaimer == PRISM_DISCLAIMER
    assert client.tts_calls == 12
    assert client.asr_calls == 12
    assert cache.entry_count == 12

    # Second identical submission must incur 0 repeat TTS/ASR calls (AC-05)
    tts_before, asr_before = client.tts_calls, client.asr_calls
    second = await orch.run_telephone_test(req)
    assert client.tts_calls == tts_before
    assert client.asr_calls == asr_before
    assert all(cell.cache_hit is True for nr in second.results for cell in nr.cells)


async def test_single_flight_deduplicates_concurrent_identical_requests() -> None:
    client = WordAwareFakeClient(tts_delay_s=0.05)
    cache = AudioLRUCache()
    orch = AcousticOrchestrator(client, cache, semaphore_width=6)

    req = TelephoneTestRequest(names=["Mithra"], preset_id="startup", channel="phone_8khz")
    responses = await asyncio.gather(*[orch.run_telephone_test(req) for _ in range(4)])
    assert all(r.status == "COMPLETE" for r in responses)
    # 4 concurrent identical runs must trigger only 6 TTS + 6 ASR calls total!
    assert client.tts_calls == 6
    assert client.asr_calls == 6


async def test_two_voice_504_returns_partial_without_crashing() -> None:
    client = WordAwareFakeClient(
        fail_langs={
            "ta-IN": SarvamClientError("Sarvam tts timed out.", status_code=504, retryable=True),
            "kn-IN": SarvamClientError("Sarvam tts timed out.", status_code=504, retryable=True),
        }
    )
    cache = AudioLRUCache()
    orch = AcousticOrchestrator(client, cache, semaphore_width=6)

    req = TelephoneTestRequest(names=["Mithra"], preset_id="startup", channel="clean")
    resp = await orch.run_telephone_test(req)
    assert resp.status == "PARTIAL"
    cells = resp.results[0].cells
    ok_cells = [c for c in cells if c.status == "OK"]
    err_cells = [c for c in cells if c.status == "ERROR"]
    assert len(ok_cells) == 4
    assert len(err_cells) == 2
    assert all("fake-test-key" not in (c.error_message or "") for c in err_cells)


async def test_http_402_halts_immediately_with_zero_retries() -> None:
    client = WordAwareFakeClient(
        fail_langs={
            "hi-IN": SarvamPaymentRequiredError(
                "Sarvam credits exhausted (HTTP 402). Live requests paused.",
                status_code=402,
                retryable=False,
            )
        }
    )
    cache = AudioLRUCache()
    orch = AcousticOrchestrator(client, cache, semaphore_width=6)

    req = TelephoneTestRequest(names=["Mithra"], preset_id="startup", channel="phone_8khz")
    with pytest.raises(SarvamPaymentRequiredError) as exc_info:
        await orch.run_telephone_test(req)
    assert exc_info.value.status_code == 402


async def test_name_surgery_single_cell_retest_runs_only_target_voice() -> None:
    client = WordAwareFakeClient()
    cache = AudioLRUCache()
    orch = AcousticOrchestrator(client, cache, semaphore_width=6)

    req = NameSurgeryRetestRequest(
        original_name="Xyliq",
        edited_name="Mithra",
        preset_id="startup",
        channel="phone_8khz",
        target_langs=["te-IN"],
    )
    resp = await orch.run_name_surgery_retest(req)
    assert resp.status == "COMPLETE"
    assert len(resp.name_result.cells) == 1
    assert resp.name_result.cells[0].lang == "te-IN"
    assert client.tts_calls == 1
    assert client.asr_calls == 1
    assert client.prism_calls == 0


async def test_client_retry_policy_zero_retries_on_402_and_one_retry_on_503() -> None:
    from sarvamai.core.api_error import ApiError

    client = SarvamClient(api_key="fake-test-key", daily_breaker=DailyCallBreaker(50), retry_base_delay_s=0.0)

    attempts_402 = 0

    async def fail_402() -> str:
        nonlocal attempts_402
        attempts_402 += 1
        raise ApiError(status_code=402, body={"error": "insufficient_credits"})

    with pytest.raises(SarvamPaymentRequiredError):
        await client._call_with_retry("tts", fail_402)
    assert attempts_402 == 1  # Strictly 0 retries on 402

    attempts_503 = 0

    async def fail_503_once() -> str:
        nonlocal attempts_503
        attempts_503 += 1
        if attempts_503 == 1:
            raise ApiError(status_code=503, body={"error": "overloaded"})
        return "recovered"

    client_503 = SarvamClient(api_key="fake-test-key", daily_breaker=DailyCallBreaker(50), retry_base_delay_s=0.0)
    result = await client_503._call_with_retry("tts", fail_503_once)
    assert result == "recovered"
    assert attempts_503 == 2  # Exactly 1 retry on 5xx


async def test_single_flight_survives_first_caller_cancellation() -> None:
    cache = AudioLRUCache()
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def slow_producer() -> CachedClip:
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return CachedClip(
            sha1="a" * 40,
            audio_bytes=b"RIFF",
            raw_transcript="ok",
            channel_applied="phone_8khz_mulaw",
            mode_disclosure="LIVE",
        )

    caller1 = asyncio.create_task(cache.get_or_compute("a" * 40, slow_producer))
    await started.wait()
    caller2 = asyncio.create_task(cache.get_or_compute("a" * 40, slow_producer))
    await asyncio.sleep(0)

    caller1.cancel()
    with pytest.raises(asyncio.CancelledError):
        await caller1

    release.set()
    entry, joined = await caller2
    assert joined is True
    assert entry.raw_transcript == "ok"
    assert calls == 1


async def test_402_activates_credit_pause_latch_without_burning_daily_breaker() -> None:
    from sarvamai.core.api_error import ApiError

    breaker = DailyCallBreaker(50)
    client = SarvamClient(api_key="fake-test-key", daily_breaker=breaker, retry_base_delay_s=0.0)

    async def fail_402() -> str:
        raise ApiError(status_code=402, body={"error": "empty"})

    with pytest.raises(SarvamPaymentRequiredError):
        await client._call_with_retry("tts", fail_402)
    assert client.is_credit_paused is True
    assert breaker.calls_today == 1

    # Second call during pause fails fast without touching upstream or daily breaker
    called_again = False

    async def should_not_run() -> str:
        nonlocal called_again
        called_again = True
        return "nope"

    with pytest.raises(SarvamPaymentRequiredError):
        await client._call_with_retry("tts", should_not_run)
    assert called_again is False
    assert breaker.calls_today == 1


async def test_prism_fatal_402_cancels_sibling_regional_tasks() -> None:
    class Fast402PrismClient(WordAwareFakeClient):
        async def evaluate_prism(self, *, name: str, category: str) -> PrismAssessment:
            raise SarvamPaymentRequiredError("HTTP 402", status_code=402, retryable=False)

    client = Fast402PrismClient(tts_delay_s=1.0)
    orch = AcousticOrchestrator(client, AudioLRUCache(), semaphore_width=6)
    req = TelephoneTestRequest(names=["Mithra"], preset_id="startup", channel="phone_8khz")
    with pytest.raises(SarvamPaymentRequiredError):
        await orch.run_telephone_test(req)
    assert client.asr_calls == 0  # Regional tasks cancelled before reaching ASR


async def test_per_run_upstream_calls_isolated_across_concurrent_runs() -> None:
    client = WordAwareFakeClient(tts_delay_s=0.03)
    orch = AcousticOrchestrator(client, AudioLRUCache(), semaphore_width=6)
    r1, r2 = await asyncio.gather(
        orch.run_telephone_test(TelephoneTestRequest(names=["Mithra"], preset_id="startup", channel="phone_8khz")),
        orch.run_telephone_test(TelephoneTestRequest(names=["Xyliq"], preset_id="startup", channel="phone_8khz")),
    )
    # Each 1-name run does 6 TTS + 6 ASR + 1 Prism = 13 calls, isolated from the concurrent run
    assert r1.upstream_calls_used == 13
    assert r2.upstream_calls_used == 13
    assert client.total_upstream_calls == 26


async def test_phone_8khz_skips_wav_fallback_on_http_400() -> None:
    client = WordAwareFakeClient(
        fail_langs={"hi-IN": SarvamClientError("Bad request", status_code=400, retryable=False)}
    )
    orch = AcousticOrchestrator(client, AudioLRUCache(), semaphore_width=6)
    resp = await orch.run_name_surgery_retest(
        NameSurgeryRetestRequest(
            original_name="Xyliq",
            edited_name="Mithra",
            preset_id="startup",
            channel="phone_8khz",
            target_langs=["hi-IN"],
        )
    )
    assert resp.status == "ERROR"
    assert client.tts_calls == 1  # Strictly 0 fallback attempts on HTTP 400


async def test_oversized_clip_fails_cache_admission_and_returns_error_cell_without_audio_url() -> None:
    client = WordAwareFakeClient()
    tiny_cache = AudioLRUCache(max_entries=10, max_bytes=1024)

    class LargeAudioClient(WordAwareFakeClient):
        async def synthesize_tts(self, **kwargs: Any):  # type: ignore[override]
            wav, ch, disc, ms, rid = await super().synthesize_tts(**kwargs)
            return wav + (b"0" * 2048), ch, disc, ms, rid

    orch = AcousticOrchestrator(LargeAudioClient(), tiny_cache, semaphore_width=6)
    resp = await orch.run_name_surgery_retest(
        NameSurgeryRetestRequest(
            original_name="Xyliq",
            edited_name="Mithra",
            preset_id="startup",
            channel="phone_8khz",
            target_langs=["hi-IN"],
        )
    )
    assert resp.status == "ERROR"
    cell = resp.name_result.cells[0]
    assert cell.status == "ERROR"
    assert cell.audio_url is None
    assert cell.audio_sha1 is None
    assert tiny_cache.entry_count == 0
    assert tiny_cache.total_bytes == 0
    assert client.tts_calls == 0


async def test_shared_semaphore_bounds_regional_prism_and_mutator_concurrency() -> None:
    from app.core.mutator import BoundedMutator
    from app.schemas import FixMyNameRequest

    class ConcurrencyTrackingClient(WordAwareFakeClient):
        def __init__(self) -> None:
            super().__init__(tts_delay_s=0.0)
            self.active = 0
            self.max_active = 0

        async def _track(self) -> None:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            try:
                await asyncio.sleep(0.02)
            finally:
                self.active -= 1

        async def synthesize_tts(self, **kwargs: Any):  # type: ignore[override]
            await self._track()
            return await super().synthesize_tts(**kwargs)

        async def transcribe_asr(self, **kwargs: Any):  # type: ignore[override]
            await self._track()
            return await super().transcribe_asr(**kwargs)

        async def evaluate_prism(self, **kwargs: Any):  # type: ignore[override]
            await self._track()
            return await super().evaluate_prism(**kwargs)

        async def generate_mutations(self, **kwargs: Any):  # type: ignore[override]
            self._record_upstream_attempt()
            await self._track()
            return [{"name": "Mithra", "rationale": "clear"}]

    client = ConcurrencyTrackingClient()
    orch = AcousticOrchestrator(client, AudioLRUCache(), semaphore_width=2)
    mutator = BoundedMutator(client, orch)

    await asyncio.gather(
        orch.run_telephone_test(TelephoneTestRequest(names=["Xyliq"], preset_id="startup", channel="phone_8khz")),
        mutator.run_fix_my_name(
            FixMyNameRequest(
                name="Xyliq",
                preset_id="startup",
                channel="phone_8khz",
                baseline_survival_pct=60.0,
                max_mutations=1,
            )
        ),
    )
    assert client.max_active <= 2
    assert client.max_active == 2
