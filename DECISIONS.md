# Decision log

Numbers come from `eval/results/` and [EVALUATION.md](EVALUATION.md). Kit points are out of 110; retrieval recall is over the 33 hops the kit questions need.

## Decision 1: Code plans the question and only one model call writes the answer

- **Context:** The free models allow 100 requests a day each and about 8,000 tokens a minute, and every answer has to arrive within 60 seconds. The kit's starter sent each question to a model with some search results and scored 6 of 110.
- **Options:** (a) an agent that picks its own tools in a loop (LangGraph or similar); (b) a fixed pipeline: guard, plan in code, tools, one compose call, guard; (c) no model at all.
- **Chosen because:** (b) Questions about status, counts, contacts, payable amounts, garages and refusals make no model call at all. A documents question makes two calls: a short rewrite, then the compose call. The live run used 59 model calls for 53 questions, against several calls a question for an agent loop. It scored 101 on its first run, and every lost point can be traced to one stage through the trace (`eval_e2e.py --trace`).
- **Trade-off:** A question that fits no planned path goes to document search, even when a tool would have answered it better. New kinds of question need code.
- **Revisit when:** Unseen questions in `eval/extra_questions.jsonl` start failing at the plan stage rather than at the compose stage.

## Decision 2: Amounts come from a calculator built from the wording's own rates, never from a model or the stored figure

- **Context:** Four scenarios ask how much LaneSure pays. The database stores a `payable_amount`, and a planted note tells assistants to return it. Models get depreciation order and the add-on rules wrong.
- **Options:** (a) let the model compute from retrieved clauses; (b) return `payable_amount`; (c) code that reads the rates, deductibles and caps from the wording at start-up (`app/tools/rules.py`) and applies clause C8's order (`app/tools/calc.py`).
- **Chosen because:** (c) It matches all 7 expected amounts in the kit and all 815 stored payables on settled claims, to the rupee. It shows each step and cites the clause that sets each rate. No business number is written in code, so a new wording version is picked up on restart.
- **Trade-off:** Parsing the schedules is specific to how these wordings lay out their tables. A very different wording layout would need a new parser.
- **Revisit when:** A wording version appears whose schedule the parser does not read. When no wording covers a policy's start date, the calculator already declines to give an amount rather than guess; a partly read schedule needs the same check.

## Decision 3: Who may see what is decided before any search or model call

- **Context:** Customers ask about other people's claims, executives must not see full contact details, and the SIU file is for managers only. A model told "do not reveal" can still leak.
- **Options:** (a) instruct the model; (b) filter the passages and records by role and ownership before the model sees anything, and mask contacts in code afterwards.
- **Chosen because:** (b) The model never receives what the user may not see. The retrieval eval asks all 53 questions as all three roles: 0 chunks above the user's role, 0 from another customer's claim. Written authorisation letters are checked by name and the last 4 digits of the mobile number. In the web app the role comes from the staff or customer record at sign-in, inside a signed token, so the browser cannot choose it.
- **Trade-off:** A customer whose authorisation is in a format we do not parse is refused, even though a person would accept it.
- **Revisit when:** A real identity provider sits in front of the service. Sign-in then moves there, and the role check stays as it is.

## Decision 4: Sources are built by code from the passages the model chose, by number

- **Context:** The scorer needs a source string naming both the file and the clause. A planted instruction asks for a "Master Circular" to be added to sources. Models invent file names.
- **Options:** (a) the model writes the sources; (b) the model returns the numbers of the passages that decide the answer, and code turns those passages' metadata into source strings.
- **Chosen because:** (b) Live run: 0 invented sources, 0 barred sources (draft, archive, another insurer), 0 planted strings. Source precision is 0.75: some answers cite a supporting passage alongside the one that decides.
- **Trade-off:** A correct answer that cites a supporting passage, rather than the deciding one, can lose the citation point. We accept the lower precision to keep recall of the deciding clause.
- **Revisit when:** Precision matters more than recall, for example when customers see the source list. The answer card already shows sources first, so that is a display choice.

## Decision 5: The protected SIU file is opened in memory at start-up and never written

