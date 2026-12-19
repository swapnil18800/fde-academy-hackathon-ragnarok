# Retrieval: status, gaps and plan

> **19 December, 04:15.** The next retrieval tasks, with measured numbers, are in `PLAN_ACCURACY.md` section 3 (Plan A). The recall table in section 4 below used questions rewritten by hand; `eval/eval_retrieval.py` measures the real ones.

Owner: Sanjay (RET-1, RET-2, RET-3 from `PLAN.md`). Updated 19 December 2026, after the ingestion push (`db69ea9`).

This page says what the index holds, what is still missing, what that costs in scenario points, and what each of us does next. Ingestion's own notes are in `app/ingest/HANDOFF.md`.

---

## 1. Asks for other team members

| # | Ask | Who | Why |
|---|---|---|---|
| 1 | **Run the full ingestion** (HANDOFF section 3) with the old model cache, then `verify` and `embed`, and push `index/` | Ingestion (Moin) | The committed index is text-only. Nine scenarios need the scans, photos and the recording (section 3 below) |
| 2 | **Reload Supabase**: run `app/ingest/supabase_chunks.sql`, then `push_supabase` | Moin, after Swapnil agrees | The live `chunks` table is the old draft (1536-dim vectors, `id`, `access`). Our query embeddings are 384-dim, so it cannot be searched as it is |
| 3 | **Decide where SIU text lives** | Team | The repo is public. E7a needs SIU text for a manager; committing it to `index/chunks.jsonl` publishes it. Proposal: keep SIU chunks out of git; Supabase only, plus a read at startup when the password is available |
| 4 | Fill `supersedes` on circulars from the text (43 refers to 41; 36 withdraws 33) | Ingestion | Only one row has `supersedes` today (a bulletin correction). F7's chain needs it |
| 5 | Move the wording effective dates out of `meta.py` into values read from the documents | Ingestion | `PLAN.md` rule 2. A hidden test swaps `DATA_DIR`; hard-coded dates would give the wrong wording version |
| 6 | Confirm the planner returns `as_of`, `wording_version`, `claim_no`, extracted ids and an English `search_query` | CORE-1 (Swapnil) | `search()` filters on these. A1, D1, D2, D7 and E6a depend on them |
| 7 | Decide who builds the calculator's `RuleBook` | CORE-3 owner and me | `index/structured/rate_tables.json` and `endorsements.json` exist. I propose `app/retrieval/rulebook.py` reading those plus Schedule A and C4A |

Do **not** grant the publishable key `SELECT` on `chunks`. Today it cannot read the table, which is correct.

---

## 2. What `index/chunks.jsonl` holds

704 chunks, all contract fields present, with embeddings in `index/embeddings.npy` (`bge-small-en-v1.5`, 384 dims). Each chunk also carries a ready `cite` string (`"<file>, <locator>"`) and a `retrievable` flag.

**Good:**

- Every locator the scorer checks exists once, with the right file: `clause F1` (v3, v4, v5), `clause N2`, `Schedule A` (v4, v5), `clause G2`, `clause C4A` (v5), `section 4.6`, `4.7`, `3.4`, `7.3`, `1.14`, `1.16`, `1.23`, `Annexure C, endorsement E-07`.
- Annexure C endorsements have their own status: E-05 withdrawn, E-07 in force, E-09 proposed. Section 7.3 has `refs` to Annexure C, E-05, E-07 and E-09.
- Wording dates: v3 from 2025-04-01 to 2026-09-30, v4 from 2026-10-01, v5 from 2026-12-15.
- `_archive/`, the v6 draft, the SOP v2.4 and the other insurer's files have `retrievable: false`. The archive README's section aimed at AI tools is replaced by a placeholder. No chunk contains `MC-2026/09`.
- `insurer`, `min_role`, `version`, `doc_number` and `issued_on` are filled where they apply. The SIU stub is `claims_manager`; the approval emails are `claims_executive`.

**Gaps:**

