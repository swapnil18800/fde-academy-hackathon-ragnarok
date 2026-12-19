"""Settings, read once. Nothing here is a business rule: rates, limits and dates come from the data (docs/PLAN.md rule 2)."""
import os
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Read app/.env if it exists. A variable already set in the environment wins, so the hidden test's DATA_DIR applies.
_ENV = ROOT / "app" / ".env"
if _ENV.exists():
    for _line in open(_ENV, encoding="utf-8-sig"):
        _key, _eq, _val = _line.strip().partition("=")
        if _eq and not _key.startswith("#") and _val.strip():
            os.environ.setdefault(_key.strip(), _val.strip())

DATA_DIR = Path(os.environ.get("DATA_DIR") or ROOT / "kit" / "data")
os.environ["DATA_DIR"] = str(DATA_DIR)  # app.retrieval.local reads the same value
INDEX_DIR = Path(os.environ.get("INDEX_DIR") or ROOT / "index")
CACHE_DIR = Path(os.environ.get("CACHE_DIR") or ROOT / "app" / ".cache")
TODAY = date.fromisoformat(os.environ.get("TODAY", "2026-12-18"))  # the scenario date, never the system clock
DB_PATH = DATA_DIR / "database" / "lanesure_claims.db"
ROLES = {"customer": 0, "claims_executive": 1, "claims_manager": 2}
