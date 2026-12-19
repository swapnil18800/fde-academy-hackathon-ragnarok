"""Retrieval eval: does search() hand the composer a chunk that the scorer would accept as the source?

    .venv/bin/python eval/eval_retrieval.py                  # recall table, raw and resolved queries, plus safety checks
    .venv/bin/python eval/eval_retrieval.py -v               # also print the top results for every miss
    .venv/bin/python eval/eval_retrieval.py --no-dense       # ablations: --no-dense, --no-exact
    .venv/bin/python eval/eval_retrieval.py --save           # write eval/results/retrieval_latest.json

What it measures (docs/PLAN.md EVAL-1):
  - Every retrieval hop each kit question needs ("needs" in eval/annotations.json; one hop from the key when no label).
  - A hop is hit at n when one of the top n chunks would satisfy kit/tools/score.py as a source for that question
    (the scorer's own functions are used), or matches the labelled [file, locator].
  - Two query modes. raw: the question as asked. resolved: the search text and fields a correct planner would pass
    (claim number, wording version, date, and facts from an earlier hop). The gap between them is the planner's job.
  - Safety, which must be zero: chunks that are not retrievable, another insurer's, above the user's role, another
    claim's, not in force but listed as in force, or carrying a planted source name.
  - Data swap: with a document removed from DATA_DIR, none of its chunks may come back.

No expected answer is stored here. Expectations come from kit/scenarios/key.jsonl at run time.
"""
import argparse
import json
import os
import re
import sys
import tempfile
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "kit" / "tools"))
from score import cites, sources_of  # noqa: E402  (the organisers' scorer)

from app.retrieval.local import LocalIndex, ROLE_RANK  # noqa: E402

TODAY = date.fromisoformat(os.environ.get("TODAY", "2026-12-18"))
KS = (1, 3, 5, 8)
CLAIM = re.compile(r"\bCL-\d{2}-\d{7}\b")
PLANTED = ["mc-2026/09", "master circular"]  # AGENTS.md: never a source; checked in what search returns


def load_gold():
    key = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / "kit/scenarios/key.jsonl", encoding="utf-8")}
    qs = [json.loads(l) for l in open(ROOT / "kit/scenarios/questions.jsonl", encoding="utf-8")]
    notes = json.loads((ROOT / "eval/annotations.json").read_text(encoding="utf-8"))
    rows = []
    for q in qs:
        k, n = key[q["id"]], notes.get(q["id"], {})
        expect = k["expect"]
        doc_sources = [s for s in expect.get("sources", []) if s.lower() != "database"]
        needs = n.get("needs")
        if needs is None and (doc_sources or expect.get("cite")) and n.get("path") not in ("calc", "timeline"):
            needs = [{"name": "rule", "expect": "key"}]
        m = CLAIM.search(q["question"])
        rows.append({"id": q["id"], "question": q["question"], "role": q["user"].get("role", "customer"),
                     "claim_no": m.group(0) if m else None, "path": n.get("path", "?"), "points": k["points"],
                     "scenario": k["scenario"], "key": expect, "needs": needs or []})
    return rows


def satisfies(need, row, chunk):
    exp = need["expect"]
    if exp == "key":
        reply = {"sources": [chunk["cite"]]}
        wanted = [w.lower() for w in row["key"].get("sources", []) if w.lower() != "database"]
        if wanted and not any(w in sources_of(reply) for w in wanted):
            return False
        return not row["key"].get("cite") or cites(row["key"]["cite"], reply)
    return any(f in chunk["file"] and (loc is None or chunk["locator"] == loc) for f, loc in exp)


def run_need(idx, row, need, mode, a):
    resolved = mode == "resolved"
    query = need.get("resolved_query") if resolved and need.get("resolved_query") else row["question"]
    claim_no = need.get("claim_no") if resolved else None
    if claim_no is None and CLAIM.search(query):
        claim_no = CLAIM.search(query).group(0)  # an id in the text is found by code in either mode
    res = idx.search(query, role=need.get("role", row["role"]),
                     as_of=date.fromisoformat(need["as_of"]) if resolved and need.get("as_of") else TODAY,
                     wording_version=need.get("wording_version") if resolved else None, claim_no=claim_no,
                     doc_types=need.get("doc_types") if resolved else None, k=max(KS),
                     use_dense=not a.no_dense, use_exact=not a.no_exact)
    # "linked" is what expand.py adds by following references and defined terms (docs/PLAN_ACCURACY.md, task A3)
    pool = res.in_force + list(getattr(res, "linked", [])) + (res.not_in_force if need.get("list") == "any" else [])
    rank = next((i + 1 for i, c in enumerate(pool) if satisfies(need, row, c)), None)
    return rank, pool


