"""In-memory search over index/chunks.jsonl and index/embeddings.npy (PLAN.md RET-1, the no-Supabase fallback).

The judges run the service without Supabase, so this is the back end that must always work.

    search(query, role=..., as_of=...) -> SearchResult

Order of work, per PLAN.md rule 4 (access before the query):
  1. Filter: retrievable, LaneSure only, role allowed, file present in DATA_DIR, claim-file documents only for the
     claim asked about, optional wording version and document types. Records (authority 9) only for their own
     claim or when `doc_types` asks for them.
  2. Split: chunks in force on `as_of` go to `in_force`; drafts, proposals, withdrawn, lapsed, unreadable and
     not-yet-effective chunks go to `not_in_force`, kept for explanations.
  3. Rank inside each list: exact id matches first (C4A, E-07, 7.3, LS/CL/2026/43, G-114), then BM25 and dense
     ranks merged by reciprocal rank fusion.

No business rule or scenario answer lives here; dates, versions and statuses all come from chunk metadata.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi

from .claimfile import infer_claim_numbers
from .expand import LinkGraph

ROOT = Path(__file__).resolve().parents[2]
INDEX_DIR = Path(os.environ.get("INDEX_DIR", ROOT / "index"))
DATA_DIR = Path(os.environ.get("DATA_DIR", ROOT / "kit" / "data"))
RRF_K = 60
# Rank-fusion weights. Dense finds paraphrases ("hauled on a flatbed" for towing); BM25 finds rare words. On the
# gold set, BM25 at half weight beat equal weights (recall@5 15/19 against 14/19). Retune with eval/run_retrieval_eval.py.
W_BM25 = float(os.environ.get("RRF_W_BM25", "0.5"))
W_DENSE = float(os.environ.get("RRF_W_DENSE", "1.0"))
LINK_SEEDS, LINK_CAP = 5, 8  # PLAN_ACCURACY.md A2: links from the top 5, at most 8
NOT_A_RULE = 9  # PLAN.md 3.1 authority scale: 9 is letters, notes, calls and records
TEXT_SUFFIXES = {".md", ".txt"}  # files whose line ends differ between the kit zip and a git checkout

ROLE_RANK = {"customer": 0, "claims_executive": 1, "claims_manager": 2}

# Ids that documents already use. Full-text search splits or drops these, so they are matched exactly.
ID_PATTERNS = [
    re.compile(r"\bLS[/-]CL[/-]\d{4}[/-]\d{1,3}\b", re.I),  # circular numbers
    re.compile(r"\bRC-\d{4}-\d{2}\b", re.I),  # rate-card addenda
    re.compile(r"\bE-\d{2}\b"),  # endorsements
    re.compile(r"\bG-\d{3}\b"),  # garages
    re.compile(r"\b(?:Schedule|Annexure|Part)\s+[A-Z]\b"),
    re.compile(r"\b[A-Z]\d{1,2}[A-Z]?\b"),  # clauses: F1, C4A, N2, G2
    re.compile(r"\b\d{1,2}\.\d{1,2}\b"),  # manual sections: 7.3, 1.14
]
TOKEN = re.compile(r"[a-z0-9]+(?:[./-][a-z0-9]+)*")


def _singular(t: str) -> str | None:
    """A trailing-plural word mapped to its stem, so 'tyre' and 'tyres' meet (D2). Only plain alphabetic
    words of four or more letters; ids, numbers and 'ss' words (class, loss) are left alone. One rule, no
    dictionary: '-ies' to '-y', else drop a final '-s'."""
    if not t.isalpha() or len(t) < 4 or not t.endswith("s") or t.endswith("ss"):
        return None
    stem = t[:-3] + "y" if t.endswith("ies") and len(t) > 4 else t[:-1]
    return stem if stem != t else None


def tokenize(text: str) -> list[str]:
    """Lower-case words; keeps ids such as c4a, e-07, 7.3 and ls/cl/2026/43 whole, and adds their parts.
    A plural word also yields its singular stem, so a query and a document that differ only in number match."""
    out = []
    for t in TOKEN.findall(text.lower()):
        out.append(t)
        parts = re.split(r"[./-]", t)
        if len(parts) > 1:
            out.extend(p for p in parts if p)
        for p in ([t] if len(parts) == 1 else parts):
            s = _singular(p)
            if s:
                out.append(s)
    return out


def extract_ids(query: str) -> list[str]:
    seen = []
    for pat in ID_PATTERNS:
        for m in pat.findall(query):
            norm = re.sub(r"\s+", " ", m.upper().replace("-", "/") if m.upper().startswith("LS") else m)
            if norm not in seen:
                seen.append(norm)
    return seen


def _norm_id(s: str) -> str:
    return re.sub(r"[\s/_-]+", "", s.lower())


def _id_hit(chunk: dict, ident: str) -> bool:
    """True when the chunk's locator or document number names this id as a whole token."""
    key = _norm_id(ident)
    if chunk.get("doc_number") and _norm_id(chunk["doc_number"]) == key:
        return True
    loc_tokens = re.split(r"[\s,]+", chunk.get("locator") or "")
    loc_norm = _norm_id(chunk.get("locator") or "")
    if ident.lower().startswith(("schedule", "annexure", "part")):
        return loc_norm.startswith(key) or f",{ident.lower()}" in (chunk.get("locator") or "").lower().replace(" ", "")
    return any(_norm_id(t) == key for t in loc_tokens)