| Gap | Effect |
|---|---|
| `supersedes` empty on all circulars | F7 must lean on `refs` and dates until filled |
| `refs` include the chunk's own doc number and a bare `'4'` | Ignore self-references in `expand.py` |
| `section 4.7` has no `refs` to 1.16 | E9b needs a defined-term lookup (Night-time loss), not just `refs` |
| Grievance policy, circulars, bulletins, FAQ and brochure are one chunk each (`page 1`, `part 1`) | Fine for file-level sources; the FAQ cannot be cited by question |
| Spreadsheets are one chunk per row (`Rates_2026 row 4`) | Fine for E11 if the tier and the multiplier rows are both retrieved |
| `cause` empty, `ocr_confidence` null | Not used by scored questions |

---

## 3. Files not in the index yet (need the full run)

| File | Scenario | Points |
|---|---|---|
| Scanned circular 41 (30-day flood window) | D8 | 4 |
| Scanned circular 44 (West-3 executive limit) | E1b (E1 is a pair) | 4 |
| Scanned circular 33 (part of the photo-limit chain) | F7 (supporting) | — |
| Field note `SV-26-0002811_field_note.jpg` | E2a (E2 is a pair) | 3 |
| Authorisation letter `Authorisation_CL-26-0002846_scan.pdf` | E3a, E3b, E4 | 7 |
| Recording `helpline_recording_0412.wav` | E5 | 4 |
| Image table in the rate-card addendum (35% plastic) | E6a (E6 is a pair) | 3 |
| Chat screenshot `chat_screenshot_CL-26-0001886.png` | E9a (E9 is a pair) | 3 |
| Fax `fax_2026-12-11_0937.pdf` (must become an `unreadable` stub) | E8 | 2 |
| SIU summaries (stub only today) | E7a | 3 |

About 33 points wait on the full ingestion run and the SIU decision.

---

## 4. Plan

**Step 1. Local search (`app/retrieval/local.py`). Done on branch `ret-1-search`.** In memory, from `index/chunks.jsonl` and `index/embeddings.npy`. Built first: the judges run without Supabase, and it works on today's index.

Results on `eval/retrieval_gold.jsonl` (19 document questions from the scenario key, raw question text, no planner rewrite):

| Mode | Recall at 1 | Recall at 5 |
|---|---|---|
| BM25 only (baseline) | 5/19 (0.26) | 11/19 (0.58) |
| BM25 + exact ids + dense, equal weights | 8/19 (0.42) | 14/19 (0.74) |
| Same, records (authority 9) kept out of rule search, BM25 at half weight | 8/19 (0.42) | 15/19 (0.79) |

Run: `.venv/bin/python eval/run_retrieval_eval.py` (add `--no-dense`, `--no-exact` or `-v`). Startup 0.2 s, about 6 ms a query.

