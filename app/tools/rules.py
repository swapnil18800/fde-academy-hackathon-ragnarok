"""The rule book: every rate, limit and date the calculator uses, read from the indexed wording at start-up.

No number is typed here (docs/PLAN.md rule 2). Each rule keeps the cite string of the chunk it was read from, so the
calculator's sources are the clauses it actually used. If DATA_DIR changes, the chunks change and so do the rules.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def _money(s: str) -> int:
    return int(re.sub(r"[^\d]", "", s))


def _d(s) -> date | None:
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


@dataclass
class Wording:
    version: str
    file: str = ""
    effective_from: date | None = None
    effective_to: date | None = None
    groups: dict = field(default_factory=dict)        # Schedule A part group (lower case) -> rate
    metal: list = field(default_factory=list)         # [(up to and including month | None, rate)]
    by_age_words: list = field(default_factory=list)  # part groups Schedule A sends to the age table
    deductible: list = field(default_factory=list)    # Schedule B [(up to and including cc | None, rupees)]
    total_loss_share: float | None = None             # clause C7
    consumables_cap: int | None = None                # clause C4A; None means in full
    cites: dict = field(default_factory=dict)         # locator -> cite string

    def cite(self, locator: str) -> str | None:
        return self.cites.get(locator)

    def part_rate(self, material: str, age_months: int) -> tuple[float, str]:
        stem = (material or "").lower()[:5]
        for name, rate in self.groups.items():
            if stem and re.search(r"\b" + re.escape(stem), name):
                return rate, name
        if stem and any(w.startswith(stem) for w in self.by_age_words):
            for upto, rate in self.metal:
                if upto is None or age_months <= upto:
                    return rate, f"{material} parts by vehicle age ({age_months} completed months)"
        return 0.0, f"no Schedule A group names '{material}'"

    def compulsory(self, engine_cc: int) -> int:
        for upto, amount in self.deductible:
            if upto is None or engine_cc <= upto:
                return amount
        return 0


@dataclass
class Addons:
    nil_dep_claims: int | None = None      # clause N3: how many claims a policy year
    nil_dep_excluded: str = ""             # clause N2: the part group left out
    nil_dep_max_age_years: int | None = None  # clause N4
    cites: dict = field(default_factory=dict)


class RuleBook:
    def __init__(self, chunks: list[dict]):
        self.wordings: dict[str, Wording] = {}
        self.addons = Addons()
        for c in chunks:
            if not c.get("retrievable", True) or c.get("status") != "in_force":
                continue  # drafts, archive copies and proposals never become rules
            if c.get("doc_type") == "wording" and c.get("version"):
                self._wording(c)
            elif c.get("doc_type") == "addon_wording":
                self._addon(c)
        for w in self.wordings.values():
            w.metal.sort(key=lambda t: (t[0] is None, t[0] or 0))
            w.deductible.sort(key=lambda t: (t[0] is None, t[0] or 0))

    def _wording(self, c: dict):
        v = str(c["version"]).lstrip("vV")
        w = self.wordings.setdefault(v, Wording(version=v))
        w.file = c["file"]
        w.effective_from = w.effective_from or _d(c.get("effective_from"))
        w.effective_to = w.effective_to or _d(c.get("effective_to"))
        loc, text = c["locator"], c["text"]
        w.cites[loc] = c["cite"]
        if loc == "Schedule A":
            for line in text.splitlines():
                line = line.strip()
                m = re.match(r"^(.*?)\s+(\d+(?:\.\d+)?)\s*%$", line)
                nil = re.match(r"^(.*?)\s+Nil$", line, re.I)
                if m and re.match(r"^(not\s+)?exceeding\b", m.group(1), re.I):
                    ub = re.search(r"not exceeding (\d+) (month|year)", m.group(1), re.I)
                    upto = int(ub.group(1)) * (12 if ub.group(2).lower() == "year" else 1) if ub else None
                    w.metal.append((upto, float(m.group(2)) / 100))
                elif m:
                    w.groups[m.group(1).lower()] = float(m.group(2)) / 100
                elif nil:
                    w.groups[nil.group(1).lower()] = 0.0
                elif re.search(r"\bby vehicle age\b", line, re.I):
                    w.by_age_words.append(line.lower().split()[0])
        elif loc == "Schedule B":
            for line in text.splitlines():
                m = re.search(r"([\d,]+)\s*cc\s*₹\s*([\d,]+)", line)
                if m:
                    upto = None if re.match(r"\s*above", line, re.I) else _money(m.group(1))
                    w.deductible.append((upto, _money(m.group(2))))
        elif loc == "clause C7":
            m = re.search(r"exceeds\s+(\d+)\s*%\s+of\s+the\s+IDV", text, re.I)
            if m:
                w.total_loss_share = int(m.group(1)) / 100
        elif loc == "clause C4A":
            m = re.search(r"up to\s*₹\s*([\d,]+)", text, re.I)
            w.consumables_cap = _money(m.group(1)) if m else None

    def _addon(self, c: dict):
        loc, text = c["locator"], c["text"]
        self.addons.cites[loc] = c["cite"]
        flat = re.sub(r"\s+", " ", text)
        m = re.search(r"first (\w+) own-damage claims", flat, re.I)
        if m and loc.startswith("clause N"):
            self.addons.nil_dep_claims = WORDS.get(m.group(1).lower()) or (int(m.group(1)) if m.group(1).isdigit() else None)
        m = re.match(r"^N\d+\s+(.+?) are not covered by this add-on", flat, re.I)
        if m:
            self.addons.nil_dep_excluded = m.group(1).lower()
        m = re.search(r"not more than (\d+) years old on the policy start date", flat, re.I)
        if m and loc.startswith("clause N"):
            self.addons.nil_dep_max_age_years = int(m.group(1))

    def version_for(self, start: date) -> str | None:
        """Clause A1/A2: the wording in force on the day the policy commenced governs it until it expires."""
        ok = [w for w in self.wordings.values() if w.effective_from and w.effective_from <= start
              and (w.effective_to is None or start <= w.effective_to)]
        if not ok:
            ok = [w for w in self.wordings.values() if w.effective_from and w.effective_from <= start]
        return max(ok, key=lambda w: w.effective_from).version if ok else None

    def current_versions(self, on: date) -> list[str]:
        return sorted(v for v, w in self.wordings.items() if w.effective_from and w.effective_from <= on
                      and (w.effective_to is None or on <= w.effective_to))