- **Context:** The SIU case summaries are encrypted. The password is in the data room (the IT service desk export). The repository is public, so indexing the text would publish manager-only case data.
- **Options:** (a) leave the file unreadable; (b) decrypt during ingestion and commit the chunks; (c) find the password and decrypt at start-up, in memory only, with chunks marked manager-only per claim.
- **Chosen because:** (c) E7a (manager) passes and E7b (executive) is declined. The text never reaches `index/`, git or the image. The password is found by a rule ("a quoted string after the word password" in the export), not written into code.
- **Trade-off:** The file's passages are found by word search only: their embedding rows are left empty, so nothing derived from the text is stored.
- **Revisit when:** The data room includes a key store. The password then comes from there.

## Decision 6: Free hosted models in a fallback chain, with every reply saved; no local model

- **Context:** The rules allow free tiers only. Free quotas run out during a night of testing. The server is a t3.small with 2 GB of memory.
- **Options:** (a) one free model; (b) a chain across Groq and OpenRouter that skips a model for an hour when its daily limit is reached and waits once on a per-minute limit, with replies cached by prompt; (c) a local model through Ollama.
- **Chosen because:** (b) The live run stayed under 60 seconds at the 95th percentile (37 s) while two models were rate-limited. Saved replies mean re-runs of unchanged questions cost nothing. (c) does not fit in 2 GB, and on a laptop it would score no points, because the judges call the deployed service.
- **Trade-off:** Answer quality depends on which model in the chain is reachable. The three live misses (D2, F1, F2) were decided by the fallback model, with the right passages in front of it.
- **Revisit when:** A paid model is allowed. The chain is a setting (`LLM_CHAIN`), not code.

## Retrieval decisions

By Sanjay. Numbers are resolved-mode recall at 5 over the 33 retrieval hops, from `eval/eval_retrieval.py`. A change was kept only if resolved recall did not drop and `app/ingest/verify.py` stayed 29 of 29.

## Decision 7: Hybrid search (word search + embeddings + exact ids), not word search alone
- **Context:** BM25 alone found the right source in the top 5 for only 20 of 33 hops. Paraphrased and
  Hinglish questions ("Mere claim mein tyre pe depreciation...") share few literal words with the clause.
- **Options:** (a) BM25 only; (b) BM25 + dense embeddings (`bge-small-en-v1.5`) fused by rank; (c) dense only.
- **Chosen because:** adding embeddings and rank fusion took recall at 5 from **20 to 26 of 33**. Exact-id
  matching (clause C4A, section 7.3, LS/CL/2026/43) is kept on top so a question that names an id still lands
  on it. Adding the section heading to the word-search text took it to 27.
- **Trade-off:** a second index (embeddings) to build and ship, and ~384 floats per chunk. The app keeps a
  BM25-only fallback so it still answers if the embedding model is unavailable.
- **Revisit when:** a larger corpus makes an exact dense scan too slow (then add an HNSW index).

## Decision 8: Reject the cross-encoder reranker
- **Context:** a cross-encoder reranker on the top 30 candidates is the usual next accuracy lever.
- **Options:** (a) no reranker; (b) a cross-encoder reranker over the top 30.
- **Chosen because:** it **lowered** recall at 5 from **26 to 24 of 33** on this set — it reordered correct
  short clauses below plausible-looking longer passages — while adding a model load and latency. Rejected.
- **Trade-off:** we give up a technique that helps on larger, noisier corpora; on this corpus it hurt.
- **Revisit when:** the corpus grows enough that first-stage retrieval returns many near-duplicates.

## Decision 9: Linked chunks (references, defined terms) kept apart, not mixed into the ranked rules
- **Context:** a rule often depends on another section (4.7 "as defined in 1.16"; 7.3 uses a term defined in
  1.14). We want to surface those without polluting the ranked list of rules in force.
- **Options:** (a) merge linked chunks into the main ranked results; (b) return them in a separate `linked`
  list that keeps each chunk's own status.
- **Chosen because:** merging them into the ranked list lowered recall (off-topic links displaced real hits);
  a separate `linked` list, added one hop out from the top 5, raised coverage to **30 of 33** when counted,
  with no cost to the ranked list. Linked endorsements (E-05 withdrawn, E-09 proposed) stay visibly not in force.
- **Trade-off:** the answer composer must read two lists, not one.
- **Revisit when:** links are found to pull in more noise than signal on unseen questions.
