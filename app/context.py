"""Builds what the composer reads: the claim's own file, the rules in force, the chunks they point to, and what is
not in force. Search itself is app/retrieval/local.py; this module asks it several ways and follows references.

- Several queries, merged by reciprocal rank fusion: the question, the question with the claim's facts, and the
  question with each claim-file document's text (a field note that says "high use" finds the high-use rule).
- Linked chunks: sections a hit names, sections that name the hit, and definitions of terms it uses. They are
  appended, never mixed into the ranking (measured in docs/PLAN_ACCURACY.md: mixing lowers recall).
- Access is unchanged: every chunk passes the same role, claim and insurer filter as search results.
"""
from __future__ import annotations

import json
import re
from datetime import date

from app import config
from app.retrieval.local import get_index
from app.tools.db import CLAIM_RX

RRF_K = 60
SECTION_NO = re.compile(r"\b(\d{1,2}\.\d{1,2})\b")
DEFINITION = re.compile(r"^(\d{1,2}\.\d{1,2})\s+([A-Z][A-Za-z0-9 \-]{2,40}?):\s")
_READY = False
_TERMS: dict[str, dict] = {}


def prepare():
    """Once at start-up: give record chunks their claim number, and list the Manual's defined terms."""
    global _READY
    if _READY:
        return
    idx = get_index()
    _add_protected(idx)
    by_file = {}
    p = config.INDEX_DIR / "structured" / "calls.json"
    if p.exists():
        for call in json.loads(p.read_text(encoding="utf-8")):
            if call.get("claim_no"):
                by_file[call["file"].split("/")[-1]] = call["claim_no"]
    for c in idx.chunks:
        if not c.get("claim_no") and c.get("authority") == 9 and c.get("status") == "in_force":
            named = {m.upper() for m in CLAIM_RX.findall(c.get("text") or "")}
            if c["file"] in by_file:
                c["claim_no"] = by_file[c["file"]]
            elif len(named) == 1 and c.get("modality") not in ("csv", "xlsx"):
                c["claim_no"] = named.pop()
        m = DEFINITION.match(c.get("text") or "")
        if m and c.get("status") == "in_force" and c.get("retrievable", True):
            _TERMS[m.group(2).strip().lower()] = c
    _READY = True


def _add_protected(idx):
    """Open password-protected files in memory (app/restricted.py) and add their text, keeping the stub's role."""
    import numpy as np
    from rank_bm25 import BM25Okapi

    from app.restricted import open_protected
    from app.retrieval.local import tokenize

    stubs = [c for c in idx.chunks if c.get("status") == "unreadable" and "Encrypted" in (c.get("text") or "")]
    if not stubs:
        return
    try:
        extra = open_protected(stubs, config.DATA_DIR)
    except Exception as e:  # noqa: BLE001  a protected file must never stop the service
        print(f"protected files: not opened ({type(e).__name__})")
        return
    if not extra:
        return
    opened = {c["sha256"] for c in extra}
    for c in idx.chunks:
        if c.get("sha256") in opened and c.get("status") == "unreadable":
            c["retrievable"] = False  # the opened text replaces the stub
    idx.chunks.extend(extra)
    idx.bm25 = BM25Okapi([tokenize(f"{c['file']} {c['locator']} {c['text']}") for c in idx.chunks])
    if idx.vecs is not None:
        idx.vecs = np.vstack([idx.vecs, np.zeros((len(extra), idx.vecs.shape[1]), dtype="float32")])
        idx.has_vec = np.concatenate([idx.has_vec, np.zeros(len(extra), dtype=bool)])
    print(f"protected files: {len(extra)} chunks opened in memory")


def _label(idx, c, as_of, wording_version) -> str:
    if idx._in_force(c, as_of, wording_version):
        return "in force"
    if c.get("status") != "in_force":
        return f"NOT IN FORCE: {c.get('status')}"
    if c.get("effective_from") and str(c["effective_from"])[:10] > as_of.isoformat():
        return f"NOT IN FORCE: takes effect {str(c['effective_from'])[:10]}"
    return f"NOT IN FORCE: ended {str(c.get('effective_to'))[:10]}"


