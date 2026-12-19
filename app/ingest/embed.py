"""python -m app.ingest.embed   Builds index/embeddings.npy (float32, L2-normalised) and index/embed_index.json for every chunk.

Default backend: fastembed with BAAI/bge-small-en-v1.5 (384 dimensions), as docs/PLAN.md section 2 fixes. It runs locally,
needs no key and is the same model the service uses for the query, so stored and query vectors are comparable.
EMBED_BACKEND=openrouter switches to an API model; its vectors are a different size and must not go into the shared table.
"""
import json
import numpy as np
from . import config as C


def chunk_text_for_embedding(c):
    """Metadata goes into the embedded string so the same words in v3 and v5, or in force and proposed, land apart."""
    head = f"[{c['doc_type']} {c.get('version') or ''} | {c['file']}, {c['locator']} | status {c['status']}"
    if c.get("effective_from"):
        head += f" | effective from {c['effective_from']}"
    if c.get("region"):
        head += f" | region {', '.join(c['region'])}"
    return head + "]\n" + c["text"][:3000]


def load_chunks():
    return [json.loads(l) for l in open(C.OUT / "chunks.jsonl", encoding="utf-8")]


def main():
    chunks = load_chunks()
    texts = [chunk_text_for_embedding(c) for c in chunks]
    if C.EMBED_BACKEND == "openrouter":
        from . import openrouter as OR
        vecs, model = np.array(OR.embed(texts), dtype="float32"), C.EMBED_MODEL
    else:
        from fastembed import TextEmbedding
        model = C.LOCAL_EMBED_MODEL
        vecs = np.array(list(TextEmbedding(model).embed(texts, batch_size=64)), dtype="float32")
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9
    np.save(C.OUT / "embeddings.npy", vecs)
    (C.OUT / "embed_index.json").write_text(json.dumps(dict(model=model, dim=int(vecs.shape[1]), ids=[c["chunk_id"] for c in chunks]), indent=1), encoding="utf-8")
    print(f"embedded {len(chunks)} chunks with {model}, dim {vecs.shape[1]}")


if __name__ == "__main__":
    main()
