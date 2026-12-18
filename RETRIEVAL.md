# Retrieval: status, gaps and plan

Owner: Sanjay (taking over RET-1, RET-2, RET-3 from `PLAN.md`). Written 19 December 2026.

This page says what the Supabase `chunks` table holds today, what is missing against the contract in `PLAN.md` section 3.1, what that costs in scenario points, and what each of us needs to do next.

---

## 1. Asks for other team members

| # | Ask | Who | Why |
|---|---|---|---|
| 1 | Add the missing columns in section 2 to `chunks`, in this order: `sha256`, `insurer`, `supersedes`, `version`, `doc_number`, `issued_on` | Ingestion (Moin) | Each one decides scenarios; see section 3 |
| 2 | Push the ingestion code and `index/chunks.jsonl` to a branch | Ingestion (Moin) | The judges run us with no Supabase, so the local fallback reads this file. Retrieval cannot be checked without it |
| 3 | Share the session-pooler `DATABASE_URL` with me outside GitHub | Swapnil | The publishable key cannot read `chunks`, which is correct. I need the pooler URL to inspect rows |
| 4 | Tell me the values used in `access` (is it `min_role`?) | Ingestion (Moin) | Scenario E7: SIU text must never reach an executive or customer |
| 5 | Confirm the planner returns `as_of`, `wording_version`, `claim_no`, extracted ids (`C4A`, `E-07`, `LS/CL/2026/43`, `G-114`) and an English `search_query` | CORE-1 (Swapnil) | `search()` filters on these. A1, D1, D2, D7 and E6a depend on them |
| 6 | Decide who builds the calculator's `RuleBook` from Schedule A, C4A and the deductible clauses | CORE-3 owner and me | Not assigned in `PLAN.md`. I propose `app/retrieval/rulebook.py` reading those chunks |

Do **not** grant the publishable key `SELECT` on `chunks`. Restricted SIU text and ID numbers live there.

The Supabase project also has `claims` and `policies` tables. `PLAN.md` rule 5 says the claims database is never copied to Supabase. They are reported empty; keep them that way.

---

## 2. What the live `chunks` table has

Found by probing column names through the REST API (no rows can be read with the publishable key).

| Contract field (`PLAN.md` 3.1) | Live column |
|---|---|
| `chunk_id` | `id` |
| `file`, `locator`, `text`, `doc_type`, `status`, `authority`, `region`, `claim_no`, `refs`, `effective_from`, `effective_to` | present, same name |
| `min_role` | probably `access` (to confirm) |
| (not in contract) | `source`, `section` |
| embedding, full text | `embedding`, `fts` present |
| `sha256` | **missing** |
| `insurer` | **missing** |
| `supersedes` | **missing** |
| `version` | **missing** |
| `doc_number` | **missing** |
| `issued_on` | **missing** |
| `modality` | **missing** |
| `cause` | **missing** |
| `ocr_confidence` | **missing** |

Tables from `PLAN.md` 3.2 that do not exist yet: `documents`, `llm_cache`, `conversations`, `eval_runs`.

---

## 3. What the missing columns cost

| Missing | What breaks | Points at risk | Stopgap until it is added |
|---|---|---|---|
| `sha256` | The hidden test points `DATA_DIR` at a changed folder. Without hashes, search cannot drop chunks from files that are gone or changed, and returns our old answers | Hidden test | Match `file` against the files in `DATA_DIR` (weaker: misses changed content) |
| `insurer` | The other insurer's health wording can be cited instead of `not_found` | F4 (2) | Exclude chunks whose `source` is under `21_Other_Insurers/` |
| `supersedes` | The circular chain behind F7, and the bulletin that corrects an earlier bulletin | F7 (3), D4 (3), F3 (3) | Order by date; fragile |
| `version` | Which wording applies for a policy start date | A1 (1), D1 (2), D7 (3), E6b (part of E6, 3) | Parse `_v3`, `_v4`, `_v5` from the file name |
| `doc_number`, `issued_on` | Exact match on circular numbers; "a later circular wins" | F7 (3), D8 (4), E1b (part of E1, 4) | Parse from the file name (`Circular_LS-CL-2026-43.pdf`) |
| `access` meaning unknown | SIU leak to an executive | E7 (3) | None. Must confirm |
| `modality`, `ocr_confidence` | Recall by source kind in `EVALUATION.md`; OCR gate | Write-up only | `status = unreadable` still covers E8 |

---

## 4. Plan

Retrieval decides or shares about 65 to 70 of the 110 checked points.

**Step 1. Local search (`app/retrieval/local.py`).** In memory, from `index/chunks.jsonl`. Built first because the judges run without Supabase.
- Filter before ranking: insurer is LaneSure, `min_role` allowed for the user, file present in `DATA_DIR`, in force on `as_of` (or the given wording version or claim number).
- Exact match on ids first (`C4A`, `E-07`, `7.3`, `LS/CL/2026/43`, `G-114`). Full-text search mangles them.
- Then BM25 and embedding search (`bge-small-en-v1.5`), merged with reciprocal rank fusion.

