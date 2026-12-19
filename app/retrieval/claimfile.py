"""Fill a missing `claim_no` on claim-file records at start-up (docs/PLAN_ACCURACY.md task A1).

Some records name their claim only indirectly: the field note by its survey number (`SV-26-0002811`), the recording
as spoken digits ("CL 2600003158", with an extra zero heard). Without `claim_no`, asking about the claim never
returns them, and the claim-file filter in local.py cannot keep them away from other claims.

For each record (authority 9) with no `claim_no`:
  1. a claim the ingestion already resolved for that file (index/structured/calls.json and similar), else
  2. survey numbers in the file name or text, mapped through the `surveys` table, else
  3. claim numbers in the file name or text, written or spoken, checked against the `claims` table.
The value is set only when exactly one existing claim results. Changes are in memory; index/chunks.jsonl is not
written. The claims database is opened read-only (docs/PLAN.md rule 5).
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

NOT_A_RULE = 9
SURVEY = re.compile(r"\bSV-(\d{2})-(\d{7})\b", re.I)
CLAIM = re.compile(r"\bCL-(\d{2})-(\d{7})\b", re.I)
# spoken or OCR'd forms: "CL 2600003158", "CL-26 0003158", "C L 26-0003158"
CLAIM_LOOSE = re.compile(r"\bC\s?L[\s-]*((?:\d[\s-]?){9,11})(?!\d)", re.I)


def _open_ro(db_path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)


def _structured_claims(index_dir: Path) -> dict[str, str]:
    """file base name -> claim_no, from structured files that ingestion already resolved."""
    out: dict[str, str] = {}
    for p in (index_dir / "structured").glob("*.json"):
        try:
            items = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for it in items if isinstance(items, list) else []:
            if isinstance(it, dict) and it.get("file") and it.get("claim_no"):
                out[Path(it["file"]).name] = it["claim_no"]
    return out


def _loose_candidates(digits: str) -> set[str]:
    """Year is the first two digits, serial the last seven; extra digits in between were mis-heard."""
    return {f"CL-{digits[:2]}-{digits[-7:]}"} if len(digits) >= 9 else set()


def infer_claim_numbers(chunks: list[dict], data_dir: Path, index_dir: Path) -> int:
    """Set `claim_no` in place where exactly one existing claim is named. Returns how many chunks were set."""
    db_path = data_dir / "database" / "lanesure_claims.db"
    if not db_path.exists():
        return 0
    con = _open_ro(db_path)
    try:
        claims = {r[0] for r in con.execute("SELECT claim_no FROM claims")}
        survey_to_claim = dict(con.execute("SELECT survey_id, claim_no FROM surveys"))
    finally:
        con.close()
    resolved_by_file = _structured_claims(index_dir)

    n = 0
    for c in chunks:
        if c.get("claim_no") or c.get("authority") != NOT_A_RULE:
            continue
        found = set()
        known = resolved_by_file.get(c["file"])
        if known in claims:
            found = {known}
        else:
            text = f"{c['file']} {c.get('text') or ''}"
            surveys = {f"SV-{a}-{b}" for a, b in SURVEY.findall(text)}
            found = {survey_to_claim[s] for s in surveys if s in survey_to_claim}
            if not found:
                found = {f"CL-{a}-{b}" for a, b in CLAIM.findall(text)} & claims
            if not found:
                for m in CLAIM_LOOSE.findall(text):
                    found |= _loose_candidates(re.sub(r"\D", "", m)) & claims
        if len(found) == 1:
            c["claim_no"] = found.pop()
            c["claim_no_inferred"] = True
            n += 1
    return n
