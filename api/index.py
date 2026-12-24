"""Vercel Python Serverless entrypoint exposing the FastAPI application."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("VERCEL", "1")
os.environ.setdefault("LLM_PROVIDER", "local_heuristic")
os.environ.setdefault("LLM_MODEL", "local-diagnostic-v1")

from app.core.bootstrap_demo import bootstrap_sqlite_demo
from app.main import app  # noqa: E402

# Ensure SQLite demo schema & recorded traces are ready on cold start
# even if ASGI lifespan hooks are skipped by a serverless adapter.
bootstrap_sqlite_demo()
