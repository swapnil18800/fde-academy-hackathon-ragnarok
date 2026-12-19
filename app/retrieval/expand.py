"""Linked chunks: follow references and defined terms one hop from the top hits (docs/PLAN_ACCURACY.md task A2).

A rule often needs a second chunk to be read correctly: Manual 7.3 (towing) needs Annexure C's endorsement E-07,
and its "Metro City" is defined in 1.14; 4.7 says "as defined in 1.16". These links are built once, at start-up,
from chunk metadata and text:

  ref      chunks named in a chunk's `refs` (locators in the same file, document numbers in any file)
  backref  chunks whose `refs` name this chunk
  cited    a section of the same file whose number appears in the text ("as defined in 1.16")
  term     the definition of a term the text uses ("Metro City" -> 1.14)
  usage    for a definition, chunks of the same file that use the term ("Towing" -> 7.3)

Linked chunks go in their own list, never mixed into `in_force` (measured: mixing lowered recall). Each keeps its
own `status`, so a proposed or withdrawn endorsement stays visibly not in force. Access filtering is the caller's:
only chunks the user may see are passed in as `allowed`.
"""
from __future__ import annotations

import re
from collections import defaultdict

# "1.16 Night-time loss: A loss that ..." -> number, term
DEFINITION = re.compile(r"^\s*(\d{1,2}\.\d{1,2})\s+([A-Z][A-Za-z0-9' /-]{1,40}?):\s")
SECTION_NO = re.compile(r"(?<![\d,.₹])(\d{1,2}\.\d{1,2})(?![\d,])")
LINK_ORDER = {"ref": 0, "cited": 1, "term": 2, "backref": 3, "usage": 4}
MAX_TERM_USERS = 12  # a term used all over its document ("Wording", "Circular") links nothing
MAX_USAGE_LINKS = 6  # a definition links back to its users only when they are few
PER_SEED = 3  # first pass: up to this many links from each seed, so one seed cannot take every slot


def _num(locator: str) -> str | None:
    m = re.fullmatch(r"(?:section|clause)\s+(\S+)", locator or "")
    return m.group(1) if m else None


class LinkGraph:
    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        self.out: dict[int, list[tuple[int, str]]] = defaultdict(list)
        by_file_loc: dict[tuple[str, str], int] = {}
        by_file_num: dict[tuple[str, str], int] = {}
        by_doc_number: dict[str, list[int]] = defaultdict(list)
        endorsements: dict[tuple[str, str], int] = {}
        for i, c in enumerate(chunks):
            by_file_loc[(c["file"], c["locator"].lower())] = i
            if n := _num(c["locator"]):
                by_file_num[(c["file"], n.lower())] = i
            if c.get("doc_number"):
                by_doc_number[_norm(c["doc_number"])].append(i)
            if m := re.search(r"endorsement\s+(E-\d+)", c["locator"]):
                endorsements[(c["file"], m.group(1))] = i

        def resolve(i: int, ref: str) -> list[int]:
            c = chunks[i]
            ref = ref.strip()
            if re.fullmatch(r"\d+", ref):  # a bare part number such as "4" names a whole part, not one chunk
                return []
            if c.get("doc_number") and _norm(ref) == _norm(c["doc_number"]):
                return []  # the chunk's own document number
            if ref.upper().startswith("LS/") or ref.upper().startswith("RC-"):
                return [j for j in by_doc_number.get(_norm(ref), []) if chunks[j]["file"] != c["file"]]
            if ref.startswith("E-") and (c["file"], ref) in endorsements:
                return [endorsements[(c["file"], ref)]]
            j = by_file_loc.get((c["file"], ref.lower()))
            if j is None:
                j = by_file_num.get((c["file"], ref.lower().removeprefix("section ").removeprefix("clause ")))
            return [j] if j is not None else []

        def add(i: int, j: int, kind: str):
            if i != j and all(j != x for x, _ in self.out[i]):
                self.out[i].append((j, kind))

        # references, both ways
        for i, c in enumerate(chunks):
            for ref in c.get("refs") or []:
                for j in resolve(i, ref):
                    add(i, j, "ref")
                    add(j, i, "backref")

        # section numbers named in the text, same file
        for i, c in enumerate(chunks):
            own = _num(c["locator"])
            for n in set(SECTION_NO.findall(c.get("text") or "")):
                if n != own and (j := by_file_num.get((c["file"], n))) is not None:
                    add(i, j, "cited")

        # defined terms, same file
        terms: dict[str, list[tuple[re.Pattern, int]]] = defaultdict(list)
        for i, c in enumerate(chunks):
            m = DEFINITION.match(c.get("text") or "")
            if m and _num(c["locator"]) == m.group(1):
                term = m.group(2).strip()
                terms[c["file"]].append((re.compile(rf"\b{re.escape(term)}s?\b", re.I), i))
        for file, defs in terms.items():
            members = [i for i, c in enumerate(chunks) if c["file"] == file]
            for pat, d in defs:
                users = [i for i in members if i != d and pat.search(chunks[i].get("text") or "")]
                if len(users) > MAX_TERM_USERS:
                    continue
                for u in users:
                    add(u, d, "term")
                    if len(users) <= MAX_USAGE_LINKS:
                        add(d, u, "usage")

        for i in self.out:
            self.out[i].sort(key=lambda jk: LINK_ORDER[jk[1]])

    def linked(self, seeds: list[int], allowed: set[int], exclude: set[int], cap: int = 8) -> list[tuple[int, str, int]]:
        """(chunk index, link kind, seed index) for chunks one hop from the seeds, in seed order, capped."""
        out, seen = [], set(exclude)
        for quota in (PER_SEED, None):  # first a fair share per seed, in seed order; then whatever is left
            for s in seeds:
                taken = 0
                for j, kind in self.out.get(s, []):  # already sorted strongest kind first
                    if quota is not None and taken >= quota:
                        break
                    if j in allowed and j not in seen:
                        seen.add(j)
                        out.append((j, kind, s))
                        taken += 1
        return out[:cap]


def _norm(s: str) -> str:
    return re.sub(r"[\s/_-]+", "", (s or "").lower())
