"""Garage cashless status on a date, and dates found in a question.

The garage list of 1 November 2026 is the baseline; weekly bulletins suspend and reinstate garages, and one bulletin
corrects another. Ingestion wrote these as index/structured/garage_events.json, each with the bulletin it came from.
"""
from __future__ import annotations

import json
import re
from datetime import date
from functools import lru_cache

from app import config

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
DATE_RX = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(MONTHS) + r")\s+(\d{4})\b", re.I)
ISO_RX = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")


def dates_in(text: str) -> list[tuple[date, int]]:
    """Every calendar date written in the text, with its position."""
    out = []
    for m in DATE_RX.finditer(text):
        try:
            out.append((date(int(m.group(3)), MONTHS.index(m.group(2).lower()) + 1, int(m.group(1))), m.start()))
        except ValueError:
            pass
    for m in ISO_RX.finditer(text):
        try:
            out.append((date(int(m.group(1)), int(m.group(2)), int(m.group(3))), m.start()))
        except ValueError:
            pass
    return sorted(out, key=lambda t: t[1])


def long_date(d: date) -> str:
    return f"{d.day} {MONTHS[d.month - 1].capitalize()} {d.year}"


@lru_cache(maxsize=1)
def _events() -> dict:
    p = config.INDEX_DIR / "structured" / "garage_events.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"baseline": {}, "events": []}


def garage_status(garage_id: str, on: date) -> dict:
    g, gid = _events(), garage_id.upper()
    events = sorted((e for e in g.get("events", []) if e["garage_id"] == gid), key=lambda e: e["date"])
    past = [e for e in events if date.fromisoformat(e["date"]) <= on]
    base_day = date.fromisoformat(g["baseline_as_of"]) if g.get("baseline_as_of") else None
    known = gid in g.get("baseline", {}) or bool(events)
    if not known:
        return {"known": False, "garage_id": gid}
    if past:
        last = past[-1]
        return {"known": True, "garage_id": gid, "cashless": last["status"] == "cashless", "since": last["date"],
                "source_file": last["source"], "why": last.get("text", ""), "history": events}
    if events and (base_day is None or on < base_day):
        # before the first recorded change: the state that change ended
        first = events[0]
        return {"known": True, "garage_id": gid, "cashless": first["status"] != "cashless", "since": None,
                "source_file": first["source"], "why": f"The first recorded change is on {first['date']}: {first.get('text', '')}",
                "history": events}
    return {"known": True, "garage_id": gid, "cashless": bool(g["baseline"].get(gid)), "since": g.get("baseline_as_of"),
            "source_file": None, "why": f"Network garage list as of {g.get('baseline_as_of')}; no later bulletin changes it.",
            "history": events}


@lru_cache(maxsize=1)
def labour_rates() -> dict:
    p = config.INDEX_DIR / "structured" / "labour_rates.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
