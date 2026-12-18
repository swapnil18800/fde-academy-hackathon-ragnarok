"""Recall at 1 and 5 for the retrieval gold set (eval/retrieval_gold.jsonl), against the local index.

    .venv/bin/python eval/run_retrieval_eval.py              # BM25 + dense + exact ids
    .venv/bin/python eval/run_retrieval_eval.py --no-dense   # BM25 baseline
    .venv/bin/python eval/run_retrieval_eval.py --no-exact

A gold row is a hit at n when one of the top n in-force chunks matches one of its expected (file, locator) pairs.
A null locator accepts any chunk of that file. Planner fields (as_of, wording_version, claim_no) are given in the row.
"""
import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.retrieval.local import LocalIndex  # noqa: E402

TODAY = date.fromisoformat(os.environ.get("TODAY", "2026-12-18"))


def matches(chunk, expect):
    return any(f in chunk["file"] and (loc is None or chunk["locator"] == loc) for f, loc in expect)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default=str(ROOT / "eval" / "retrieval_gold.jsonl"))
    ap.add_argument("--no-dense", action="store_true")
    ap.add_argument("--no-exact", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true", help="print the top 5 for every miss")
    a = ap.parse_args()

    idx = LocalIndex(dense=not a.no_dense)
    rows = [json.loads(l) for l in open(a.gold, encoding="utf-8") if l.strip()]
    h1 = h5 = 0
    for r in rows:
        res = idx.search(r["question"], role=r["role"], as_of=date.fromisoformat(r.get("as_of") or TODAY.isoformat()),
                         wording_version=r.get("wording_version"), claim_no=r.get("claim_no"), k=5,
                         use_dense=not a.no_dense, use_exact=not a.no_exact)
        top = res.in_force
        rank = next((i + 1 for i, c in enumerate(top) if matches(c, r["expect"])), None)
        h1 += rank == 1
        h5 += rank is not None
        print(f"{r['id']:5} {'rank ' + str(rank) if rank else 'MISS':7} top: {top[0]['cite'] if top else '-'}")
        if a.verbose and rank != 1:
            for c in top:
                print(f"        {c['score']:.4f}  {c['cite']}")
    n = len(rows)
    mode = "bm25" + ("" if a.no_dense else "+dense") + ("" if a.no_exact else "+exact")
    print(f"\n{mode}: recall@1 {h1}/{n} = {h1 / n:.2f}   recall@5 {h5}/{n} = {h5 / n:.2f}")


if __name__ == "__main__":
    main()