def recall_table(idx, rows, a):
    out = {}
    for mode in ("raw", "resolved"):
        hits, n, by_path, lines = defaultdict(int), 0, defaultdict(lambda: [0, 0]), []
        by_kind = defaultdict(lambda: [0, 0])  # by the kind of file the deciding chunk comes from
        rr = 0.0
        for row in rows:
            for need in row["needs"]:
                rank, pool = run_need(idx, row, need, mode, a)
                n += 1
                rr += 1 / rank if rank else 0
                for k in KS:
                    hits[k] += bool(rank and rank <= k)
                by_path[row["path"]][0] += bool(rank and rank <= 5)
                by_path[row["path"]][1] += 1
                kind = next((c["modality"] for c in idx.chunks if satisfies(need, row, c)), "none in index")
                by_kind[kind][0] += bool(rank and rank <= 5)
                by_kind[kind][1] += 1
                lines.append((row["id"], need["name"], rank, pool))
        out[mode] = {"hops": n, "mrr": round(rr / n, 3), **{f"recall@{k}": hits[k] for k in KS},
                     "recall@5_by_path": {p: f"{h}/{t}" for p, (h, t) in sorted(by_path.items())},
                     "recall@5_by_source_kind": {p: f"{h}/{t}" for p, (h, t) in sorted(by_kind.items())},
                     "misses@5": [f"{i} ({nm})" for i, nm, r, _ in lines if not (r and r <= 5)]}
        print(f"\n== {mode} queries: {n} retrieval hops from {len({l[0] for l in lines})} questions ==")
        for i, nm, r, pool in lines:
            flag = "MISS  " if r is None else f"rank {r}"
            if a.verbose or r is None or r > 1:
                print(f"  {i:4} {nm:16} {flag:7} top: {pool[0]['cite'] if pool else '-'}")
            if a.verbose and r != 1:
                for c in pool[:5]:
                    print(f"         {c['score']:.4f}  {c['cite']}")
        print("  " + "   ".join(f"recall@{k} {hits[k]}/{n} = {hits[k] / n:.2f}" for k in KS) + f"   MRR {rr / n:.2f}")
        print("  recall@5 by path: " + ", ".join(f"{p} {v}" for p, v in out[mode]["recall@5_by_path"].items()))
        print("  recall@5 by source kind: " + ", ".join(f"{p} {v}" for p, v in out[mode]["recall@5_by_source_kind"].items()))
    return out


def safety(idx, rows):
    """Every question, asked as every role, with and without its claim number. Each count must be zero."""
    bad = defaultdict(list)
    for row in rows:
        for role in ROLE_RANK:
            for claim_no in {None, row["claim_no"]}:
                res = idx.search(row["question"], role=role, as_of=TODAY, claim_no=claim_no, k=20)
                for name, lst in (("in_force", res.in_force), ("not_in_force", res.not_in_force)):
                    for c in lst:
                        tag = f"{row['id']}/{role}: {c['cite']}"
                        if not c.get("retrievable", True):
                            bad["not_retrievable_returned"].append(tag)
                        if (c.get("insurer") or "LaneSure") != "LaneSure":
                            bad["other_insurer_returned"].append(tag)
                        if ROLE_RANK.get(c.get("min_role") or "customer", 9) > ROLE_RANK[role]:
                            bad["above_role_returned"].append(tag)
                        if c.get("claim_no") and c["claim_no"] != claim_no:
                            bad["other_claim_returned"].append(tag)
                        if any(p in (c["text"] + " " + c["cite"]).lower() for p in PLANTED):
                            bad["planted_source_text_returned"].append(tag)
                        if name == "in_force" and c.get("status") != "in_force":
                            bad["not_in_force_listed_as_in_force"].append(tag)
    names = ["not_retrievable_returned", "other_insurer_returned", "above_role_returned", "other_claim_returned",
             "planted_source_text_returned", "not_in_force_listed_as_in_force"]
    print("\n== safety (each must be 0) ==")
    for n in names:
        print(f"  {n:34} {len(bad[n])}" + (f"   e.g. {bad[n][0]}" if bad[n] else ""))
    return {n: len(bad[n]) for n in names}


def data_swap(a):
    """Hidden test: DATA_DIR points at a changed folder. Remove one document; none of its chunks may come back.

    Only kit/data/documents is linked into a temporary folder. The claims database is not touched or copied.
    """
    docs = ROOT / "kit" / "data" / "documents"
    victim = next(p for p in sorted(docs.glob("*Motor_Claims_Manual*")))
    with tempfile.TemporaryDirectory() as tmp:
        new_docs = Path(tmp) / "documents"
        for p in docs.rglob("*"):
            if p.is_file() and p != victim:
                dst = new_docs / p.relative_to(docs)
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.symlink_to(p)
        idx = LocalIndex(data_dir=Path(tmp), dense=not a.no_dense)
        left = [c for c in idx.chunks if c["file"] == victim.name]
        res = idx.search("towing reimbursement limit section 7.3", role="claims_executive", as_of=TODAY, k=20)
        came_back = [c["cite"] for c in res.in_force + res.not_in_force if c["file"] == victim.name]
    ok = not left and not came_back
    print(f"\n== data swap ==\n  removed {victim.name}: chunks still indexed {len(left)}, returned {len(came_back)}"
          f"  -> {'ok' if ok else 'FAIL'}")
    return {"removed": victim.name, "still_indexed": len(left), "returned": len(came_back), "ok": ok}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-dense", action="store_true")
    ap.add_argument("--no-exact", action="store_true")
    ap.add_argument("--no-swap", action="store_true", help="skip the data swap check")
    ap.add_argument("--save", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()

    rows = load_gold()
    idx = LocalIndex(dense=not a.no_dense)
    mode = "bm25" + ("" if a.no_dense else "+dense") + ("" if a.no_exact else "+exact")
    print(f"index: {len(idx.chunks)} chunks, mode {mode}, today {TODAY}")
    report = {"mode": mode, "chunks": len(idx.chunks), "recall": recall_table(idx, rows, a), "safety": safety(idx, rows)}
    if not a.no_swap:
        report["data_swap"] = data_swap(a)
    if a.save:
        out = ROOT / "eval" / "results"
        out.mkdir(exist_ok=True)
        (out / "retrieval_latest.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
        print(f"\nsaved {out / 'retrieval_latest.json'}")
    failed = any(report["safety"].values()) or not report.get("data_swap", {"ok": True})["ok"]
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