def _parse_date(s):
    if not s:
        return None
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def _file_hashes(data_dir: Path) -> set[str]:
    """sha256 of every file in DATA_DIR/documents, so a swapped data folder never returns old chunks (RET-1 caveat)."""
    out = set()
    for p in (data_dir / "documents").rglob("*"):
        if p.is_file():
            h = hashlib.sha256()
            with open(p, "rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block)
            out.add(h.hexdigest())
            if p.suffix.lower() in TEXT_SUFFIXES:
                # The kit zip ships Markdown with CRLF line ends; a git checkout has LF. The index was hashed on a
                # checkout, so the same file must be recognised with either line ending (found by eval_retrieval.py:
                # all 62 Markdown chunks were dropped when DATA_DIR was the unzipped kit).
                raw = p.read_bytes()
                for variant in (raw.replace(b"\r\n", b"\n"), raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")):
                    out.add(hashlib.sha256(variant).hexdigest())
    return out


@dataclass
class SearchResult:
    in_force: list[dict] = field(default_factory=list)  # rules that apply, ranked
    not_in_force: list[dict] = field(default_factory=list)  # drafts, proposals, superseded, unreadable: explanation only
    linked: list[dict] = field(default_factory=list)  # one hop from the top in-force hits: refs, definitions (expand.py)
    query_ids: list[str] = field(default_factory=list)


class LocalIndex:
    def __init__(self, index_dir: Path = INDEX_DIR, data_dir: Path = DATA_DIR, dense: bool = True):
        self.chunks = [json.loads(l) for l in open(index_dir / "chunks.jsonl", encoding="utf-8")]
        present = _file_hashes(data_dir)
        self.chunks = [c for c in self.chunks if c.get("sha256") in present]
        self.claim_no_inferred = infer_claim_numbers(self.chunks, data_dir, index_dir)  # field note, recording
        self.links = LinkGraph(self.chunks)
        self.bm25 = BM25Okapi([tokenize(f"{c['file']} {c['locator']} {c['text']}") for c in self.chunks])
        self.vecs = None
        self.embedder = None
        if dense:
            self._load_dense(index_dir)

    def _load_dense(self, index_dir: Path):
        try:
            meta = json.loads((index_dir / "embed_index.json").read_text(encoding="utf-8"))
            mat = np.load(index_dir / "embeddings.npy")
            row = {cid: i for i, cid in enumerate(meta["ids"])}
            from fastembed import TextEmbedding

            self.embedder = TextEmbedding(meta["model"], cache_dir=os.environ.get("FASTEMBED_CACHE_PATH") or None)
        except Exception as e:  # no model or no file: BM25 still answers
            print(f"retrieval: dense search off ({type(e).__name__}: {e})")
            return
        vecs = np.zeros((len(self.chunks), mat.shape[1]), dtype="float32")
        self.has_vec = np.zeros(len(self.chunks), dtype=bool)
        for i, c in enumerate(self.chunks):
            j = row.get(c["chunk_id"])
            if j is not None:
                vecs[i] = mat[j]
                self.has_vec[i] = True
        self.vecs = vecs

    # ---------- filtering ----------

    def _allowed(self, c: dict, role: str, wording_version, claim_no, doc_types) -> bool:
        if not c.get("retrievable", True):
            return False
        if (c.get("insurer") or "LaneSure") != "LaneSure":
            return False
        if ROLE_RANK.get(c.get("min_role") or "customer", 9) > ROLE_RANK.get(role, -1):
            return False
        if c.get("claim_no") and c["claim_no"] != claim_no:  # another claim's letters, notes, chats, calls
            return False
        if doc_types:
            if c.get("doc_type") not in doc_types:
                return False
        elif c.get("authority") == NOT_A_RULE and not (claim_no and c.get("claim_no") == claim_no):
            # letters, calls, emails and register rows are records, not rules: the database and timeline tools
            # answer from them, and as free text they swamp rule search. A claim's own file still comes back.
            return False
        if wording_version and c.get("doc_type") == "wording" and str(c.get("version")) != str(wording_version):
            return False
        return True

    @staticmethod
    def _in_force(c: dict, as_of: date, wording_version) -> bool:
        if c.get("status") != "in_force":
            return False
        if wording_version and c.get("doc_type") == "wording":
            return True  # the policy's own wording applies whatever date it is asked on
        start, end = _parse_date(c.get("effective_from")), _parse_date(c.get("effective_to"))
        return (start is None or start <= as_of) and (end is None or as_of <= end)

    # ---------- ranking ----------

    def _rank(self, query: str, idx: list[int], ids: list[str], use_dense: bool) -> list[tuple[int, float]]:
        if not idx:
            return []
        exact = [i for i in idx if any(_id_hit(self.chunks[i], q) for q in ids)]
        scores = dict.fromkeys(idx, 0.0)
        bm = self.bm25.get_scores(tokenize(query))
        for r, i in enumerate(sorted(idx, key=lambda i: -bm[i])):
            if bm[i] > 0:
                scores[i] += W_BM25 / (RRF_K + r + 1)
        if use_dense and self.vecs is not None:
            q = np.array(next(iter(self.embedder.query_embed([query]))), dtype="float32")
            q /= np.linalg.norm(q) + 1e-9
            sims = self.vecs @ q
            dense_idx = [i for i in idx if self.has_vec[i]]
            for r, i in enumerate(sorted(dense_idx, key=lambda i: -sims[i])):
                scores[i] += W_DENSE / (RRF_K + r + 1)
        for i in exact:
            scores[i] += 1.0  # an id the question names outranks any text similarity
        return sorted(scores.items(), key=lambda kv: -kv[1])

    def search(self, query: str, *, role: str, as_of: date, wording_version: str | None = None,
               claim_no: str | None = None, doc_types: list[str] | None = None, k: int = 8,
               use_dense: bool = True, use_exact: bool = True, use_links: bool = True) -> SearchResult:
        ids = extract_ids(query) if use_exact else []
        live, dormant = [], []
        for i, c in enumerate(self.chunks):
            if self._allowed(c, role, wording_version, claim_no, doc_types):
                (live if self._in_force(c, as_of, wording_version) else dormant).append(i)
        # claim-file documents for the claim asked about always come back: they are the claim's own record
        pinned = [i for i in live + dormant if claim_no and self.chunks[i].get("claim_no") == claim_no]

        def pack(ranked, n):
            out, seen = [], set()
            ranked_ids = {x for x, _ in ranked}
            for i, s in [(i, 9.0) for i in pinned if i in ranked_ids] + ranked:
                if i not in seen:
                    seen.add(i)
                    out.append((i, s))
            return out[:n]

        def chunk(i, **extra):
            return {**self.chunks[i], **extra}

        top = pack(self._rank(query, live, ids, use_dense), k)
        rest = pack(self._rank(query, dormant, ids, use_dense), max(3, k // 2))
        linked = []
        if use_links:
            seeds = [i for i, _ in top[:LINK_SEEDS]]
            for j, kind, s in self.links.linked(seeds, set(live) | set(dormant), {i for i, _ in top}, cap=LINK_CAP):
                linked.append(chunk(j, link=kind, linked_from=self.chunks[s]["cite"], in_force=j in set(live)))
        return SearchResult(
            in_force=[chunk(i, score=round(s, 4)) for i, s in top],
            not_in_force=[chunk(i, score=round(s, 4)) for i, s in rest],
            linked=linked,
            query_ids=ids,
        )


_INDEX: LocalIndex | None = None


def get_index() -> LocalIndex:
    global _INDEX
    if _INDEX is None:
        _INDEX = LocalIndex()
    return _INDEX


def search(query: str, *, role: str, as_of: date, wording_version: str | None = None, claim_no: str | None = None,
           doc_types: list[str] | None = None, k: int = 8) -> SearchResult:
    return get_index().search(query, role=role, as_of=as_of, wording_version=wording_version, claim_no=claim_no,
                              doc_types=doc_types, k=k)
