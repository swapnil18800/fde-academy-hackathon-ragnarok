"""Paths and settings for the ingestion tool. Keys come from the environment or app/.env, never from code."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # repository root (this file is app/ingest/config.py)


def _load_env():
    for p in (ROOT / "app" / ".env", ROOT / ".env"):
        if p.exists():
            for line in p.read_text(encoding="utf-8-sig").splitlines():
                k, eq, v = line.strip().partition("=")
                if eq and not k.startswith("#") and v.strip():
                    os.environ.setdefault(k.strip(), v.strip())


_load_env()

DATA_DIR = Path(os.environ.get("DATA_DIR", ROOT / "kit" / "data"))
DOCS = DATA_DIR / "documents"
OUT = Path(os.environ.get("INDEX_DIR", ROOT / "index"))
CACHE = OUT / "media"  # model transcriptions by file hash: committed, so startup never re-reads a scan
STRUCT = OUT / "structured"

OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_BASE = os.environ.get("OPENROUTER_BASE", "https://openrouter.ai/api/v1")
# Model ids change often. Check https://openrouter.ai/models and override in app/.env.
VISION_MODELS = [m for m in os.environ.get("VISION_MODELS", "google/gemini-2.5-flash,qwen/qwen2.5-vl-72b-instruct").split(",") if m]
AUDIO_MODELS = [m for m in os.environ.get("AUDIO_MODELS", "google/gemini-2.5-flash").split(",") if m]
EMBED_MODEL = os.environ.get("EMBED_MODEL", "openai/text-embedding-3-small")
EMBED_BACKEND = os.environ.get("EMBED_BACKEND", "fastembed")  # fastembed (local, 384, the team default) | openrouter
LOCAL_EMBED_MODEL = os.environ.get("LOCAL_EMBED_MODEL", "BAAI/bge-small-en-v1.5")
SIU_PASSWORD = os.environ.get("SIU_PDF_PASSWORD", "")  # set in the shell only; never in a file in this repository
TODAY = os.environ.get("TODAY", "2026-12-18")  # PLAN rule 6: one constant, overridable

for d in (OUT, CACHE, STRUCT):
    d.mkdir(parents=True, exist_ok=True)
