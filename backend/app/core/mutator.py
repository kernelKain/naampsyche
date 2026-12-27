"""Bounded R3 Fix My Name auto-mutator (sarvam-105b -> strict server <=3 live re-test cap)."""

from __future__ import annotations

import time
import uuid

from app.clients.sarvam import SarvamClient
from app.core.carriers import REGION_VOICES, get_preset
from app.core.orchestrator import AcousticOrchestrator
from app.schemas import (
    FixMyNameRequest,
    FixMyNameResponse,
    ModeDisclosure,
    NameResult,
    RunStatus,
    validate_candidate_name,
)

HARD_MAX_MUTATIONS = 3


class BoundedMutator:
    """Generates phonetic mutations via sarvam-105b and benchmarks strictly <=3 candidates."""

    def __init__(self, client: SarvamClient, orchestrator: AcousticOrchestrator) -> None:
        self.client = client
        self.orchestrator = orchestrator

    async def run_fix_my_name(self, req: FixMyNameRequest) -> FixMyNameResponse:
        t0 = time.perf_counter()
        run_id = uuid.uuid4().hex[:12]
        preset = get_preset(req.preset_id)
        cap = max(1, min(HARD_MAX_MUTATIONS, req.max_mutations))

        with self.client.track_run_calls() as run_calls:
            async with self.orchestrator.semaphore:
                raw_proposals = await self.client.generate_mutations(
                    name=req.name,
                    category=preset.prism_category,
                    failing_cells=req.failing_cells,
                    max_mutations=cap,
                )

            seen: set[str] = {req.name.lower()}
            validated: list[tuple[str, str]] = []
            for item in raw_proposals:
                raw_name = item.get("name", "")
                rationale = item.get("rationale", "")
                try:
                    clean_name = validate_candidate_name(raw_name)
                except (TypeError, ValueError):
                    continue
                key = clean_name.lower()
                if key in seen:
                    continue
                seen.add(key)
                validated.append((clean_name, rationale))
                if len(validated) >= cap:
                    break

            warnings: list[str] = []
            if not validated:
                warnings.append("No valid alternative spellings met safety/length rules; try inline Name Surgery.")
                return FixMyNameResponse(
                    run_id=run_id,
                    status="ERROR",
                    source_name=req.name,
                    baseline_survival_pct=req.baseline_survival_pct,
                    channel_applied="phone_8khz_mulaw" if req.channel == "phone_8khz" else "clean_16khz_wav",
                    mode_disclosure="LIVE",
                    timing_ms=round((time.perf_counter() - t0) * 1000.0, 1),
                    upstream_calls_used=run_calls[0],
                    mutations_tested=[],
                    best_mutation=None,
                    warnings=warnings,
                )

            tested: list[NameResult] = []
            channel_applied = "phone_8khz_mulaw" if req.channel == "phone_8khz" else "clean_16khz_wav"
            mode_disclosure: ModeDisclosure = "LIVE"
            any_failure = False

            for candidate, rationale in validated[:cap]:
                nr, ch_applied, disclosure, had_failure = await self.orchestrator.evaluate_name(
                    name=candidate,
                    preset_id=req.preset_id,
                    channel=req.channel,
                    voices=REGION_VOICES,
                    include_prism=True,
                    rationale=rationale or None,
                )
                tested.append(nr)
                if disclosure == "FALLBACK":
                    mode_disclosure = "FALLBACK"
                    channel_applied = ch_applied
                elif mode_disclosure != "FALLBACK":
                    channel_applied = ch_applied
                any_failure = any_failure or had_failure

            ranked = sorted(
                tested,
                key=lambda item: (
                    0 if any(c.status == "OK" for c in item.cells) else 1,
                    -item.overall_survival_pct,
                    -item.passed_regions,
                ),
            )
            for idx, item in enumerate(ranked, start=1):
                item.rank = idx

            best_mutation = next(
                (item for item in ranked if any(c.status == "OK" for c in item.cells)),
                None,
            )
            status: RunStatus = "ERROR" if best_mutation is None else ("PARTIAL" if any_failure else "COMPLETE")
            if mode_disclosure == "FALLBACK":
                warnings.append("Phone 8kHz mulaw fell back to 8kHz WAV for one or more clips.")

            self.orchestrator.apply_inline_audio_if_enabled(ranked[:cap])

            return FixMyNameResponse(
                run_id=run_id,
                status=status,
                source_name=req.name,
                baseline_survival_pct=req.baseline_survival_pct,
                channel_applied=channel_applied,
                mode_disclosure=mode_disclosure,
                timing_ms=round((time.perf_counter() - t0) * 1000.0, 1),
                upstream_calls_used=run_calls[0],
                mutations_tested=ranked[:cap],
                best_mutation=best_mutation,
                warnings=warnings,
            )
