"""Bounded async TTS->ASR + Prism fan-out/fan-in orchestrator with partial-failure isolation."""

from __future__ import annotations

import asyncio
import base64
import os
import time
import uuid
from typing import Any

from app.clients.sarvam import (
    SarvamAuthError,
    SarvamClient,
    SarvamClientError,
    SarvamDailyLimitError,
    SarvamPaymentRequiredError,
)
from app.core.audio import (
    AudioCacheOversizedError,
    AudioLRUCache,
    CachedClip,
    compute_clip_sha1,
)
from app.core.carriers import (
    REGION_VOICES,
    VOICE_BY_LANG,
    RegionVoice,
    get_preset,
    render_carrier_sentence,
    strip_carrier_transcript,
)
from app.core.scoring import score_region_transcript
from app.schemas import (
    PRISM_DISCLAIMER,
    ChannelType,
    DiffSpan,
    ModeDisclosure,
    NameResult,
    NameSurgeryRetestRequest,
    NameSurgeryRetestResponse,
    PresetId,
    PrismAssessment,
    RegionCellResult,
    RunStatus,
    TelephoneTestRequest,
    TelephoneTestResponse,
)

PASS_THRESHOLD_PCT = 80.0
FATAL_ERRORS = (SarvamPaymentRequiredError, SarvamAuthError, SarvamDailyLimitError)
NO_FALLBACK_STATUS_CODES = frozenset({400, 401, 402, 403})
MAX_INLINE_AUDIO_CHARS_PER_RUN = 2_500_000