def _linked(idx, hits: list[dict], allowed: list[dict], cap: int = 12) -> list[dict]:
    """Two passes, so explicit references come first: (1) sections, annexures and endorsements a hit names;
    (2) chunks that name a hit, neighbouring clauses of the same part, and definitions of terms a hit uses."""
    out, seen = [], {c["chunk_id"] for c in hits}

    def add(c):
        if c["chunk_id"] not in seen and len(out) < cap:
            seen.add(c["chunk_id"])
            out.append(c)

    def tail(locator: str) -> str:
        return locator.replace("section ", "").replace("clause ", "").split(", ")[-1].replace("endorsement ", "")

    for h in hits:  # pass 1: what each hit names
        mine = tail(h["locator"])
        names = {str(r).replace("section ", "").strip() for r in (h.get("refs") or []) if len(str(r)) > 1}
        names |= set(SECTION_NO.findall((h.get("text") or "")[6:]))
        names.discard(mine)
        if not names:
            continue
        for c in allowed:
            t = tail(c["locator"])
            same = c["file"] == h["file"]
            manual_like = c.get("doc_type") in ("manual", "sop", "wording", "addon_wording")
            if (same or manual_like) and (t in names or c["locator"] in names) and (same or SECTION_NO.fullmatch(t)):
                add(c)
    for h in hits:  # pass 2: what points at each hit, its neighbours, and the terms it uses
        mine = tail(h["locator"])
        low = (h.get("text") or "").lower()
        defined = DEFINITION.match(h.get("text") or "")
        series = re.match(r"clause ([A-Z]+)(\d+)$", h["locator"])
        for c in allowed:
            if c["chunk_id"] in seen or c["file"] != h["file"]:
                continue
            m = re.match(r"clause ([A-Z]+)(\d+)$", c["locator"])
            if mine and len(mine) > 2 and mine in {str(r).replace("section ", "").strip() for r in (c.get("refs") or [])}:
                add(c)  # a chunk that names the hit (an endorsement that amends it)
            elif SECTION_NO.fullmatch(mine) and re.search(r"(?<![\d.])" + re.escape(mine) + r"(?![\d.])", (c.get("text") or "")[6:]):
                add(c)  # a section whose text cites the hit's number
            elif defined and re.search(r"\b" + re.escape(defined.group(2).strip().lower()) + r"\b", (c.get("text") or "").lower()):
                add(c)  # a rule that uses the term the hit defines
            elif series and m and h.get("doc_type") in ("wording", "addon_wording") and m.group(1) == series.group(1) \
                    and abs(int(m.group(2)) - int(series.group(2))) <= 2:
                add(c)  # the neighbouring clauses of the same part: "subject to the clauses below"
        for term, d in _TERMS.items():
            if d["chunk_id"] not in seen and re.search(r"\b" + re.escape(term) + r"\b", low) and d in allowed:
                add(d)  # the definition of a term the hit uses
    return out


def build(queries: list[str], *, role: str, as_of: date, wording_version: str | None = None, claim_no: str | None = None,
          doc_types: list[str] | None = None, k: int = 18) -> dict:
    prepare()
    idx = get_index()
    fused, by_id, dormant = {}, {}, {}
    for qi, q in enumerate(dict.fromkeys(x for x in queries if x and x.strip())):
        res = idx.search(q, role=role, as_of=as_of, wording_version=wording_version, claim_no=claim_no,
                         doc_types=doc_types, k=k)
        for r, c in enumerate(res.in_force):
            fused[c["chunk_id"]] = fused.get(c["chunk_id"], 0.0) + (1.0 if qi == 0 else 0.8) / (RRF_K + r + 1)
            by_id[c["chunk_id"]] = c
        for r, c in enumerate(res.not_in_force):
            dormant.setdefault(c["chunk_id"], c)
    ranked = [by_id[i] for i, _ in sorted(fused.items(), key=lambda kv: -kv[1])]
    claim_file = [c for c in ranked if claim_no and c.get("claim_no") == claim_no]
    rules = [c for c in ranked if not (claim_no and c.get("claim_no") == claim_no)][:k]
    allowed = [c for c in idx.chunks if idx._allowed(c, role, wording_version, claim_no, None)]
    linked = _linked(idx, claim_file[:2] + rules, allowed)[:7]  # room for the second hop (7.3 -> its endorsements)
    linked += _linked(idx, [c for c in linked if idx._in_force(c, as_of, wording_version)][:4],
                      [c for c in allowed if c["chunk_id"] not in {x["chunk_id"] for x in rules + linked}], cap=4)
    live = [c for c in linked if idx._in_force(c, as_of, wording_version)]
    off = [c for c in linked if not idx._in_force(c, as_of, wording_version)] + [c for c in list(dormant.values())[:5]]
    seen, off_unique = set(), []
    for c in off:
        if c["chunk_id"] not in seen:
            seen.add(c["chunk_id"])
            off_unique.append(c)
    for group in (claim_file, rules, live, off_unique):
        for c in group:
            c["_label"] = _label(idx, c, as_of, wording_version)
    return {"claim_file": claim_file[:6], "in_force": rules, "linked": live, "not_in_force": off_unique[:8]}
