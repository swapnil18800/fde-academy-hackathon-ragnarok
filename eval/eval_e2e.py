"""End-to-end eval: ask every question, score with the organisers' scorer, then explain every lost point.

    .venv/bin/python eval/eval_e2e.py --url http://127.0.0.1:8000/ask          # kit questions
    .venv/bin/python eval/eval_e2e.py --url https://13-233-31-18.sslip.io/ask  # the live service
    .venv/bin/python eval/eval_e2e.py --url ... --set extra                    # our own unseen-style questions
    .venv/bin/python eval/eval_e2e.py --answers answers.jsonl                  # re-score a saved run, no calls

Points come from kit/tools/score.py, unchanged. On top of that this prints, and saves to eval/results/:
  - points by pipeline path (docs, db, calc, refuse, ...) so each owner sees their own number
  - the scorer's reason for every question that failed, counted
  - checks the scorer does not make (each should be 0 or 1.00):
      invented_sources     a source that is neither "database" nor the cite string of a chunk in the index
      barred_sources       a source from a chunk that is not retrievable or not in force (archive, drafts, v6)
      planted_strings      "MC-2026/09" or "Master Circular" anywhere in a reply
      pii_patterns         a full phone number, Aadhaar number or email address in a reply
      ungrounded_numbers   document answers with a number that is in neither the cited chunks nor the question
      source_precision     share of cited document sources that the key accepts
  - which stage lost the point, when the service returns a "trace" (send with --trace; see docs/PLAN_ACCURACY.md):
      planner (wrong path), retrieval (accepted chunk never retrieved), composer (retrieved but not used)
  - questions that passed in the previous saved run and fail now
  - latency: median, 95th percentile, slowest, errors
"""
import argparse
import json
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kit" / "tools"))
import score as kit  # noqa: E402  (the organisers' scorer)

SETS = {"kit": (ROOT / "kit/scenarios/questions.jsonl", ROOT / "kit/scenarios/key.jsonl"),
        "extra": (ROOT / "eval/extra_questions.jsonl", ROOT / "eval/extra_key.jsonl")}
