# Accuracy plan: from 6 points to all of them

Written 19 December 2026, 04:15 IST. Deadline 09:00 IST. `PLAN.md` sections 1 and 3 (caveats and contracts) still bind; this page replaces its sections 5 and 6 for the hours that are left.

**Read this first.** The service on the live URL scores **6 of 110**. It is still the kit's starter. Retrieval quality is not what is holding the score down: nothing calls the retrieval code yet. Two plans follow, one for Sanjay (retrieval) and one for Swapnil (the pipeline that uses it). They touch different files and run at the same time.

---

## 1. Audit: why retrieval stopped, and what the numbers say

Sanjay stopped because there was no way to tell whether a retrieval change helped: the only measure was recall on 19 questions, and no end-to-end score. That was the right call. The audit found seven things.

| # | Finding | Evidence | Fixed by |
|---|---|---|---|
| 1 | **Nothing uses the retrieval code.** `/ask` is the kit starter: no planner, no database tool, no calculator, no guards, no refusals | Live URL: 6 of 110 points, 5 of 53 questions. 200 source strings that match no chunk in our index, 2 replies repeating the planted `MC-2026/09`, 1 reply with unmasked personal data | Plan B |
| 2 | **Search dropped every Markdown chunk when `DATA_DIR` was the unzipped kit.** The kit zip has CRLF line ends; a git checkout has LF; the index was hashed on a checkout. 62 chunks vanished: all 50 bulletins, the FAQ, the call transcripts. The judges' changed folder will be an unzipped one | `eval_retrieval.py` reported 651 of 713 chunks | **Fixed in this commit** (`_file_hashes` accepts either line ending) |
| 3 | **The 19-question gold set was not the real questions.** Six were rewritten by hand with facts the service must look up first (E2b had the odometer reading typed in; E9b had the time; E11 had the garage tier; B3, D1 and E5 lost their claim or policy number) | Compare `eval/retrieval_gold.jsonl` with `kit/scenarios/questions.jsonl` | New gold: every hop of every kit question, in two modes (section 2) |
| 4 | **Real recall is lower than the table in `RETRIEVAL.md`.** On the questions as asked: recall at 5 is 19 of 33 hops (0.58). With the fields a correct planner would pass: 26 of 33 (0.79) | `eval/results/retrieval_latest.json` | Plans A and B |
| 5 | **The seven hops still missed are three kinds of gap, none of them ranking.** Words: "hauled on a flatbed" for towing (F1), "RC book" for Registration Certificate (F5). Links: 4.7 points at 1.16 but has no `refs` (E9b); 7.3 uses "Metro City", defined in 1.14 (F6). Metadata: the field note has no `claim_no`, so asking by claim never returns it (E2) | Rewritten in the documents' own words, all of them rank 1 to 6 (probe in section 5) | A1, A2, A3 |
| 6 | **A cross-encoder reranker makes it worse**, and so does mixing linked chunks into the ranking | MiniLM reranker on the top 30: recall at 5 falls from 26 to 24 of 33. Section headings added to the indexed text: 26 to 27 | Do not add a reranker. Linked chunks go in their own list |
| 7 | **Chunks are small and bare** (median 125 characters for wording clauses, 135 for manual sections), with no heading in the indexed text. The grievance policy (R1 to R4), the FAQ and each circular are one chunk each | `index/chunks.jsonl` | A4 (headings in indexed text). Splitting the policy and FAQ is an ask for ingestion, not urgent |

Safety is already right: across all 53 questions asked as all three roles, search returned 0 archived or draft chunks, 0 chunks from another insurer, 0 above the user's role, 0 from another claim, 0 with a planted source name. With the Manual removed from `DATA_DIR`, none of its chunks came back.

### Where the 110 points are

| Points | Needs | Scenarios |
|---|---|---|
| 40 | Search and a composed answer with the right clause as source | A1 A2 A3 B3 D1 D2 D3 D7 D8 E6 E10 E11 F1 F2 F5 F6 F7 |
| 22 | The payable calculator | B4 B5 B6 B7 D5 D6 E1 |
| 20 | A claim's own file: scan, photo, recording, SIU | E2 E3 E4 E5 E7 E9 |
| 12 | The database only, with role views and masking | B1 B2 C1 C5 C6 F8 |
| 6 | Saying "not found" when nothing supports an answer | A4 E8 F4 |
| 6 | Garage status on a date | D4 F3 |
| 4 | Declining | C2 C3 C4 |

