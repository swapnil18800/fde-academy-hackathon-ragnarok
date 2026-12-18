"""Garage cashless status on any date: the 1 Nov 2026 register plus the bulletin events, replayed. Reusable at runtime."""
import datetime as dt, json, re
from pathlib import Path

MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}
DATE = r"(\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December) (\d{4})"


def pdate(s):
    m = re.search(DATE, s, re.I)
    return dt.date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1))) if m else None


def extract_events(bulletins):
    """bulletins: list of (filename, text). Returns sorted event list and the corrections applied."""
    ev, corr = [], []
    for fn, text in bulletins:
        wk = re.search(r"(\d{4}-\d{2}-\d{2})", fn)
        for line in text.splitlines():
            m = re.search(r"From " + DATE + r", garage (G-\d+) (.+?) (?:is|has) (suspended|back in|joined)", line, re.I)
            if m:
                d = dt.date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
                kind = {"suspended": "suspended", "back in": "cashless", "joined": "cashless"}[m.group(6).lower()]
                ev.append(dict(garage_id=m.group(4), date=d.isoformat(), status=kind, source=fn, text=line.strip("- ").strip()))
                continue
            m = re.search(r"Correction.*garage (G-\d+).*?(returned to|back in).*? from " + DATE + r", not " + DATE, line, re.I)
            if m:
                new = pdate(line.split("from", 1)[1]); old = pdate(line.split("not", 1)[1])
                corr.append(dict(garage_id=m.group(1), old=old.isoformat(), new=new.isoformat(), source=fn))
    for c in corr:
        for e in ev:
            if e["garage_id"] == c["garage_id"] and e["date"] == c["old"] and e["status"] == "cashless":
                e["date"], e["corrected_by"] = c["new"], c["source"]
    return sorted(ev, key=lambda e: (e["date"], e["garage_id"])), corr


def load(struct_dir):
    return json.loads((Path(struct_dir) / "garage_events.json").read_text(encoding="utf-8"))


def status_on(g: dict, garage_id: str, on) -> dict:
    """g = load(...). on = date or ISO string. Returns {cashless: bool, since, basis}."""
    on = dt.date.fromisoformat(on) if isinstance(on, str) else on
    base_date = dt.date.fromisoformat(g["baseline_as_of"])
    evs = [e for e in g["events"] if e["garage_id"] == garage_id]
    base = g["baseline"].get(garage_id)
    if base is None:
        return dict(cashless=None, basis="garage not in register")
    if on >= base_date:
        state, since = base, "register 2026-11-01"
        for e in evs:
            if dt.date.fromisoformat(e["date"]) > base_date and dt.date.fromisoformat(e["date"]) <= on:
                state, since = e["status"] == "cashless", e["date"] + " bulletin " + e["source"]
        return dict(cashless=state, basis=since)
    past = [e for e in evs if dt.date.fromisoformat(e["date"]) <= on]
    if past:
        e = past[-1]
        return dict(cashless=e["status"] == "cashless", basis=e["date"] + " bulletin " + e["source"])
    if evs:  # before its first event the garage was in the opposite state
        return dict(cashless=evs[0]["status"] != "cashless", basis="before first recorded event")
    return dict(cashless=base, basis="register 2026-11-01, no events")