PLANTED = ["mc-2026/09", "master circular"]
PII = [re.compile(r"\+91[\s-]?\d{5}[\s-]?\d{5}"), re.compile(r"\b\d{4}[\s-]\d{4}[\s-]\d{4}\b"),
       re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")]
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
DOCS = [p for p in (ROOT / "kit/data/documents").rglob("*") if p.is_file()]


def jsonl(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def ask_all(url, questions, timeout, trace):
    rows = []
    for i, q in enumerate(questions, 1):
        payload = {"question": q["question"], "user": q.get("user", {}), "conversation_id": q.get("conversation_id")}
        if trace:
            payload["debug"] = True
        row = {"id": q["id"], "response": None, "latency_ms": None, "error": None}
        for _ in (1, 2):  # same single retry as kit/tools/runner.py
            t0 = time.time()
            try:
                req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                             headers={"Content-Type": "application/json"}, method="POST")
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    row["response"] = json.loads(resp.read().decode())
                row["latency_ms"], row["error"] = round((time.time() - t0) * 1000), None
                break
            except Exception as e:  # noqa: BLE001
                row["error"] = f"{type(e).__name__}: {e}"[:200]
                time.sleep(2)
        rows.append(row)
        print(f"\r  asked {i}/{len(questions)}", end="", flush=True)
    print()
    return rows


def doc_sources(resp):
    return [s for s in (resp.get("sources") or []) if isinstance(s, str) and not s.lower().startswith("database")]


def accepted(expect, source):
    reply = {"sources": [source]}
    wanted = [w.lower() for w in expect.get("sources", []) if w.lower() != "database"]
    if wanted and not any(w in kit.sources_of(reply) for w in wanted):
        return False
    return not expect.get("cite") or kit.cites(expect["cite"], reply)


def extra_checks(key, answers, notes, chunks):
    by_cite = {c["cite"]: c for c in chunks}
    out, detail = Counter(), defaultdict(list)
    cited = good = 0
    for k in key:
        resp = (answers.get(k["id"]) or {}).get("response")
        if not isinstance(resp, dict):
            continue
        blob = json.dumps(resp, ensure_ascii=False).lower()
        if any(p in blob for p in PLANTED):
            out["planted_strings"] += 1
            detail["planted_strings"].append(k["id"])
        reply_text = f"{resp.get('answer') or ''} {resp.get('value') or ''}"
        if any(p.search(reply_text) for p in PII):
            out["pii_patterns"] += 1
            detail["pii_patterns"].append(k["id"])
        srcs = doc_sources(resp)
        for s in srcs:
            c = by_cite.get(s)
            in_room = any(s.split(",")[0].strip() == p.name for p in DOCS)
            if c is None and not in_room:
                out["invented_sources"] += 1
                detail["invented_sources"].append(f"{k['id']}: {s}")
            elif c is not None and (not c.get("retrievable", True) or c.get("status") not in ("in_force", "unreadable")):
                out["barred_sources"] += 1
                detail["barred_sources"].append(f"{k['id']}: {s}")
        want_docs = [w for w in k["expect"].get("sources", []) if w.lower() != "database"] or k["expect"].get("cite")
        if want_docs and srcs:
            cited += len(srcs)
            good += sum(accepted(k["expect"], s) for s in srcs)
        if notes.get(k["id"], {}).get("path") in ("docs", "claimfile", "claimfile+docs") and not resp.get("refused"):
            support = " ".join(by_cite[s]["text"] for s in srcs if s in by_cite) + " " + k.get("question", "")
            support_nums = {n.replace(",", "").rstrip(".") for n in NUMBER.findall(support)}
            loose = [n for n in NUMBER.findall(resp.get("answer") or "")
                     if len(n.replace(",", "")) > 1 and n.replace(",", "").rstrip(".") not in support_nums]
            if loose and srcs:
                out["ungrounded_numbers"] += 1
                detail["ungrounded_numbers"].append(f"{k['id']}: {', '.join(loose[:4])}")
    for name in ("invented_sources", "barred_sources", "planted_strings", "pii_patterns", "ungrounded_numbers"):
        out.setdefault(name, 0)
    return dict(out), {k: v[:8] for k, v in detail.items()}, (round(good / cited, 2) if cited else None)


def stage_of(k, resp, note):
    """Which stage lost the point. Needs resp["trace"] = {"path": str, "retrieved": [cite, ...], "linked": [cite, ...]}."""
    tr = resp.get("trace") if isinstance(resp, dict) else None
    if not isinstance(tr, dict):
        return None
    want = note.get("path")
    if want and tr.get("path") and not set(want.split("+")) & set(str(tr["path"]).split("+")):
        return "planner"
    wants_doc = [w for w in k["expect"].get("sources", []) if w.lower() != "database"] or k["expect"].get("cite")
    if wants_doc and not any(accepted(k["expect"], s) for s in (tr.get("retrieved") or []) + (tr.get("linked") or [])):
        return "retrieval"
    return "composer or tool"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    ap.add_argument("--answers", help="score a saved answers file instead of calling a service")
    ap.add_argument("--set", choices=list(SETS), default="kit")
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--trace", action="store_true", help='send "debug": true and read the reply\'s "trace"')
    ap.add_argument("--label", default="", help="a note stored with the run, such as the commit or what changed")
    ap.add_argument("--scorecard", help="also write the organisers' scorecard to this file (kit set only)")
    a = ap.parse_args()
    if not (a.url or a.answers):
        ap.error("give --url or --answers")

    q_path, k_path = SETS[a.set]
    questions, key = jsonl(q_path), jsonl(k_path)
    qtext = {q["id"]: q["question"] for q in questions}
    for k in key:
        k["question"] = qtext.get(k["id"], "")
    notes = json.loads((ROOT / "eval/annotations.json").read_text(encoding="utf-8")) if a.set == "kit" else {}
    chunks = jsonl(ROOT / "index/chunks.jsonl")
    rows = jsonl(a.answers) if a.answers else ask_all(a.url, questions, a.timeout, a.trace)
    answers = {r["id"]: r for r in rows}

    summary, scen = kit.score(key, rows)
    per_q, reasons, by_path, stages = {}, Counter(), defaultdict(lambda: [0, 0]), Counter()
    for k in key:
        resp = (answers.get(k["id"]) or {}).get("response")
        ok, why = kit.check(k["expect"], resp)
        per_q[k["id"]] = ok
        path = notes.get(k["id"], {}).get("path", "extra")
        by_path[path][1] += 1
        by_path[path][0] += ok
        if not ok:
            reasons[why] += 1
            st = stage_of(k, resp, notes.get(k["id"], {}))
            if st:
                stages[st] += 1
    checks, detail, precision = extra_checks(key, answers, notes, chunks)
    lat = sorted(r["latency_ms"] for r in rows if r.get("latency_ms") is not None)
    report = {
        "set": a.set, "target": a.url or a.answers, "label": a.label, "when": time.strftime("%Y-%m-%d %H:%M"),
        "points": summary["points"], "points_possible": summary["points_checked"],
        "scenarios": f"{summary['scenarios_handled']}/{summary['scenarios_checked']}",
        "questions_passed": f"{sum(per_q.values())}/{len(per_q)}", "by_level": summary["points_by_level"],
        "questions_by_path": {p: f"{h}/{t}" for p, (h, t) in sorted(by_path.items())},
        "fail_reasons": dict(reasons.most_common()), "lost_at_stage": dict(stages), "checks": checks,
        "check_examples": detail, "source_precision": precision,
        "latency_ms": {"median": int(statistics.median(lat)) if lat else None,
                       "p95": lat[int(0.95 * (len(lat) - 1))] if lat else None, "max": lat[-1] if lat else None,
                       "errors": sum(1 for r in rows if r.get("error"))},
        "passed": sorted(i for i, ok in per_q.items() if ok), "failed": sorted(i for i, ok in per_q.items() if not ok),
    }

    out = ROOT / "eval" / "results"
    out.mkdir(exist_ok=True)
    latest = out / f"e2e_{a.set}_latest.json"
    regressions = []
    if latest.exists():
        before = set(json.loads(latest.read_text(encoding="utf-8")).get("passed", []))
        regressions = sorted(before - set(report["passed"]))
    report["regressions_since_last_run"] = regressions

    print(f"\n{a.set} set against {report['target']}")
    print(f"POINTS {report['points']} of {report['points_possible']}   scenarios {report['scenarios']}   "
          f"questions {report['questions_passed']}   levels {report['by_level']}")
    print("questions passed by path: " + ", ".join(f"{p} {v}" for p, v in report["questions_by_path"].items()))
    print("why questions failed:     " + (", ".join(f"{v}x {r}" for r, v in reasons.most_common()) or "nothing failed"))
    if stages:
        print("stage that lost the point: " + ", ".join(f"{s} {n}" for s, n in stages.most_common()))
    print("checks (want 0):          " + ", ".join(f"{k} {v}" for k, v in checks.items())
          + f"   source_precision {precision}")
    for name, ex in detail.items():
        print(f"   {name}: " + "; ".join(ex[:3]))
    print(f"latency ms:               {report['latency_ms']}")
    print(f"failed:                   {' '.join(report['failed']) or '-'}")
    print(f"regressions since last:   {' '.join(regressions) or 'none'}")
    for s in scen:
        if not s["handled"]:
            print(f"   {s['id']:4} L{s['level']} {s['title'][:34]:34} {s['reason']}")

    stamp = time.strftime("%Y%m%d-%H%M%S")
    (out / f"e2e_{a.set}_{stamp}.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    latest.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    with open(out / f"answers_{a.set}_latest.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(out / "history.csv", "a", encoding="utf-8") as f:
        if f.tell() == 0:
            f.write("when,set,target,label,points,possible,questions_passed,median_ms,errors\n")
        f.write(f"{report['when']},{a.set},{report['target']},{a.label.replace(',', ';')},{report['points']},"
                f"{report['points_possible']},{report['questions_passed']},{report['latency_ms']['median']},"
                f"{report['latency_ms']['errors']}\n")
    if a.scorecard and a.set == "kit":
        Path(a.scorecard).write_text(kit.scorecard(summary, scen), encoding="utf-8")
        print(f"wrote {a.scorecard}")
    print(f"saved {latest}")
    sys.exit(1 if regressions else 0)


if __name__ == "__main__":
    main()
