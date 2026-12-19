# Decision log

Numbers are resolved-mode recall at 5 over the 33 retrieval hops, from `eval/eval_retrieval.py`
(`eval/results/history.csv`). "Kept?" is the gate Track A works to: keep a change only if resolved
recall does not drop and `app/ingest/verify.py` stays 29 of 29.

## Decision 1: Hybrid search (word search + embeddings + exact ids), not word search alone
- **Context:** BM25 alone found the right source in the top 5 for only 20 of 33 hops. Paraphrased and
  Hinglish questions ("Mere claim mein tyre pe depreciation...") share few literal words with the clause.
- **Options:** (a) BM25 only; (b) BM25 + dense embeddings (`bge-small-en-v1.5`) fused by rank; (c) dense only.
- **Chosen because:** adding embeddings and rank fusion took recall at 5 from **20 to 26 of 33**. Exact-id
  matching (clause C4A, section 7.3, LS/CL/2026/43) is kept on top so a question that names an id still lands
  on it. Adding the section heading to the word-search text took it to 27.
- **Trade-off:** a second index (embeddings) to build and ship, and ~384 floats per chunk. The app keeps a
  local BM25-only fallback so it still answers if the embedding model or Supabase is unavailable.
- **Revisit when:** a larger corpus makes an exact dense scan too slow (then add an HNSW index).

## Decision 2: Reject the cross-encoder reranker
- **Context:** a cross-encoder reranker on the top 30 candidates is the usual next accuracy lever.
- **Options:** (a) no reranker; (b) a cross-encoder reranker over the top 30.
- **Chosen because:** it **lowered** recall at 5 from **26 to 24 of 33** on this set — it reordered correct
  short clauses below plausible-looking longer passages — while adding a model load and latency. Rejected.
- **Trade-off:** we give up a technique that helps on larger, noisier corpora; on this corpus it hurt.
- **Revisit when:** the corpus grows enough that first-stage retrieval returns many near-duplicates.

## Decision 3: Linked chunks (references, defined terms) kept apart, not mixed into the ranked rules
- **Context:** a rule often depends on another section (4.7 "as defined in 1.16"; 7.3 uses a term defined in
  1.14). We want to surface those without polluting the ranked list of rules in force.
- **Options:** (a) merge linked chunks into the main ranked results; (b) return them in a separate `linked`
  list that keeps each chunk's own status.
- **Chosen because:** merging them into the ranked list lowered recall (off-topic links displaced real hits);
  a separate `linked` list, added one hop out from the top 5, raised coverage to **30 of 33** when counted,
  with no cost to the ranked list. Linked endorsements (E-05 withdrawn, E-09 proposed) stay visibly not in force.
- **Trade-off:** the answer composer must read two lists, not one.
- **Revisit when:** links are found to pull in more noise than signal on unseen questions.
