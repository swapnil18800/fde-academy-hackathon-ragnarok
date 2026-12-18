"""python -m app.ingest.push_supabase [--dry-run]
Upserts index/chunks.jsonl (+ index/embeddings.npy) into Supabase `chunks`, and index/manifest.json into `documents`,
then deletes rows whose file hash is no longer in the index, so a changed data folder never leaves old answers behind.
Needs SUPABASE_URL and SUPABASE_SERVICE_KEY in app/.env. The service key stays on a laptop and the server, never in git.
Run app/ingest/supabase_chunks.sql in the SQL Editor once first."""
import json, os, sys
import numpy as np
import requests
from . import config as C

URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")
COLS = ["chunk_id", "sha256", "file", "path", "locator", "text", "modality", "doc_type", "doc_subtype", "version", "doc_number",
        "issued_on", "effective_from", "effective_to", "status", "authority", "region", "cause", "insurer", "min_role", "claim_no",
        "refs", "supersedes", "ocr_confidence", "reader", "cite", "section", "flags", "retrievable"]


def headers(**extra):
    h = {"apikey": KEY, "Content-Type": "application/json", **extra}
    if KEY.startswith("eyJ"):  # legacy JWT keys also go in Authorization; sb_secret_ keys do not
        h["Authorization"] = "Bearer " + KEY
    return h


def call(method, path, rows=None):
    r = requests.request(method, f"{URL}/rest/v1/{path}", timeout=120, data=None if rows is None else json.dumps(rows),
                         headers=headers(Prefer="resolution=merge-duplicates,return=minimal"))
    if r.status_code >= 300:
        sys.exit(f"{method} {path.split('?')[0]}: HTTP {r.status_code} {r.text[:300]}")


def main():
    dry = "--dry-run" in sys.argv
    if not dry and not (URL.startswith("https://") and KEY):
        sys.exit("Set SUPABASE_URL (https://<ref>.supabase.co) and SUPABASE_SERVICE_KEY in app/.env first.")
    chunks = [json.loads(l) for l in open(C.OUT / "chunks.jsonl", encoding="utf-8")]
    idx = json.loads((C.OUT / "embed_index.json").read_text(encoding="utf-8"))
    if idx.get("dim") != 384:
        sys.exit(f"Embeddings are {idx.get('dim')}-dim from {idx['model']}; the table takes 384 (bge-small-en-v1.5). Run python -m app.ingest.embed.")
    arr = np.load(C.OUT / "embeddings.npy")
    vec = {i: arr[n] for n, i in enumerate(idx["ids"])}
    rows = []
    for c in chunks:
        r = {k: c.get(k) for k in COLS}
        v = vec.get(c["chunk_id"])
        r["embedding"] = None if v is None else "[" + ",".join(f"{x:.5f}" for x in v) + "]"
        rows.append(r)
    docs = [dict(sha256=m["sha256"], file=m["file"].split("/")[-1], path=m["file"], doc_type=m["doc_type"], status=m["status"],
                 read_status=m["read_status"], method=m["method"], chunks=m["chunks"], notes=m["notes"])
            for m in json.loads((C.OUT / "manifest.json").read_text(encoding="utf-8"))]
    print(f"{len(rows)} chunks ({sum(r['embedding'] is not None for r in rows)} with vectors, model {idx['model']}), {len(docs)} documents")
    if dry:
        print("DRY RUN, nothing sent."); return
    call("POST", "documents?on_conflict=sha256", docs)
    for s in range(0, len(rows), 100):
        call("POST", "chunks?on_conflict=chunk_id", rows[s:s + 100])
        print(f"chunks {min(s + 100, len(rows))}/{len(rows)}")
    keep = ",".join(sorted({d["sha256"] for d in docs}))
    call("DELETE", f"chunks?sha256=not.in.({keep})")
    call("DELETE", f"documents?sha256=not.in.({keep})")
    print("Pushed. Rows from files no longer in the data folder were deleted.")


if __name__ == "__main__":
    main()