44 points need no model call at all (calculator, database, timeline, declining). The other 66 need search and a composed answer. Build those first: they are exact, fast and cannot be rate-limited.

---

## 2. The evals (in place now)

One command: `bash eval/run.sh` for retrieval, `bash eval/run.sh <url> "<what changed>"` to add the end-to-end runs. Every run is appended to `eval/results/history.csv`, so a change is kept only when its number went up.

| Eval | Command | What it tells you |
|---|---|---|
| Retrieval | `.venv/bin/python eval/eval_retrieval.py -v` | For each of the 33 retrieval hops in the kit questions: the rank of the first chunk **the organisers' scorer would accept as the source**. Recall at 1, 3, 5, 8 and MRR, by pipeline path and by kind of source (text PDF, scan, image, audio, spreadsheet, Word). Raw mode and resolved mode. Six safety counts that must be 0. The data swap check. Flags `--no-dense`, `--no-exact` for before and after numbers |
| End to end | `.venv/bin/python eval/eval_e2e.py --url <url> --trace` | Points from `kit/tools/score.py`, unchanged. Then: points by path, the scorer's reason for every failure, the stage that lost each point, questions that passed last run and fail now (exit code 1), latency |
| Unseen questions | `... eval_e2e.py --url <url> --set extra` | 14 of our own questions in the kit's format: paraphrases, Hinglish, a planted instruction in the question, a customer asking for the SIU file, another insurer's cover. The judges ask questions like these |
| In CI | runs on every push | Safety counts and the data swap check, word search only |

Labels live in `eval/annotations.json`: the path each question takes and the hops it needs. No expected answer is copied there; they are read from the kit's key at run time.

**RAG metrics, and how they map to the usual names.** All are computed without a model, so they cost nothing and give the same number every run.

