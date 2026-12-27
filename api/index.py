"""Vercel Python ASGI entrypoint exporting the NaamPsyche FastAPI application."""

from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Default stateless serverless settings on Vercel unless explicitly overridden
os.environ.setdefault("INLINE_AUDIO_DATA_URI", "true")
os.environ.setdefault("TRUST_PROXY_HEADERS", "true")
if os.getenv("VERCEL_GIT_COMMIT_SHA") and not os.getenv("GIT_SHA"):
    os.environ["GIT_SHA"] = os.environ["VERCEL_GIT_COMMIT_SHA"][:7]

from app.main import create_app

app = create_app()