class AcousticOrchestrator:
    """Coordinates bounded concurrent regional TTS->ASR cells and parallel sarvam-prism checks."""

    def __init__(
        self,
        client: SarvamClient,
        cache: AudioLRUCache,
        *,
        semaphore_width: int = 6,
    ) -> None:
        self.client = client
        self.cache = cache
        self.semaphore = asyncio.Semaphore(max(1, min(6, semaphore_width)))

    def apply_inline_audio_if_enabled(
        self,
        name_results: list[NameResult],
        *,
        max_total_chars: int = MAX_INLINE_AUDIO_CHARS_PER_RUN,
    ) -> None:
        """Embed audio clips as data URIs on stateless hosts when INLINE_AUDIO_DATA_URI=true."""
        if os.getenv("INLINE_AUDIO_DATA_URI", "false").strip().lower() not in ("1", "true", "yes"):
            return
        used_chars = 0
        for nr in name_results:
            for cell in nr.cells:
                if cell.status != "OK" or not cell.audio_sha1:
                    continue
                audio_bytes = self.cache.get_audio(cell.audio_sha1)
                if not audio_bytes:
                    continue
                encoded = base64.b64encode(audio_bytes).decode("ascii")
                data_uri = f"data:audio/wav;base64,{encoded}"
                if used_chars + len(data_uri) > max_total_chars:
                    continue
                cell.audio_url = data_uri
                used_chars += len(data_uri)

    async def _run_region_cell(
        self,
        *,
        name: str,
        voice: RegionVoice,
        preset_id: PresetId,
        channel: ChannelType,
    ) -> tuple[RegionCellResult, str, ModeDisclosure]:
        preset = get_preset(preset_id)
        sha1 = compute_clip_sha1(
            name=name,
            lang=voice.lang,
            speaker=voice.speaker,
            carrier_version=preset.carrier_version,
            channel=channel,
        )
        t0 = time.perf_counter()

        async def _produce() -> CachedClip:
            carrier_text = render_carrier_sentence(name, preset_id, voice.lang)
            async with self.semaphore:
                try:
                    wav_bytes, ch_applied, disclosure, _, _ = await self.client.synthesize_tts(
                        text=carrier_text,
                        language_code=voice.lang,
                        speaker=voice.speaker,
                        channel=channel,
                        fallback_wav=False,
                    )
                except SarvamClientError as exc:
                    if (
                        isinstance(exc, FATAL_ERRORS)
                        or exc.status_code in NO_FALLBACK_STATUS_CODES
                        or channel != "phone_8khz"
                    ):
                        raise
                    # Automatic labeled fallback from mulaw to 8kHz wav for transient/codec failures
                    wav_bytes, ch_applied, disclosure, _, _ = await self.client.synthesize_tts(
                        text=carrier_text,
                        language_code=voice.lang,
                        speaker=voice.speaker,
                        channel=channel,
                        fallback_wav=True,
                    )
            async with self.semaphore:
                transcript, _, _ = await self.client.transcribe_asr(
                    wav_bytes=wav_bytes,
                    language_code=voice.lang,
                )
            return CachedClip(
                sha1=sha1,
                audio_bytes=wav_bytes,
                raw_transcript=transcript,
                channel_applied=ch_applied,
                mode_disclosure=disclosure,
            )

        try:
            clip, cache_hit = await self.cache.get_or_compute(sha1, _produce)
        except FATAL_ERRORS:
            raise
        except (SarvamClientError, AudioCacheOversizedError) as exc:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            default_ch = "phone_8khz_mulaw" if channel == "phone_8khz" else "clean_16khz_wav"
            err_msg = exc.message if isinstance(exc, SarvamClientError) else str(exc)
            return (
                RegionCellResult(
                    lang=voice.lang,
                    label=voice.label,
                    speaker=voice.speaker,
                    status="ERROR",
                    latency_ms=elapsed_ms,
                    error_message=err_msg,
                ),
                default_ch,
                "LIVE",
            )

        stripped, strip_matched = strip_carrier_transcript(
            clip.raw_transcript,
            preset_id,
            voice.lang,
            expected_name=name,
        )
        scored = score_region_transcript(name, stripped, voice.label)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return (
            RegionCellResult(
                lang=voice.lang,
                label=voice.label,
                speaker=voice.speaker,
                status="OK",
                audio_sha1=clip.sha1,
                audio_url=f"/api/audio/{clip.sha1}",
                raw_transcript=clip.raw_transcript,
                stripped_transcript=stripped,
                strip_matched=strip_matched,
                cer=scored.cer,
                survival_pct=scored.survival_pct,
                diff_spans=scored.diff_spans,
                failed_indices=scored.failed_indices,
                explanation=scored.explanation,
                cache_hit=cache_hit,
                latency_ms=elapsed_ms,
            ),
            clip.channel_applied,
            clip.mode_disclosure,
        )

    async def _run_prism_safe(self, *, name: str, category: str) -> PrismAssessment:
        try:
            async with self.semaphore:
                return await self.client.evaluate_prism(name=name, category=category)
        except FATAL_ERRORS:
            raise
        except SarvamClientError as exc:
            return PrismAssessment(
                status="ERROR",
                disclaimer=PRISM_DISCLAIMER,
                error_message=exc.message,
            )

    async def evaluate_name(
        self,
        *,
        name: str,
        preset_id: PresetId,
        channel: ChannelType,
        voices: tuple[RegionVoice, ...] = REGION_VOICES,
        include_prism: bool = True,
        rationale: str | None = None,
    ) -> tuple[NameResult, str, ModeDisclosure, bool]:
        """Evaluate one candidate name across requested voices and optional Prism concurrently."""
        preset = get_preset(preset_id)
        cell_tasks: list[asyncio.Task[tuple[RegionCellResult, str, ModeDisclosure]]] = [
            asyncio.create_task(
                self._run_region_cell(name=name, voice=voice, preset_id=preset_id, channel=channel)
            )
            for voice in voices
        ]
        prism_task: asyncio.Task[PrismAssessment] | None = (
            asyncio.create_task(self._run_prism_safe(name=name, category=preset.prism_category))
            if include_prism
            else None
        )

        # Monitor regional tasks and Prism together so a fatal error on either path cancels all siblings immediately
        all_tasks: list[asyncio.Task[Any]] = [*cell_tasks, *([prism_task] if prism_task else [])]
        try:
            combined = await asyncio.gather(*all_tasks)
        except BaseException:
            for t in all_tasks:
                if not t.done():
                    t.cancel()
            await asyncio.gather(*all_tasks, return_exceptions=True)
            raise

        cell_outputs = combined[: len(cell_tasks)]
        prism_result: PrismAssessment | None = combined[len(cell_tasks)] if prism_task else None

        cells: list[RegionCellResult] = []
        channel_applied = "phone_8khz_mulaw" if channel == "phone_8khz" else "clean_16khz_wav"
        mode_disclosure: ModeDisclosure = "LIVE"
        had_failure = False

        for cell, ch_applied, disclosure in cell_outputs:
            cells.append(cell)
            if disclosure == "FALLBACK":
                mode_disclosure = "FALLBACK"
                channel_applied = ch_applied
            elif cell.status == "OK" and mode_disclosure != "FALLBACK":
                channel_applied = ch_applied
            if cell.status == "ERROR":
                had_failure = True

        if prism_result is not None and prism_result.status == "ERROR":
            had_failure = True

        ok_cells = [c for c in cells if c.status == "OK" and c.survival_pct is not None]
        overall = (
            round(sum(c.survival_pct or 0.0 for c in ok_cells) / len(ok_cells), 1)
            if ok_cells
            else 0.0
        )
        passed = sum(1 for c in ok_cells if (c.survival_pct or 0.0) >= PASS_THRESHOLD_PCT)

        return (
            NameResult(
                name=name,
                rank=1,
                overall_survival_pct=overall,
                passed_regions=passed,
                total_regions=len(cells),
                cells=cells,
                prism=prism_result,
                rationale=rationale,
            ),
            channel_applied,
            mode_disclosure,
            had_failure,
        )

    async def run_telephone_test(self, req: TelephoneTestRequest) -> TelephoneTestResponse:
        """Run 1–5 candidate names across all 6 regional voices + sarvam-prism and rank them."""
        t0 = time.perf_counter()
        run_id = uuid.uuid4().hex[:12]

        with self.client.track_run_calls() as run_calls:
            name_results: list[NameResult] = []
            channel_applied = "phone_8khz_mulaw" if req.channel == "phone_8khz" else "clean_16khz_wav"
            mode_disclosure: ModeDisclosure = "LIVE"
            any_failure = False
            any_ok = False
            warnings: list[str] = []

            for name in req.names:
                nr, ch_applied, disclosure, had_failure = await self.evaluate_name(
                    name=name,
                    preset_id=req.preset_id,
                    channel=req.channel,
                    voices=REGION_VOICES,
                    include_prism=True,
                )
                name_results.append(nr)
                if disclosure == "FALLBACK":
                    mode_disclosure = "FALLBACK"
                    channel_applied = ch_applied
                elif mode_disclosure != "FALLBACK":
                    channel_applied = ch_applied
                any_failure = any_failure or had_failure
                if any(c.status == "OK" for c in nr.cells):
                    any_ok = True

            ranked = sorted(
                name_results,
                key=lambda item: (
                    0 if any(c.status == "OK" for c in item.cells) else 1,
                    -item.overall_survival_pct,
                    -item.passed_regions,
                ),
            )
            for idx, item in enumerate(ranked, start=1):
                item.rank = idx

            status: RunStatus
            if not any_ok:
                status = "ERROR"
                warnings.append("All regional voices failed to complete. Retry when upstream recovers.")
            elif any_failure:
                status = "PARTIAL"
                warnings.append("Some regional checks failed; completed cells are shown with per-cell retry.")
            else:
                status = "COMPLETE"

            if mode_disclosure == "FALLBACK":
                warnings.append("Phone 8kHz mulaw fell back to 8kHz WAV for one or more clips.")

            self.apply_inline_audio_if_enabled(ranked)

            return TelephoneTestResponse(
                run_id=run_id,
                status=status,
                preset_id=req.preset_id,
                channel_requested=req.channel,
                channel_applied=channel_applied,
                mode_disclosure=mode_disclosure,
                timing_ms=round((time.perf_counter() - t0) * 1000.0, 1),
                upstream_calls_used=run_calls[0],
                results=ranked,
                warnings=warnings,
            )

    async def run_name_surgery_retest(self, req: NameSurgeryRetestRequest) -> NameSurgeryRetestResponse:
        """Re-test an edited candidate name on 1 targeted voice (<=4s) or all 6 voices."""
        t0 = time.perf_counter()
        run_id = uuid.uuid4().hex[:12]

        with self.client.track_run_calls() as run_calls:
            voices = (
                tuple(VOICE_BY_LANG[lang] for lang in req.target_langs)
                if req.target_langs
                else REGION_VOICES
            )
            nr, ch_applied, disclosure, had_failure = await self.evaluate_name(
                name=req.edited_name,
                preset_id=req.preset_id,
                channel=req.channel,
                voices=voices,
                include_prism=(req.target_langs is None),
            )

            ok_cells = [c for c in nr.cells if c.status == "OK"]
            status: RunStatus = "ERROR" if not ok_cells else ("PARTIAL" if had_failure else "COMPLETE")

            failed_spans: list[DiffSpan] = []
            worst_cell: RegionCellResult | None = None
            for cell in ok_cells:
                for span in cell.diff_spans:
                    if span.kind != "equal":
                        failed_spans.append(span)
                if worst_cell is None or (cell.survival_pct or 0.0) < (worst_cell.survival_pct or 0.0):
                    worst_cell = cell

            explanation = (
                worst_cell.explanation
                if worst_cell is not None
                else "Unable to complete regional re-test."
            )

            self.apply_inline_audio_if_enabled([nr])

            return NameSurgeryRetestResponse(
                run_id=run_id,
                status=status,
                original_name=req.original_name,
                edited_name=req.edited_name,
                channel_applied=ch_applied,
                mode_disclosure=disclosure,
                timing_ms=round((time.perf_counter() - t0) * 1000.0, 1),
                upstream_calls_used=run_calls[0],
                name_result=nr,
                explanation=explanation,
                failed_spans=failed_spans,
            )