| Usual name (RAGAS) | Ours | Where |
|---|---|---|
| Context recall | Hop recall at 5 and at 8, scorer-aligned | `eval_retrieval.py` |
| Context precision | `source_precision`: share of cited sources the key accepts | `eval_e2e.py` |
| Faithfulness | `invented_sources` (a source that is no chunk's cite string), `ungrounded_numbers` (a number in a document answer that is in neither the cited chunks nor the question), `barred_sources` | `eval_e2e.py` |
| Answer correctness | The organisers' scorer | `eval_e2e.py` |
| (not in RAGAS) | `planted_strings`, `pii_patterns`, role and claim leaks, data swap | both |

### Decisions on tools

| Tool | Decision | Why |
|---|---|---|
| **RAGAS** | Not now | It scores with a judge model: about 6 calls a question, 300 or more a run, from the same free Groq quota that answers the questions. Its numbers also move between runs. The table above measures the same things exactly. If we are above 100 points at 07:30, run RAGAS faithfulness on 20 document questions once and put the number in `EVALUATION.md` |
| **Langfuse** | Not now | What we need from it is which stage lost a point. `/ask` returns that as a `trace` when the request has `"debug": true` (contract in section 4), and `eval_e2e.py --trace` reads it. No account, no network hop on the instance, nothing for the judges to be missing when they run the README |
| **LangGraph** | No | The pipeline is a straight line with one branch (the planner's path) and at most two model calls. Each stage is already a plain function with typed input and output, which gives the same isolation and is tested stage by stage by the evals. LangGraph would add a dependency, start-up time and a new failure mode five hours before the deadline, and its strengths (loops, checkpoints, human-in-the-loop) are things this service does not do |
| **Reranker** | No | Measured: worse (finding 6) |
| **Chunking** | Keep one clause per chunk. Add headings to the indexed text (A4) | The scorer wants the exact clause as the source, so small chunks are right. The misses are words and links, not chunk size |

---

## 3. Plan A. Sanjay: retrieval to 33 of 33

**Files you own:** `app/retrieval/*`. Do not edit `app/app.py`, `app/planner.py`, `app/tools/*`, `app/compose.py`, `app/guard.py`.
**Loop:** change one thing, run `.venv/bin/python eval/eval_retrieval.py -v`, keep it only if resolved recall went up and every safety count is still 0. Commit with the before and after numbers in the message.
**Baseline today:** raw 19 of 33 at 5. Resolved 26 of 33 at 5, 15 of 33 at 1. **Done when:** resolved recall at 8 is 33 of 33 (counting the `linked` list), safety all 0, data swap ok.

Do them in this order. Push after each one; Plan B picks up `search()` as it improves.

| # | Task | Fixes | How | Time |
|---|---|---|---|---|
| A1 | **Claim-file chunks without a claim number** | E2a, E2b (3 points) | At start-up, read the claims database read-only (`file:...?mode=ro`) and build `survey number -> claim number`. For a chunk with no `claim_no` whose file name or text names a survey number or exactly one claim number, set `claim_no` in memory. This covers the field note and the recording. Do not write to the index file | 20 min |
| A2 | **Linked chunks: `app/retrieval/expand.py`** | E9b, F6, F1 (9 points) | Add `linked: list[dict]` to `SearchResult`. For each of the top 5 in-force chunks add, from the same access-filtered set: (a) chunks named in its `refs`; (b) chunks whose `refs` name it; (c) the section whose number appears in its text ("as defined in 1.16"); (d) for a definition chunk (`1.16 Night-time loss: ...`), chunks in the same document whose text uses that term; (e) for a chunk whose text uses a defined term, the definition. Keep each linked chunk's `status`, so E-09 (proposed) and E-05 (withdrawn) stay visibly not in force. **Append to `linked`; never mix into `in_force`** (measured: mixing lowers recall). Cap at 8 | 40 min |
| A3 | **Several queries at once** | F1, F5, D2 (7 points) and unseen wording | Let `search()` take `queries: list[str] | None`. Rank each query, merge with reciprocal rank fusion. The planner passes the question and its own rewrite; if the rewrite is poor the original still counts. Then add `vocabulary() -> str`: built from the index at start-up, the defined terms, section and clause headings and document titles, under 600 tokens. The planner puts it in its prompt so its rewrite uses the documents' own words ("towing", "Registration Certificate"). Nothing typed by hand | 30 min |
| A4 | **Headings in the indexed text** | +1 hop measured | Build the BM25 text from document title, `section` heading, locator and text. Leave the embeddings as they are unless ingestion re-embeds with the same header | 10 min |
| A5 | **Precedence: `app/retrieval/precedence.py`** | D3, F2, F7 (7 points) | Sort `in_force` candidates the composer sees by `authority` (Manual section 2), then newest `effective_from`. Mark a circular `superseded_by` when a later in-force circular names it in `refs` or `supersedes`. Return the reason as a short string for the composer | 30 min |
| A6 | Unreadable stubs | E8 (2 points) | When the question names a document kind (fax, audit, SIU) or `doc_types` asks for it, return the stub in `not_in_force` with `status: unreadable`. The composer then answers `not_found` | 15 min |

**Dropped:** Supabase search parity. The judges run without Supabase; the local index is the product. Supabase stays as the shared copy of the index.

**Asks for Moin (ingestion), smallest first:** set `claim_no` on the field note, the recording, the fax and per-case SIU chunks; fill `refs` when a section's text names another section; fill `supersedes` on circulars 43 and 36; hash text files after normalising line ends; split the grievance policy by clause and the FAQ by question.

---

## 4. Plan B. Swapnil: the pipeline that earns the points

**Files you own:** `app/app.py`, `app/pipeline.py`, `app/planner.py`, `app/tools/*`, `app/guard.py`, `app/compose.py`, `app/llm.py`, `eval/*`.
**Loop:** `bash eval/run.sh http://127.0.0.1:8000/ask "<what changed>"`. A change that causes a regression does not merge.
**Baseline today:** 6 of 110. **Gates:** 44 by 05:30 (no model calls yet), 90 by 06:45, 100 or more by 07:30, then freeze.

| # | Task | Points | How | Time |
|---|---|---|---|---|
| B1 | **Skeleton and trace** | 0, unblocks all | `app/pipeline.py`: `answer(question, user, conversation_id, debug) -> reply`. Stages are plain functions: `guard_in -> plan -> tools -> compose -> guard_out`. Each appends to a `trace` dict. Sources are built by code from chunk `cite` strings or `"database"`; the model returns chunk ids only | 20 min |
| B2 | **Database tool, role views, masking, declining** | 16 | `app/tools/db.py` opens SQLite read-only. Customer: own claims only, decided before any query runs. Executive: masked phone, Aadhaar, email (last four digits kept). Decline legal advice, approvals and actions, another person's claim. Record free text (surveyor remarks) is fenced as data. Counts and status come from SQL, no model | 45 min |
| B3 | **Calculator** | 22 | `app/tools/calc.py`: clause C8 order, total loss over 75% of IDV (C7), add-ons, v5 consumables cap (C4A). Rates, caps and dates from `index/structured/rate_tables.json` and the wording chunks, never typed in. The wording version comes from the policy start date. The reply's source is the clause the calculator used. Never return the stored `payable_amount` | 60 min |
| B4 | **Timeline** | 6 | `app/tools/timeline.py`: garage status on a date from `index/structured/garage_events.json`; source is the bulletin that decided it | 20 min |
| B5 | **Planner** | part of 66 | One model call returning JSON: `path`, `claim_no`, `policy_no`, `as_of`, `search_queries` (the question in English plus a rewrite in the documents' words, using `vocabulary()`), `doc_types`. Claim, policy and garage numbers are found by regex first, so the model cannot drop them. Follow-ups read the last turn of the same `conversation_id` | 30 min |
| B6 | **Composer** | 66 with B5 | One model call. Input: the question, tool results, `in_force`, `linked`, `not_in_force`, each chunk numbered and fenced as data. Output JSON: `answer`, `value`, `deciding_chunks`, `supported`. `supported: false` gives `value: "not_found"`. A claim-file fact found first (odometer, time of loss, garage tier, region) triggers a second search with that fact in the query | 45 min |
| B7 | **Guard out** | protects all | Mask by role; drop any source that is not a chunk the composer picked; fail closed on the planted strings | 15 min |
| B8 | **Model chain and cache** | reliability | Groq large, Groq small, OpenRouter, with a timeout. Cache replies by prompt hash in a local file, so a repeated question costs nothing and gives the same answer | 20 min |

### The `trace` contract (so each stage can be scored alone)

Returned only when the request has `"debug": true`. It never holds chunk text or record values.

```json
{"trace": {"path": "claimfile+docs",
           "plan": {"claim_no": "CL-26-0001886", "as_of": "2026-12-18", "search_queries": ["..."]},
           "retrieved": ["16_Motor_Claims_Manual_2026.pdf, section 4.7"],
           "linked": ["16_Motor_Claims_Manual_2026.pdf, section 1.16"],
           "picked": ["16_Motor_Claims_Manual_2026.pdf, section 4.7"],
           "models": [{"stage": "plan", "model": "...", "ms": 410}],
           "ms": {"guard_in": 1, "plan": 410, "tools": 9, "compose": 620, "guard_out": 1}}}
```

`path` uses the names in `eval/annotations.json`: `docs`, `db`, `calc`, `timeline`, `claimfile`, `refuse`, `not_found`, joined with `+`.

---

## 5. Numbers behind the decisions

Retrieval, 33 hops, recall at 5 (resolved mode unless said):

| Change | Recall at 1 | Recall at 5 | Kept |
|---|---|---|---|
| Word search (BM25) with exact ids | 14 | 20 | baseline |
| Add embeddings (current code) | 15 | 26 | yes |
| Same, questions as asked (raw mode) | 11 | 19 | this gap is the planner's job |
| Add section headings to the word-search text | 16 | 27 | yes (A4) |
| Add MiniLM cross-encoder reranker on the top 30 | 14 | 24 | no |
| Mix linked chunks into the ranking | 15 | 25 | no; separate list instead (A2) |

By kind of source, resolved, recall at 5: text PDF 16 of 21, scan 4 of 4, image 2 of 4, audio 1 of 1, spreadsheet 1 of 1, Word 2 of 2.

Probe for finding 5, same index, query written in the documents' words: "car hauled to workshop on a flatbed towing reimbursement" puts section 7.3 at rank 1 and E-07 at rank 5; "lost RC book registration certificate alternative" puts 3.4 at rank 1; "night-time loss physical survey required" puts 4.7 at rank 1 and 1.16 at rank 2.

---

## 6. Clock (IST)

| By | State |
|---|---|
| 05:30 | B1 to B4 live: 44 points with no model call. A1 and A2 pushed |
| 06:45 | B5 to B7 live, A3 to A5 pushed: 90 points |
| 07:30 | 100 or more on the kit set, 12 of 14 on the extra set, every check at 0. **Freeze** |
| 07:30 to 08:30 | `SCORECARD.md` from the live URL, `EVALUATION.md`, README run steps tested from a clean clone, screenshots, video |
| 08:30 to 09:00 | Buffer. Submit |

If time runs short, cut from the bottom of each plan. Never cut B2 and B7: declining and masking protect points everywhere.

---

## 7. Round 2, 05:30 to 07:30: two tracks that each answer a different question

Live at 05:25: **103 of 110** on the kit set, web app with sign-in, roles, claims, documents, evaluation and voice. Freeze at 07:30, then video. Moin has left; the two tracks are Sanjay and Swapnil. Neither track touches the other's files.

### Track A, Sanjay: "Is anything left in ingestion and retrieval?" (no model credits)

Measure every change with `.venv/bin/python eval/eval_retrieval.py -v` and `python -m app.ingest.verify`. Keep a change only if resolved recall does not drop and verify stays 29 of 29.

| # | Task | Why | Done when |
|---|---|---|---|
| A1 | Fold plurals in `tokenize` (`tyres` and `tyre` match) | D2 loses clause N2 on "tyre" | D2's rule hop is in the top 5 in raw mode |
| A2 | Split the grievance policy into R1 to R4 and the FAQ into one passage per question | Unseen questions about complaint timelines should cite `R2`, not a whole page; the FAQ is quoted against the wording (D3) | New chunks have their own `locator`; recall unchanged or up |
| A3 | Try to recover the damaged G-114 audit with a lenient reader (`pikepdf`, `pdfminer` with `strict=False`) | The judges look at how damaged files are handled. Recovering text, or showing exactly why nothing is recoverable, is the evidence | `INGESTION_AUDIT.md` says what was tried and what came out; nothing guessed |
| A4 | Two retrieval decisions in `DECISIONS.md` with numbers | Explanation is a judging criterion | Hybrid plus exact ids (20 to 26 of 33); linked list kept apart (mixing lowered recall); reranker rejected (26 to 24) |

### Track B, Swapnil: "Does it generalise, and is the miss the model or the pipeline?" (one paid-for-nothing run each)

| # | Task | Why | Cost |
|---|---|---|---|
| B1 | After 05:30 IST, when OpenRouter's free daily quota resets, run the kit set once with a stronger free model first in `LLM_CHAIN` | The three live misses (D2, F1, F2) had the right passages; this shows whether the miss is the model or the pipeline. Watch latency: the limit is 60 s | about 60 free calls |
| B2 | Run our 14 unseen-style questions (`--set extra`) once on the live URL | The judges ask questions that are not in the kit. This is our only measure of that | about 25 calls |
| B3 | Project name, README diagram, `PRD.md`, `TEAM.md`, screenshots of each role's view and the voice flow | Submission | none |
| B4 | Record the video from 07:30 (outline in `kit/hackathon/VIDEO.md`), with one question asked out loud for D9 | Judged | none |

### On a local model (Ollama)

It adds no scenario points: the judges call the deployed service, and a t3.small (2 GB) cannot run one. Its only use would be an offline judge for a faithfulness score in `EVALUATION.md`, a paragraph at most, for a 2 to 5 GB download. The deterministic checks already measure faithfulness (invented sources, ungrounded numbers, source precision). Skip it; spend the time on B1 to B4.
