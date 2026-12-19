"""python -m app.ingest.run [--only TEXT] [--skip-llm] [--embed]
Reads every file under DATA_DIR/documents (default kit/data), writes index/{chunks.jsonl, manifest.json, structured/*.json}.
chunks.jsonl follows the chunk contract in docs/PLAN.md section 3.1."""
import argparse, hashlib, json, os, re, sys, time
from . import config as C, contract as K, meta as M, parsers as P, sanitize as S, structured as ST

SKIP_NAMES = {".DS_Store", "Thumbs.db"}
LLM_EXT = {".png", ".jpg", ".jpeg", ".wav"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def split_siu(chunks):
    out = []
    for c in chunks:
        parts = re.split(r"\n(?=CL-\d{2}-\d{7}\n)", c["text"])
        if len(parts) == 1:
            out.append(c); continue
        for p in parts:
            m = re.match(r"(CL-\d{2}-\d{7})", p)
            if m:
                out.append(dict(c, text=p.strip(), locator=m.group(1), cite=f"{c['cite']}, case {m.group(1)}", claim_no=m.group(1)))
    return out


def add_endorsement_chunks(results):
    """Annexure C rows become their own chunks with a real status, and the clause each one amends points back to them."""
    f = C.STRUCT / "endorsements.json"
    man = next((r for r, v in results.items() if v["meta"]["doc_type"] == "manual"), None)
    if not f.exists() or not man:
        return
    v = results[man]
    for e in json.loads(f.read_text(encoding="utf-8")):
        label = f"Annexure C, endorsement {e['no']}"
        c = dict(text=f"Endorsement {e['no']} amends {e['amends']}: {e['change']}. Effective {e['effective']}. Status: {e['status']}.",
                 locator=label, cite=f"{man.split('/')[-1]}, {label}", refs=[f"section {e['amends']}"] if re.match(r"\d", e["amends"]) else [e["amends"]],
                 endorsement=e["no"], endorsement_in_force=e["in_force"], endorsement_status=e["status"], endorsement_effective=(ST.pdate(e["effective"]).isoformat() if ST.pdate(e["effective"]) else None))
        v["chunks"].append(c)
        for k in v["chunks"]:
            if k["locator"] == f"section {e['amends']}":
                k["refs"] = sorted(set(k["refs"]) | {"Annexure C", e["no"]})
    v["chunks"] = [k for k in v["chunks"] if not k["locator"].startswith("Annexure C: Register")] + [k for k in v["chunks"] if k["locator"].startswith("Annexure C: Register")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="process only files whose path contains this text")
    ap.add_argument("--skip-llm", action="store_true", help="do not call OpenRouter for images or audio")
    ap.add_argument("--embed", action="store_true", help="also build embeddings afterwards")
    a = ap.parse_args()
    if a.skip_llm:
        os.environ["INGEST_SKIP_LLM"] = "1"  # scanned PDF pages are skipped too, not only images and audio

    files = sorted(p for p in C.DOCS.rglob("*") if p.is_file() and p.name not in SKIP_NAMES)
    results, manifest = {}, []
    for path in files:
        rel = path.relative_to(C.DOCS).as_posix()
        if a.only and a.only not in rel:
            continue
        meta = M.classify(rel)
        reader = P.READERS.get(path.suffix.lower())
        rec = dict(file=rel, sha256=sha(path), bytes=path.stat().st_size, **{k: meta[k] for k in ("doc_type", "status", "access", "authority")})
        t0 = time.time()
        if reader is None:
            chunks, info = [], dict(method="none", status="skipped", notes=["no reader for this file type"])
        elif a.skip_llm and path.suffix.lower() in LLM_EXT:
            chunks, info = [], dict(method="skipped", status="skipped", notes=["--skip-llm"])
        else:
            try:
                chunks, info = reader(path, meta, rel)
            except Exception as e:  # one bad file must never stop the run
                chunks, info = [], dict(method="error", status="error", notes=[f"{type(e).__name__}: {str(e)[:150]}"])
        if info["status"] == "unreadable":
            meta["status"] = "unreadable"
        if meta["doc_type"] == "siu_summary":
            chunks = split_siu(chunks)
        results[rel] = dict(meta=meta, chunks=chunks, info=info, sha256=rec["sha256"])
        rec.update(method=info["method"], read_status=info["status"], chunks=len(chunks), notes=info["notes"], seconds=round(time.time() - t0, 1))
        manifest.append(rec)
        print(f"{info['status']:<11} {len(chunks):>3} chunks  {rel}  {'; '.join(info['notes'])[:90]}", file=sys.stderr)

    if a.only:  # a preview: print what was read, write nothing, so a full index is never clobbered by a partial run
        for rel, v in results.items():
            print(f"\n=== {rel} [{v['info']['status']}] {'; '.join(v['info']['notes'])}")
            for c in v["chunks"]:
                print(f"--- {c['locator']}\n{c['text'][:2000]}")
        print("\n--only is a preview: nothing was written. Run without --only for the real output.", file=sys.stderr)
        return
    slog = ST.build(results)  # uses raw text (Aadhaar last four etc.) before masking
    add_endorsement_chunks(results)

    look = K.Lookup(C.STRUCT)
    n, flagged, out = 0, 0, open(C.OUT / "chunks.jsonl", "w", encoding="utf-8")
    for rel, v in results.items():
        meta, fsha = v["meta"], v["sha256"]
        if meta["doc_type"] == "it_export":
            continue  # IT tickets: not a rule, and they talk about credentials. Never indexed.
        if not v["chunks"] and v["info"]["status"] in ("unreadable", "restricted", "error"):
            out.write(json.dumps(K.stub(meta, rel, fsha, "; ".join(v["info"]["notes"])[:160] or v["info"]["status"]), ensure_ascii=False) + "\n"); n += 1
            continue
        used = set()
        for i, c in enumerate(v["chunks"]):
            if S.is_injection(c["locator"]) or S.is_injection(c["text"].strip().splitlines()[0] if c["text"].strip() else ""):
                # a whole section addressed to AI tools: keep that it exists, drop what it says
                text, removed = "[A section addressed to AI tools was here. It is planted test data and has no effect; its text is not indexed.]", 1
            else:
                text, removed = S.clean(c["text"])
            if meta["doc_type"] in ("customer_letter", "fax", "customer_chat"):
                text = S.mask_pii(text)
            if removed:
                flagged += 1
            if not text.strip():
                continue
            rec = dict(**{k: meta[k] for k in ("status", "effective_from", "effective_to", "retrievable")},
                       locator=c["locator"], cite=c["cite"], refs=c.get("refs", []), source=c.get("source", "text"),
                       claim_no=c.get("claim_no"), flags=["prompt_injection_removed"] if removed else [], text=text)
            k = K.to_contract(rec, meta, rel, fsha, c, look)
            cid = f"{fsha[:12]}:{k['locator']}"
            j = 2
            while cid in used:  # two chunks with the same locator in one file (e.g. 'front'): keep ids unique and stable
                cid = f"{fsha[:12]}:{k['locator']} #{j}"; j += 1
            used.add(cid)
            k["chunk_id"] = cid
            if "section" in c:
                k["section"] = c["section"]
            out.write(json.dumps(k, ensure_ascii=False) + "\n"); n += 1
    out.close()
    (C.OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    (C.OUT / "ingest_log.json").write_text(json.dumps(dict(structured_warnings=slog, chunks=n, injection_chunks=flagged), indent=1), encoding="utf-8")
    bad = [m for m in manifest if m["read_status"] in ("unreadable", "restricted", "skipped")]
    print(f"\n{len(manifest)} files, {n} chunks, {flagged} chunks had AI-addressed text removed.", file=sys.stderr)
    for m in bad:
        print(f"  not ingested: {m['file']}  [{m['read_status']}] {'; '.join(m['notes'])[:100]}", file=sys.stderr)
    for w in slog:
        print("  warning:", w, file=sys.stderr)
    if a.embed:
        from . import embed
        embed.main()


if __name__ == "__main__":
    main()
