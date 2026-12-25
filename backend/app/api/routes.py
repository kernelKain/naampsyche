"""FastAPI REST endpoints for NaamPsyche acoustic lab."""

from __future__ import annotations

import logging
import os
import re

from fastapi import APIRouter, HTTPException, Request, Response

from app.api.rate_limit import SlidingWindowRateLimiter
from app.clients.sarvam import SarvamClient
from app.core.audio import AudioLRUCache
from app.core.carriers import list_presets_payload
from app.core.mutator import BoundedMutator
from app.core.orchestrator import AcousticOrchestrator
from app.schemas import (
    FixMyNameRequest,
    FixMyNameResponse,
    HealthResponse,
    NameSurgeryRetestRequest,
    NameSurgeryRetestResponse,
    PresetsResponse,
    TelephoneTestRequest,
    TelephoneTestResponse,
)

logger = logging.getLogger("naampsyche.api")
SHA1_HEX_RE = re.compile(r"^[0-9a-f]{40}$")

router = APIRouter(prefix="/api", tags=["naampsyche"])


def _client_ip(request: Request) -> str:
    trust_proxy = os.getenv("TRUST_PROXY_HEADERS", "false").strip().lower() in ("1", "true", "yes")
    if trust_proxy:
        forwarded = request.headers.get("x-forwarded-for", "").strip()
        if forwarded:
            # Rightmost address appended by the trusted reverse proxy
            parts = [part.strip() for part in forwarded.split(",") if part.strip()]
            if parts:
                return parts[-1]
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


@router.get("/health", response_model=HealthResponse)
async def get_health(request: Request) -> HealthResponse:
    client: SarvamClient = request.app.state.sarvam_client
    cache: AudioLRUCache = request.app.state.audio_cache
    return HealthResponse(
        status="ok",
        git_sha=os.getenv("GIT_SHA", "dev"),
        mode="LIVE" if client.is_configured else "FIXTURE",
        active_channel_capability="phone_8khz_mulaw",
        cache_entries=cache.entry_count,
    )


@router.get("/presets", response_model=PresetsResponse)
async def get_presets() -> PresetsResponse:
    presets, languages, sample = list_presets_payload()
    return PresetsResponse(
        presets=presets,
        languages=languages,
        sample_shortlist=sample,
    )


@router.post("/telephone-test", response_model=TelephoneTestResponse)
async def post_telephone_test(
    payload: TelephoneTestRequest,
    request: Request,
    response: Response,
) -> TelephoneTestResponse:
    limiter: SlidingWindowRateLimiter = request.app.state.rate_limiter
    limiter.check_and_record(_client_ip(request), "telephone_test")

    orchestrator: AcousticOrchestrator = request.app.state.orchestrator
    result = await orchestrator.run_telephone_test(payload)

    response.headers["X-Timing-Ms"] = str(result.timing_ms)
    response.headers["X-Run-Id"] = result.run_id
    cache_hits = sum(1 for nr in result.results for c in nr.cells if c.cache_hit)
    logger.info(
        "telephone_test run_id=%s status=%s names=%d channel=%s timing_ms=%.1f calls=%d cache_hits=%d",
        result.run_id,
        result.status,
        len(result.results),
        result.channel_applied,
        result.timing_ms,
        result.upstream_calls_used,
        cache_hits,
    )
    return result


@router.post("/name-surgery/retest", response_model=NameSurgeryRetestResponse)
async def post_name_surgery_retest(
    payload: NameSurgeryRetestRequest,
    request: Request,
    response: Response,
) -> NameSurgeryRetestResponse:
    limiter: SlidingWindowRateLimiter = request.app.state.rate_limiter
    limiter.check_and_record(_client_ip(request), "telephone_test")

    orchestrator: AcousticOrchestrator = request.app.state.orchestrator
    result = await orchestrator.run_name_surgery_retest(payload)

    response.headers["X-Timing-Ms"] = str(result.timing_ms)
    response.headers["X-Run-Id"] = result.run_id
    logger.info(
        "name_surgery run_id=%s status=%s cells=%d timing_ms=%.1f calls=%d",
        result.run_id,
        result.status,
        len(result.name_result.cells),
        result.timing_ms,
        result.upstream_calls_used,
    )
    return result


@router.post("/fix-my-name", response_model=FixMyNameResponse)
async def post_fix_my_name(
    payload: FixMyNameRequest,
    request: Request,
    response: Response,
) -> FixMyNameResponse:
    limiter: SlidingWindowRateLimiter = request.app.state.rate_limiter
    limiter.check_and_record(_client_ip(request), "fix_my_name")

    mutator: BoundedMutator = request.app.state.mutator
    result = await mutator.run_fix_my_name(payload)

    response.headers["X-Timing-Ms"] = str(result.timing_ms)
    response.headers["X-Run-Id"] = result.run_id
    logger.info(
        "fix_my_name run_id=%s status=%s tested=%d timing_ms=%.1f calls=%d",
        result.run_id,
        result.status,
        len(result.mutations_tested),
        result.timing_ms,
        result.upstream_calls_used,
    )
    return result


@router.get("/audio/{sha1}")
async def get_audio_clip(sha1: str, request: Request) -> Response:
    if not SHA1_HEX_RE.fullmatch(sha1):
        raise HTTPException(status_code=400, detail="Invalid audio clip hash.")
    cache: AudioLRUCache = request.app.state.audio_cache
    audio_bytes = cache.get_audio(sha1)
    if audio_bytes is None:
        raise HTTPException(
            status_code=404,
            detail="Audio clip expired or not found in cache. Re-run the test to regenerate.",
        )
    return Response(
        content=audio_bytes,
        media_type="audio/wav",
        headers={"Cache-Control": "public, max-age=3600"},
    )