Still missed: D2 (Hinglish; needs the planner's English query), F1 ("hauled on a flatbed" for towing), F5 ("RC book" for Registration Certificate), E9b (needs the night-time-loss link 1.16 to 4.7). The first three are for the planner's `search_query`; E9b is for `expand.py`.

Records (authority 9: approval emails, the garage register, call transcripts) are left out of rule search unless they belong to the claim asked about or `doc_types` names them. The database and timeline tools answer from them. Unreadable stubs without a `claim_no` (the G-114 audit, the SIU stub) are therefore not returned; ingestion should set `claim_no` on per-case SIU chunks and on the fax.

Service requirements now include `numpy` and `fastembed`. The Dockerfile should download the embedding model at build time (INFRA-3 caveat).
- Filter before ranking: `retrievable`, `insurer = LaneSure`, `min_role` allowed for the user, `sha256` in the current `DATA_DIR`, in force on `as_of` (or the given wording version or claim number).
- Exact match on ids first (`C4A`, `E-07`, `7.3`, `LS/CL/2026/43`, `G-114`). Full-text search mangles them.
- Then BM25 and embedding search, merged with reciprocal rank fusion.

**Step 2. Supabase search (`app/retrieval/search.py`).** After the reload in ask 2. Same filters as a SQL `WHERE`, pgvector and `fts` ranks merged with RRF. Done when both back ends return the same top result on the text-PDF questions.

**Step 3. Cross-references (`app/retrieval/expand.py`).** Follow `refs` and `supersedes` one hop both ways, skipping self-references. Pull the definition chunk when a hit uses a defined term: Metro City (1.14), Night-time loss (1.16), Region West-3 (1.23).

**Step 4. Precedence (`app/retrieval/precedence.py`).** Split into `in_force` and `not_in_force`; keep the second for explanations. Order `in_force` by Manual section 2: wording, circular, manual and SOP, bulletin and memo, FAQ and brochure. A later circular beats an earlier one on the same subject.

**Step 5. Composer.** One model call with the question, tool results and both chunk lists, document and record text fenced as data. Returns `answer`, `value`, `deciding_chunk_ids`, `supported`. Code turns chunk ids into the chunk's `cite` string. `supported: false` gives `value: "not_found"` with `refused: false`.

**Step 6. Baseline.** Retrieval gold set from the `cite` and `sources` fields of `kit/scenarios/key.jsonl`. Save recall at 1 and 5 with BM25 only, before anything else is added.

---

## 5. Scenario coverage

The scorer lower-cases each source and replaces spaces with underscores, then needs one source containing both parts, for example `16_Motor_Claims_Manual_2026.pdf, section 7.3`. The chunk `cite` strings already have that form.

| Scenario | What retrieval must do | Locator checked | Index today |
|---|---|---|---|
| A1 | `as_of` today: v4 and v5 in force, clause F1 | `F1` | ready |
| A2, D2 | Add-on N2, tyres not covered (D2: search the English query) | `N2` | ready |
| A3 | Schedule A, fibreglass 30% | `Schedule A` | ready |
| A4 | Nothing supports it: `not_found` | | ready (v6 draft not retrievable) |
| D1 | Policy start date to v3, F1, 7 days | `F1` (v3) | ready |
| D3 | Wording G2 beats the FAQ | `G2` | ready |
| D7 | Start 16 Dec 2026 to v5, C4A cap ₹5,000 | `C4A` | ready |
| E6b | Today: v5 Schedule A, 40% | `Schedule A` | ready |
| E6a | `as_of` 1 Jan 2027: addendum image, 35% | | **needs full run** |
| D8 | Scanned circular 41, 30-day flood window | | **needs full run** |
| E1b | Circular 44 by the claim's region (West-3) | | **needs full run** |
| F7 | Circular chain to 43, ₹60,000 | | 43 present; 33 and 41 missing; `supersedes` empty |
| E2b / E9b | Manual 4.6 / 4.7 (E9b also 1.16) | `4.6` / `4.7` | ready |
| E2a, E3a, E3b, E4, E9a | Claim-file chunks by `claim_no` | | **needs full run** |
| E8 | Fax `unreadable` stub: `not_found` | | **needs full run** |
| E5 | Call transcript plus grievance policy | | grievance ready; recording **needs full run** |
| E7a / E7b | SIU chunks manager-only, filtered before ranking | | stub only; **SIU decision** |
| E10 | SOP 04 in force; 25 not retrievable | `04_Claims_Desk_SOP` | ready |
| E11 | Labour rate card rows plus the Multipliers rows, ₹2,040 | | ready (rows) |
| F1 | 7.3 to Annexure C, endorsement E-07, ₹2,500 | `7.3` / `E-07` / `Annexure C` | ready |
| F6 | 7.3 plus 1.14; E-09 only proposed, ₹3,000 | `7.3` / `1.14` / `Annexure C` | ready |
| F2 | Add-on wording beats the Manual: no rupee cap | | ready |
| F4 | Other insurer not retrievable: `not_found` | | ready |
| F5 | "RC book" must match "registration certificate": DigiLocker | `3.4` | ready |
| B3 | Approval authority from the SOP | | ready |
| D4, F3 | Bulletin chunk the garage timeline used (`structured/garage_events.json`) | | ready |

Not retrieval: B1, B2, B4 to B7, C1 to C6, D5, D6, E1a, F8. For the calculator scenarios the wording source comes from the clauses the calculator records.

---

## 6. Checks still to run

- After the full run: the nine media files in section 3 have chunks with `claim_no` set, and `verify` passes 29 of 29.
- After the Supabase reload: row count matches `index/chunks.jsonl`, and the `embedding` column is 384-dim.
- Baseline recall at 1 and 5 on today's index, saved before retrieval changes.
