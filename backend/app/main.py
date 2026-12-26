"""FastAPI application factory, sanitized error boundaries, and optional SPA static mount."""

from __future__ import annotations

import logging
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.rate_limit import RateLimitExceededError, SlidingWindowRateLimiter
from app.api.routes import router as api_router
from app.clients.sarvam import (
    SarvamAuthError,
    SarvamClient,
    SarvamClientError,
    SarvamDailyLimitError,
    SarvamPaymentRequiredError,
)
from app.core.audio import AudioLRUCache
from app.core.mutator import BoundedMutator
from app.core.orchestrator import AcousticOrchestrator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("naampsyche.main")


def create_app(
    *,
    sarvam_client: SarvamClient | None = None,
    audio_cache: AudioLRUCache | None = None,
    rate_limiter: SlidingWindowRateLimiter | None = None,
    static_dist_dir: Path | None = None,
) -> FastAPI:
    load_dotenv()

    app = FastAPI(
        title="NaamPsyche Acoustic Lab API",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ],
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

    client = sarvam_client or SarvamClient()
    cache = audio_cache or AudioLRUCache()
    orchestrator = AcousticOrchestrator(client, cache, semaphore_width=6)
    mutator = BoundedMutator(client, orchestrator)
    limiter = rate_limiter or SlidingWindowRateLimiter()

    app.state.sarvam_client = client
    app.state.audio_cache = cache
    app.state.orchestrator = orchestrator
    app.state.mutator = mutator
    app.state.rate_limiter = limiter

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        first_msg = "Invalid request input."
        if errors:
            raw_msg = str(errors[0].get("msg", first_msg))
            first_msg = raw_msg.removeprefix("Value error, ")
        return JSONResponse(status_code=400, content={"detail": first_msg})

    @app.exception_handler(SarvamPaymentRequiredError)
    async def payment_required_handler(_: Request, exc: SarvamPaymentRequiredError) -> JSONResponse:
        return JSONResponse(status_code=402, content={"detail": exc.message})

    @app.exception_handler(SarvamAuthError)
    async def auth_error_handler(_req: Request, _exc: SarvamAuthError) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"detail": "Acoustic provider authentication is unavailable. Please try again later."},
        )

    @app.exception_handler(SarvamDailyLimitError)
    async def daily_limit_handler(_: Request, exc: SarvamDailyLimitError) -> JSONResponse:
        return JSONResponse(status_code=429, content={"detail": exc.message})

    @app.exception_handler(RateLimitExceededError)
    async def rate_limit_handler(_: Request, exc: RateLimitExceededError) -> JSONResponse:
        return JSONResponse(
            status_code=429,
            content={"detail": exc.message},
            headers={"Retry-After": str(exc.retry_after_s)},
        )

    @app.exception_handler(SarvamClientError)
    async def upstream_error_handler(_: Request, exc: SarvamClientError) -> JSONResponse:
        status = exc.status_code if exc.status_code in (400, 429, 502, 503, 504) else 503
        return JSONResponse(status_code=status, content={"detail": exc.message})

    @app.exception_handler(Exception)
    async def fallback_error_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error: %s", type(exc).__name__)
        return JSONResponse(status_code=500, content={"detail": "Unexpected server error."})

    app.include_router(api_router)

    # Mount built frontend SPA automatically when frontend/dist exists (used in S09 production bundle)
    default_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    dist_dir = static_dist_dir or default_dist
    if dist_dir.is_dir() and (dist_dir / "index.html").is_file():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        resolved_dist = dist_dir.resolve()

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str) -> FileResponse:
            if full_path == "api" or full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API route not found.")
            candidate = (resolved_dist / full_path).resolve()
            if full_path and candidate.is_file() and candidate.is_relative_to(resolved_dist):
                return FileResponse(candidate)
            return FileResponse(resolved_dist / "index.html")

    return app


app = create_app()