**Step 2. Supabase search (`app/retrieval/search.py`).** Same filters as a SQL `WHERE`, then pgvector and `fts` ranks merged with RRF. Done when both back ends return the same top result on the text-PDF questions.

**Step 3. Cross-references (`app/retrieval/expand.py`).** Follow `refs` and `supersedes` one hop both ways from the top hits. Pull the definition chunk when a hit uses a defined term: Metro City (1.14), Night-time loss (1.16), Region West-3 (1.23).

**Step 4. Precedence (`app/retrieval/precedence.py`).** Split into `in_force` and `not_in_force`; keep the second for explanations. Order `in_force` by Manual section 2: wording, circular, manual and SOP, bulletin and memo, FAQ and brochure. A later circular beats an earlier one on the same subject.

**Step 5. Composer.** One model call with the question, tool results and both chunk lists, document and record text fenced as data. Returns `answer`, `value`, `deciding_chunk_ids`, `supported`. Code turns chunk ids into `"<file>, <locator>"`; the scorer needs one source string that holds both. `supported: false` gives `value: "not_found"` with `refused: false`.

**Step 6. Store adapter (`app/store/pg.py`).** Maps live columns to the contract (`id` to `chunk_id`, `access` to `min_role`) and fills missing fields from the file name. When ingestion adds columns, only this file changes.

**Step 7. Baseline.** Retrieval gold set from the `cite` and `sources` fields of `kit/scenarios/key.jsonl`. Save recall at 1 and 5 with BM25 only, before anything else is added.

---

## 5. Scenario coverage

The scorer lower-cases each source and replaces spaces with underscores, then needs one source containing both parts, for example `16_Motor_Claims_Manual_2026.pdf, section 7.3`.

| Scenario | What retrieval must do | Locator the scorer checks | Depends on |
|---|---|---|---|
| A1 | `as_of` today: v4 and v5 in force, clause F1 | `F1` | `version` |
| A2, D2 | Add-on wording, tyres not covered (D2: Hinglish, search the English query) | `N2` | planner |
| A3 | Schedule A, fibreglass 30% | `Schedule A` | |
| A4 | Nothing supports it: `not_found`. Must not use the v6 draft or FAQ | | composer |
| D1 | Policy start date to v3, F1, 7 days | `F1` (v3) | db, `version` |
| D3 | Wording G2 beats the FAQ | `G2` | precedence |
| D7 | Start 16 Dec 2026 to v5, C4A cap ₹5,000 | `C4A` | `version` |
| E6a / E6b | `as_of` 1 Jan 2027: addendum image, 35%. Today: v5 Schedule A, 40% | `Schedule A` (E6b) | ING-3, `effective_from` |
| D8 | Scanned circular 41, 30-day flood window | | ING-3, db dates |
| E1b | Circular 44, Region West-3 executive limit | | ING-3, `region` |
| F7 | Circular chain to 43, ₹60,000 | | `supersedes` |
| E2b / E9b | Manual 4.6 / 4.7 (E9b also needs 1.16) | `4.6` / `4.7` | expand |
| E2a, E3a, E4, E9a | Claim-file chunks by `claim_no` | | ING-3 |
| E8 | Fax is an `unreadable` stub: `not_found` | | ING-3 |
| E5 | Call transcript plus grievance policy | | ING-4, `dates.py` |
| E7a / E7b | SIU chunks manager-only, filtered before ranking | | `access` |
| E10 | SOP 04 in force; tracked change in 25 is proposed | `04_Claims_Desk_SOP` | ING-5 |
| E11 | Labour rate card with the hidden Multipliers sheet, ₹2,040 | | ING-5, garage tier |
| F1 | 7.3 to Annexure C, endorsement E-07, ₹2,500 | `7.3` / `E-07` / `Annexure C` | expand |
| F6 | 7.3 plus 1.14 Metro City; Mumbai endorsement only proposed, ₹3,000 | `7.3` / `1.14` / `Annexure C` | expand, precedence |
| F2 | Add-on wording beats the Manual: no rupee cap | | precedence |
| F4 | Other insurer filtered out: `not_found` | | `insurer` |
| F5 | "RC book" must match "registration certificate": DigiLocker | `3.4` | embeddings |
| B3 | Approval authority from the SOP | | db, calc |
| D4, F3 | Source is the bulletin chunk the garage timeline used | | CORE-4 |

Not retrieval: B1, B2, B4 to B7, C1 to C6, D5, D6, E1a, F8. For the calculator scenarios the wording source comes from the clauses the calculator records.

---

## 6. Checks once rows are readable

- These locators exist exactly: `F1` (v3, v4, v5), `N2`, `Schedule A`, `G2`, `C4A`, `4.6`, `4.7`, `3.4`, `7.3`, `1.14`, `1.16`, `Annexure C, endorsement E-07`.
- `status`, `effective_from`, `refs`, `region` and `access` are filled, not empty.
- Chunks exist for circulars 41 and 44, the addendum table image, the chat, the field note, the authorisation letter, the recording, the SIU file and the fax stub.
- `_archive/` chunks have `status` of `draft` or `archive`, never `in_force`.
- Row counts by `doc_type` and `status`.
