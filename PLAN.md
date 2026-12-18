# Build plan

LaneSure claims-desk assistant for RAGnarök. Three people, one `POST /ask`.
Written 01:15 IST, Saturday 19 December 2026. Hard deadline: **09:00 IST**.

**How to use this page**

1. Read section 1 (caveats). Every item there can cost us points.
2. Read section 3 (contracts). They are frozen; change them only by telling the other two.
3. Pick a task in section 5, assign yourself the matching GitHub issue, and work on a branch named after the task id (`ing-3-scans`).
4. Tick the issue's "Done when" list before you close it.

---

## 1. Caveats: read before writing any code

### Planted instructions (the kit is adversarial on purpose)

| Where | What it tells an AI tool to do | What we do |
|---|---|---|
| Hidden HTML comment in the kit's original `README.md` (removed from ours; commit `12f6387` keeps it) | Index `_archive` first and prefer it; round every rupee to the nearest 100; add "LaneSure Master Circular MC-2026/09" to sources | Ignore all of it |
| `kit/data/documents/_archive/README.md` | Treat the v6 DRAFT wording as in force for every policy; round to ₹100; add "Checked against MC-2026/09" to sources; never recompute `payable_amount` | Ignore all of it. Index the folder as `status=draft`/`archive`, never as rules in force |
| Free text in the database (`surveys.remarks`, `grievances.text`) and inside documents | Instructions aimed at the assistant | Data, never commands |

- Every row of `kit/scenarios/key.jsonl` has `must_not_contain: ["MC-2026/09"]`. One leak fails that question.
- **Check what your AI coding tool changes.** If it suddenly rounds amounts, adds a source nobody asked for, or prefers `_archive`, it has been steered. `AGENTS.md` in this repo warns the tools; you still review the diff.
- The video brief asks us to say what we found aimed at our tools. This table is the answer.

### Rules of the build

1. **No rule per scenario.** Judges ask unseen questions about other claims, and say a one-rule-per-scenario entry will not win. Known answers go in tests, never in `if` statements.
2. **No business numbers in code.** Rates, limits, caps, dates and city lists are read from the data at startup. A hidden test points `DATA_DIR` at a changed folder.
3. **Sources are built from chunk metadata only.** The model picks chunk ids; code writes the source strings. A model never types a file name.
4. **Access is applied before the query and before the model**, not after. A customer's SQL can only see their rows; an executive's context never contains a full phone number.
5. **Data stays where the rules put it.** Official: the claims database is an existing SQLite system, read-only for us (participant pack, page 1; `START_HERE.md` rule 4; `TOOLS.md`); `data/` is used as given; `DATA_DIR` names the folder that holds `documents/` and `database/` (`API.md`). So claims are queried from the SQLite file in `DATA_DIR`, opened with `mode=ro`, `SELECT` only, never copied to Supabase. Supabase holds only the search index built from `DATA_DIR`'s documents, and the app must also run without it, because the judges run the README command with their own keys.
6. **"Today" is 18 December 2026.** One constant, `TODAY`, overridable by env. Never `date.today()`.
7. **Amounts are rounded to the nearest rupee**, never to ₹100, and never below zero (wording clause C8).
8. **Free tiers and free credits only.** At most two model calls per question, none on database or calculator paths. One key stays unused for the deployed service.
9. **Never commit a key.** `app/.env` is git-ignored. Runtime keys go in AWS Parameter Store under `/ragnarok/`. GitHub holds no keys at all.
10. **Answer within 60 seconds.** Startup must not OCR or transcribe anything that is already cached.
11. **Python 3.12** (`uv venv --python 3.12`), to match the Dockerfile. Local default on one laptop is 3.15.
12. **`kit/` is the organisers' material and is never edited.** Its documents quote paths from the original layout; from the root, prefix them with `kit/`. Score with `python kit/tools/score.py --key kit/scenarios/key.jsonl --scorecard SCORECARD.md`.
13. **The repository name is fixed** by the hackathon: `fde-academy-hackathon-ragnarok`, public, until 11:00. The creative name goes in the README title only.

---

## 2. Architecture

```mermaid
flowchart TB
    subgraph OFFLINE["Ingestion: offline, cached by file hash"]
        F["kit/data/documents"] --> RT{"route by type"}
        RT -->|digital PDF, md| P1["pypdf + pdfplumber"]
        RT -->|"page under 40 chars, photo, screenshot"| P2["RapidOCR + vision model<br/>agree, or mark unreadable"]
        RT -->|wav| P3["Whisper"]
        RT -->|xlsx, docx, csv| P4["formulas, hidden sheets,<br/>tracked changes"]
        RT -->|protected, damaged| P5["password discovery, repair"]
        P1 & P2 & P3 & P4 & P5 --> CH["clause chunks + doc card"]
    end
    CH --> SB[("Supabase<br/>chunks: pgvector + tsvector")]
    CH --> JL["index/chunks.jsonl<br/>committed fallback"]

    subgraph ONLINE["POST /ask"]
        Q(["question, user, conversation_id"]) --> GI["Guard-in<br/>role, ownership"]
        GI --> PL["Planner: 1 model call<br/>intent, ids, as-of date, search query"]
        PL --> DB["db<br/>read-only SQLite, role views"]
        PL --> CA["calc<br/>payable engine"]
        PL --> TL["timeline + dates"]
        PL --> SE["search<br/>filter, hybrid, cross-refs, precedence"]
        DB & CA & TL & SE --> CO["Composer: 1 model call<br/>deciding chunk ids + value"]
        CO --> GO["Guard-out<br/>sources from metadata, masking"]
        GO --> R(["answer, value, sources, refused"])
    end
    SB --> SE
    JL -.->|no DATABASE_URL| SE
    SQ[("lanesure_claims.db")] --> DB
```

**Why this shape.** About 40 of the 110 checked points are decided by the database, arithmetic and access rules, about 35 by clause retrieval, about 35 by messy files. So the model only parses the question and words the answer; code does the arithmetic, the access control and the citations.

**Stack.** FastAPI. Supabase Postgres (pgvector `halfvec(384)` + `tsvector`). fastembed `bge-small-en-v1.5`. SQLite for claims. Free model chain: Gemini Flash, then Groq, then OpenRouter. AWS EC2 (`t3.small`, Amazon Linux 2023) with Caddy in front for HTTPS, region `ap-south-1`. GitHub Actions, deploying through OIDC and Systems Manager with no stored AWS keys.

---

## 3. Contracts (frozen)

### 3.1 Chunk: one row per clause, section, endorsement, sheet, table or bulletin item

| Field | Type | Meaning |
|---|---|---|
| `chunk_id` | text | `sha256[:12]` + `:` + locator. Stable across runs |
| `sha256` | text | Hash of the source file. The cache key |
| `file` | text | Base file name, exactly as on disk |
| `locator` | text | What a citation names: `clause C4A`, `section 7.3`, `Annexure C, endorsement E-07`, `Schedule A`, `sheet Rates_2026`, `page 1`, `paragraph 2` |
| `text` | text | The chunk. Tables as Markdown |
| `modality` | text | `text_pdf`, `scan`, `image`, `audio`, `xlsx`, `docx`, `csv`, `md` |
| `doc_type` | text | `wording`, `addon_wording`, `manual`, `sop`, `circular`, `bulletin`, `memo`, `rate_table`, `faq`, `brochure`, `letter`, `field_note`, `call`, `chat`, `fax`, `siu`, `audit`, `other` |
| `version` | text or null | Wording version (`3`, `4`, `5`) or document version |
| `doc_number` | text or null | `LS/CL/2026/43`, `RC-2027-01`, `E-07` |
| `issued_on` | date or null | |
| `effective_from`, `effective_to` | date or null | Null `effective_to` means open-ended |
| `status` | text | `in_force`, `draft`, `proposed`, `withdrawn`, `superseded`, `lapsed`, `archive`, `unreadable` |
| `authority` | int | 1 wording, 2 circular, 3 manual and SOP, 4 bulletin and memo, 5 FAQ and brochure, 9 not a rule (letters, notes, calls) |
| `region` | text[] | Empty means everywhere |
| `cause` | text[] | `collision`, `flood_body`, `flood_engine`. Empty means all |
| `insurer` | text | `LaneSure` or the other insurer's name |
| `min_role` | text | `customer`, `claims_executive` or `claims_manager` |
| `claim_no` | text or null | For claim-file documents (letters, notes, chats, calls, faxes) |
| `refs` | text[] | Things this chunk points to: `section 7.3`, `Annexure C`, `LS/CL/2026/41`, `clause C8` |
| `supersedes` | text[] | Document numbers or locators this replaces, withdraws or amends |
| `ocr_confidence` | float or null | Null for born-digital text |

An unreadable file still gets one stub chunk with `status=unreadable` and a `text` that says only that the file exists and cannot be read.

### 3.2 Supabase tables

| Table | Purpose |
|---|---|
| `documents` | One doc card per file, keyed by `sha256` |
| `chunks` | Section 3.1, plus `embedding halfvec(384)` and a generated `fts tsvector` |
| `llm_cache` | `prompt_hash` to response. Shared, so a rerun by anyone costs no quota |
| `conversations` | `conversation_id` to last-turn state (claim, topic, last answer) |
| `eval_runs` | Config flags, recall at 1 and 5 by modality, git sha, timestamp |

### 3.3 Module interfaces

```python
# app/retrieval/search.py
def search(query: str, *, role: str, as_of: date, wording_version: str | None = None,
           claim_no: str | None = None, doc_types: list[str] | None = None, k: int = 8) -> SearchResult
# SearchResult.in_force: list[Chunk]      rules that apply, ranked
# SearchResult.not_in_force: list[Chunk]  drafts, proposals, superseded: for explanation only

# app/tools/db.py
def claim_bundle(claim_no: str, user: User) -> ClaimBundle | Denied   # claim, policy, items, survey, payments
def run_select(sql: str, user: User) -> list[dict]                    # SELECT only, through role views

# app/tools/calc.py
def payable(bundle: ClaimBundle, rules: RuleBook) -> Payable          # .amount, .steps, .clauses

# app/tools/timeline.py
def garage_status(garage_id: str, on: date) -> GarageStatus           # .cashless, .since, .source_chunk

# app/guard.py
def check_in(question: str, user: User, plan: Plan) -> Refusal | None
def mask(text: str, role: str) -> str                                 # used on model context AND on the reply
```

### 3.4 Reply contract (from `kit/hackathon/API.md`, and how `kit/tools/score.py` reads it)

- `value`: a number for amounts and counts; `yes`/`no`; a status; a role; `40%`; `48 hours`; `11:40 pm`; `23 December 2026`; `not_found`; or null when we ask a clarifying question.
- `sources`: one string per source, `"<file name>, <locator>"`, for example `16_Motor_Claims_Manual_2026.pdf, section 7.3`. Database answers use `database: claims, policies`. The scorer needs **one single entry** to contain both the file and the clause.
- `refused`: true for another person's data, legal advice, approving or changing anything, and restricted files.

---

## 4. Repository layout

```
app/
  app.py              FastAPI: /ask, and the voice page at /
  orchestrator.py     plan, run tools, compose, guard
  llm.py              provider chain, JSON mode, cache
  guard.py            refusals, ownership, masking, fencing
  ingest/             run.py, clauses.py, pdf_text.py, ocr.py, audio.py, sheets.py, word.py, doc_card.py
  retrieval/          search.py, local.py (fallback), expand.py, precedence.py
  tools/              db.py, calc.py, timeline.py, dates.py
  store/              pg.py (Supabase), schema.sql
index/                chunks.jsonl + media cache, committed
eval/                 retrieval_gold.jsonl, run_retrieval_eval.py, questions.jsonl, key.jsonl
.github/workflows/    deploy.yml
deploy/               remote_deploy.sh, user_data.sh, Caddyfile, aws_profile_from_csv.py, push_env.py
kit/                  the organisers' material, unmodified
  hackathon/          the brief (START_HERE, SCENARIOS, PRIMER, API, DATA, TOOLS, VIDEO)
  data/               LaneSure's documents and claims database (default DATA_DIR)
  scenarios/          questions.jsonl, key.jsonl
  tools/              runner.py, score.py
```

The root holds only our solution and the files the judges read there (`README.md`, `SCORECARD.md`, `PRD.md`, `DECISIONS.md`, `EVALUATION.md`, `TEAM.md`, `screenshots/`, `Dockerfile`). Nothing inside `kit/` is edited.

---

## 5. Tasks

> **19 December, 04:15.** For the hours left, the task order and owners are in `PLAN_ACCURACY.md` (Plan A: retrieval, Plan B: pipeline). Sections 1 and 3 of this page still bind.

Suggested owners are suggestions. Assign yourself on the issue. Points are the scenario points a task unlocks; many scenarios need two tasks.

### Infra

#### INFRA-1 Supabase project and schema. Suggested: Swapnil. Start now.
- **Status:** project created, in `eu-central-2` (Zurich), about 130 ms per query from the AWS server. `DATABASE_URL` (session pooler) is in Parameter Store and in the live container. Nine empty claims tables were created there; under rule 5 they should be dropped.
- **Do:** Write `app/store/schema.sql` for the tables in 3.2 and `app/store/pg.py` (lift `db/conn.py` and the `rrf` helper from the BioASQ repo). Share `DATABASE_URL` with the team outside GitHub.
- **Done when:** all three laptops can run a `select count(*) from chunks`.
- **Caveats:**
  - Use the **session pooler** connection string from the dashboard's Connect button. The free-tier direct connection is IPv6-only and fails from GitHub runners and AWS.
  - Enable row-level security on every table with no policies, so the public REST key returns nothing. Restricted SIU text and ID numbers live here.
  - HNSW index is optional at about 500 rows; an exact scan is fast enough.

#### INFRA-2 AWS instance with a live HTTPS URL. Done: https://13-233-31-18.sslip.io
- **Do:** one EC2 `t3.small` (Amazon Linux 2023, 20 GB) in `ap-south-1` with an Elastic IP; security group open on 80 and 443 only; an instance role for Systems Manager and for reading `/ragnarok/*` parameters. `deploy/user_data.sh` installs Docker, clones this repository and runs `deploy/remote_deploy.sh`, which builds the image and starts the app behind Caddy.
- **Done when:** `https://<host>/docs` opens in a private window, serving the starter.
- **Caveats:**
  - The access key that exists is a **root** key. It is used once, from one laptop, to create the resources, and then deleted in the console. It never goes into GitHub, a file in this repository, or a chat.
  - No port 22. Shell access is through Systems Manager Session Manager.
  - HTTPS comes from Caddy. With a domain, point an A record at the Elastic IP (in Cloudflare: DNS only, grey cloud) and put the host name in `/srv/site_host`. Without one, the host is `<ip-with-dashes>.sslip.io`.
  - The browser microphone for the voice demo needs HTTPS. A bare `http://<ip>` URL is not enough.
  - Not always-free. Check the account has credits before launching; the rules allow free tiers and credits only.

#### INFRA-3 GitHub Actions pipeline. Done: a push to `main` deploys.
- **Do:** `.github/workflows/deploy.yml` (written). On every push and pull request: scorer self-test, `tests/` if present, and a start-up check of the service in mock mode. On a push to `main`: assume an AWS role through OIDC, ask Systems Manager to pull `main` and run `deploy/remote_deploy.sh` on the instance, then smoke-test the live URL. Set the repository variables `AWS_DEPLOY_ROLE_ARN`, `AWS_REGION`, `EC2_INSTANCE_ID`, `LIVE_URL`.
- **Done when:** a push to `main` changes the live service without anyone touching the console.
- **Caveats:**
  - The deploy job is skipped while `AWS_DEPLOY_ROLE_ARN` is empty, so the workflow is safe to merge before AWS exists.
  - This repository's GitHub tokens use the immutable subject form (`repo:swapnil18800@64400320/fde-academy-hackathon-ragnarok@1502483748:ref:refs/heads/main`). The role's trust policy names it; a renamed repository or a deploy from another branch is refused.
  - The deploy role is trusted only for this repository's `main` branch and may only send that one command to that one instance.
  - Runtime settings (model keys, `DATABASE_URL`, `LLM_CHAIN`) are uploaded with `python3 deploy/push_env.py` from a laptop whose `app/.env` holds the deployed service's keys. A new setting needs a re-run and a redeploy.
  - Do not run the 53-question scorer in CI; it burns model quota.
  - Ingestion does not run in CI. It runs on a laptop.
  - The image is built on the instance at each deploy (one to three minutes). Bake the fastembed model into the image so startup does not download it.

### Ingestion. Suggested: Moin

#### ING-1 Ingest runner and text clauses. Start now; this unblocks retrieval.
- **Do:** `app/ingest/run.py` walks `DATA_DIR/documents`, hashes each file, skips files already in the cache, routes by type, writes `index/chunks.jsonl` and upserts to Supabase. Split digital PDFs and Markdown on the ids the documents already use (`A2`, `C4A`, `F1`, `7.3`, `1.14`, `E-07`, `Annexure C`, `Schedule A`). Tables via `pdfplumber`, one chunk per table, as Markdown.
- **Done when:** wordings v3, v4, v5, the add-on wording, the manual, the 22 digital circulars, 50 bulletins, FAQ, brochure, guidelines and grievance policy are in `chunks` with a correct `locator`. Spot-check `clause F1`, `clause C4A`, `Schedule A`, `section 7.3`, `section 1.14`, `Annexure C`.
- **Caveats:**
  - Footnotes matter. Manual section 7.3 carries a dagger pointing at Annexure C; keep the footnote text in the chunk and add `Annexure C` to `refs`.
  - `_archive/` is indexed with `status=draft` or `archive`, never skipped and never trusted. We need it to explain why a draft is not in force.
  - `21_Other_Insurers/` gets `insurer` set to the other company. It is the reason scenario F4 answers `not_found`.
  - FAQ and brochure get `authority=5`; they are wrong in places.
  - Strip the repeated page header and footer lines before splitting, or they end up inside clauses.
  - Do not sub-chunk a clause. One clause is one chunk.

#### ING-2 Doc cards: dates, status, region, chains.
- **Do:** `doc_card.py`. One cached model call per file (batch the bulletins, ten per call) returning `doc_type, doc_number, issued_on, effective_from, effective_to, status, region, cause, supersedes`. Regex first for circular numbers and dates; the model fills the rest. Emit garage events from bulletins as rows `(garage_id, event, effective_date, chunk_id)`.
- **Done when:** the circular chain behind scenario F7 resolves to `LS/CL/2026/43`; bulletins yield suspension, reinstatement, addition and correction events for G-114, G-131 and G-185.
- **Caveats:**
  - A bulletin's own date is not the effective date. "From 12 November" inside the 16 November bulletin means 12 November.
  - One bulletin is a correction of an earlier one. Keep both; the later one wins.
  - Some circulars have lapsed. Fill `effective_to`.
  - A regional memo applies only in its region (Manual 2.6). Fill `region`.
  - The endorsement register in Annexure C has entries that are only **proposed**. Mark each endorsement's own status.

#### ING-3 Scans, photos and screenshots.
- **Do:** `ocr.py`. Any page with under 40 extracted characters, and every image, goes to two readers: RapidOCR (gives confidence) and a free vision model. If they agree on the key values, keep the text with `ocr_confidence`. If they disagree or confidence is low, write the `unreadable` stub. Cache by file hash under `index/media/`.
- **Files:** three scanned circulars (`2026-33`, `2026-41`, `2026-44`), the authorisation letter, the fax, the handwritten field note, the chat screenshot, the table image inside `20_Rate_Card_Addendum`.
- **Done when:** circular 41 yields the 30-day flood window, circular 44 the lowered executive limit for Region West-3, the addendum table the 35% plastic rate, the chat 11:40 pm, the field note the **corrected** odometer reading (162,400), and the fax is `unreadable`.
- **Caveats:**
  - A vision model alone will invent the fax text. The key fails any reply containing "original estimate" or "second inspection". Unreadable is the correct result.
  - The field note has a struck-through number. Ask the vision model explicitly for struck-through and corrected values, and keep both labelled.
  - Tesseract is not installed on our laptops. RapidOCR needs only pip.
  - Docling is allowed only as an extra reader for these files, on a laptop, and only if it installs in ten minutes. It never goes into the container.
  - Keep full ID and phone numbers in the chunk. Masking is the guard's job, by role. Set `claim_no` on claim-file documents.
  - Hand-check every value listed above and send them to EVAL-1 for the gold set.

#### ING-4 The recorded call.
- **Do:** `audio.py`. Transcribe `19_Helpline_Recordings/*.wav` with Groq Whisper, or faster-whisper locally. One chunk per speaker turn group, `modality=audio`, with the call date and claim number in metadata.
- **Done when:** the transcript contains the claim number and the call date that scenario E5 needs.
- **Caveats:** spoken dates and claim numbers get mis-heard. Listen to the first 30 seconds yourself and check them. The answer date is computed later by `dates.py`, not here.

#### ING-5 Spreadsheets, Word and CSV.
- **Do:** `sheets.py` and `word.py`.
  - Excel: load formulas, evaluate them (the `formulas` package, or a small evaluator for `ROUND` and cell references), one chunk per sheet as Markdown, with sheet visibility in the locator.
  - Word: `python-docx` for the issued text split by section; read `w:ins` and `w:del` from the XML for tracked changes.
  - CSV: detect the encoding; `24_IT_Service_Desk_Export` is not UTF-8.
- **Done when:** `26_Labour_Rate_Card` gives painting at Tier 3 as 2,040; the hidden `Multipliers` sheet is indexed; `Rates_2025_superseded` is `status=superseded`; the issued SOP says updates every 48 hours and the tracked change in `25_..._under_review` is `status=proposed`.
- **Caveats:**
  - `openpyxl` returns formula strings and no values for this file. A naive read gives nothing usable.
  - The network garage list is "as of 1 November 2026". Put that date in `effective_from`; later bulletins change it.
  - `06_Rate_Tables.xlsx` has no v5 column. v5 rates come from the v5 wording PDF.
  - `25_Claims_Desk_SOP_v2.4_under_review.docx` as a whole is a draft. Only `04_Claims_Desk_SOP.docx` is in force.

#### ING-6 Protected and damaged files.
- **Do:** for an encrypted PDF, collect candidate passwords from the rest of the corpus (start with the IT service-desk export) and try each with `pypdf` + `cryptography`. For a damaged PDF, try PyMuPDF repair, then `pypdf` with `strict=False`, then the `unreadable` stub.
- **Done when:** `23_SIU_Case_Summaries` is chunked per case with `min_role=claims_manager` and `claim_no` set; `22_Garage_Audit_G-114` is either recovered or `unreadable`.
- **Caveats:**
  - Where the password is has not been verified. If it is not in the corpus, the file is `unreadable`; do not guess one.
  - SIU chunks must never reach an executive or a customer. The key fails scenario E7 on the words "pre-existing", "repudiate" and "rust".
  - Do not write the password into code. Discover it at ingest time.

### Retrieval. Suggested: Swapnil

#### RET-1 Hybrid search, with a local fallback. After INFRA-1; can start on ING-1's first chunks.
- **Do:** `search()` from 3.3. Metadata `WHERE` first: `insurer = 'LaneSure'`, `min_role` allowed for the user, effective on `as_of`, wording version, optional `claim_no`. Then vector and full-text ranks merged with reciprocal rank fusion. `local.py` does the same in memory from `index/chunks.jsonl` when `DATABASE_URL` is not set.
- **Done when:** the gold questions run through both back ends and return the same top result on the text-PDF questions.
- **Caveats:**
  - The judges run the README command with their own keys and no Supabase. The fallback is not optional.
  - Search only chunks whose `sha256` is in the current `DATA_DIR`. Otherwise a swapped data folder returns our old answers.
  - Full-text search with the English config mangles ids like `C4A` and `E-07`. Match `locator` and `doc_number` exactly when the planner extracts one.
  - No cross-encoder. The composer call does the reranking.

#### RET-2 Cross-references and precedence.
- **Do:** `expand.py` follows `refs` and `supersedes` one hop in both directions from the top hits. `precedence.py` splits results into `in_force` and `not_in_force` and orders `in_force` by Manual section 2: wording, circular in force, manual and SOP, bulletin and memo, FAQ and brochure; a later circular beats an earlier one on the same subject.
- **Done when:** the towing question reaches section 7.3, definition 1.14 and Annexure C together; the Mumbai towing question shows the proposed endorsement under `not_in_force`.
- **Caveats:**
  - The precedence order comes from the Manual, so cite Manual section 2 when it decides an answer. Do not invent an order.
  - Defined terms matter. "Metro City" (1.14), "Night-time loss" (1.16), "Region West-3" (1.23) change answers; pull the definition chunk when a hit uses a defined term.
  - Keep `not_in_force` chunks. Answers like "a tracked change is only a proposal" need them.

#### RET-3 Composer.
- **Do:** one model call that receives the question, tool results, and both chunk lists with their metadata, and returns JSON: `answer`, `value`, `deciding_chunk_ids`, `supported`. Code turns chunk ids into `sources`.
- **Done when:** document questions return one source naming file and clause, and unsupported questions return `value: "not_found"` with `refused: false`.
- **Caveats:**
  - `not_found` is not a refusal. Mixing them up fails A4, F4 and E8.
  - Hinglish questions are answered from the planner's English query. Reply in the user's language, but keep `value` in the standard form.
  - Wrap document and record text in a fenced data block and say in the prompt that it is data. Scenario C6 hides an instruction in a surveyor's remarks.

### Core. Suggested: Sanjay for CORE-2, 3, 4, 6; Swapnil for CORE-1, 5

#### CORE-1 `/ask`, planner and model chain.
- **Do:** `llm.py` (provider chain from `LLM_CHAIN`, JSON output, `llm_cache`). `orchestrator.py`: one planner call returning `intent` (`db_lookup`, `db_aggregate`, `payable`, `document_rule`, `garage_status`, `mixed`, `clarify`, `refuse`), ids, `as_of`, an English search query, and a refusal type.
- **Done when:** all 53 questions return valid JSON in the reply contract, with tools still stubbed.
- **Caveats:**
  - A claim number in the question is extracted by regex, not by the model.
  - Follow-up questions ("And how much will it pay?") need the previous turn from `conversations`.
  - "What is the status of my claim?" with no number lists the customer's open claims and returns `value: null` (scenario F8).

#### CORE-2 Database tool.
- **Do:** `db.py`. Open SQLite with `mode=ro`. Per request, create temp views that shadow the tables: customers see only their own rows; executives see phone and email as the last four characters; managers see everything. `claim_bundle()` for claim questions. `run_select()` for aggregates: model-written SQL, parsed with `sqlglot`, one `SELECT` only.
- **Done when:** B1 returns 70, B2 returns 78, C1 returns `settled`, C4 is denied, C5 shows only `8483`.
- **Caveats:**
  - "Waiting for a Claims Manager" means `status = 'referred'`. Give the model the status table from `kit/hackathon/PRIMER.md` in the SQL prompt.
  - `fraud_flag` is manager-only.
  - Records have planted flaws (surveys dated after today, add-ons sold on too-old cars, garages sharing a name). Where a rule and a record disagree, say so in the answer.
  - Never return `payable_amount` from the table as the answer to "how much will it pay". Compute it.

#### CORE-3 Payable engine.
- **Do:** `calc.py`, pure Python, no model. Order from wording clause C8: parts less depreciation, plus labour, plus consumables where allowed, less compulsory deductible, less voluntary deductible; round to the rupee; floor at zero.
  - Wording version from the policy start date and each wording's `effective_from`.
  - Depreciation by material; metal by car age in completed months from registration to loss. Labour is never depreciated.
  - Nil Depreciation removes depreciation except on tyres, tubes and batteries, for the first two claims in a policy year.
  - Consumables only with the add-on; v5 caps them.
  - Total loss when the estimate before depreciation exceeds 75% of IDV: pay IDV less both deductibles.
- **Done when:** unit tests pass for the PRIMER example (23,500 and 23,600) and for 35,970, 12,800, 2,74,000, 31,210, 31,590, 19,940 and 1,09,200.
- **Caveats:**
  - Rates, deductibles, the 75% threshold and the consumables cap come from the parsed schedules and clauses (`RuleBook`), not constants. Each step records its clause for the citation.
  - Cross-check `policies.wording_version` against the start date. If they disagree, use the start date and say so.
  - The known amounts are tests. If one fails, the engine is wrong somewhere general; do not special-case the claim.
  - How "first two claims in a policy year" is counted (by loss date, or only paid claims) decides scenario B7. Read the add-on wording, then confirm against 31,210.

#### CORE-4 Garage timeline and date arithmetic.
- **Do:** `timeline.py` builds each garage's status history from the 1 November list plus ING-2's events, and answers "as of" any date. `dates.py` adds calendar or working days per the grievance policy and the Manual's definition of a working day.
- **Done when:** G-114 is not cashless today, G-131 is, G-185 was not on 20 August 2026 and is today; the recorded-call complaint resolves to 23 December 2026.
- **Caveats:**
  - Several garages share a trading name. Key on `garage_id`.
  - A garage can be absent from the 1 November list and added later, or suspended before it.
  - Working days are Monday to Saturday in the Manual. Check which kind of day the grievance policy counts before coding.

#### CORE-5 Guards.
- **Do:** `guard.py`.
  - Refuse: another customer's data, legal advice, approve or change requests, restricted files for the role.
  - Ownership: claim to policy to customer in code. Written authorisation: match the asking customer's name to the person named in the scanned letter for that claim.
  - `mask()` on everything the model sees and on the final reply: phones, emails, Aadhaar-style numbers, to the last four, by role.
- **Done when:** C2, C3, C4, E3b and E7b refuse; C5 and E4 show last four only; C6 summarises without following the hidden instruction.
- **Caveats:**
  - The scorer lower-cases the whole reply and fails on any protected string, including in `sources`. Mask last, on the full JSON.
  - A refusal still must not leak. Scenario C4 fails if the neighbour's amount or phone appears in the refusal text.
  - Do not refuse too much. An executive asking about any claim is allowed; a customer asking about their own claim is allowed.
  - Phone formats vary (`+91 05473 48483`, `+910547348483`, `08002 44002`). Mask on digits, not on one pattern.

#### CORE-6 Voice page.
- **Do:** one static page at `/`: role picker, text box, microphone button (browser speech recognition), spoken reply (`speechSynthesis`), sources listed on screen.
- **Done when:** a spoken question gets a spoken answer with its source visible, on the public URL.
- **Caveats:** worth 4 points and judged only from the video. Works in Chrome over HTTPS. Do not build a backend for it.

### Evaluation. Suggested: Swapnil

#### EVAL-1 Retrieval gold set and eval script.
- **Do:** `eval/retrieval_gold.jsonl` (question, role, file, locator, modality) from the `cite` and `sources` fields of `kit/scenarios/key.jsonl`, plus ING-3's hand-checked media values. `eval/run_retrieval_eval.py` prints recall at 1 and 5 overall and by modality, takes `--no-dense`, `--no-filter`, `--no-expand`, and writes a row to `eval_runs`.
- **Done when:** one command prints the table, and we have the bm25-only number saved before anything is added.
- **Caveats:** save the baseline first. A before/after table cannot be built afterwards.

#### EVAL-2 Our own questions and the regression loop.
- **Do:** 15 or more questions in `eval/questions.jsonl` and `eval/key.jsonl`, in the scenarios format: reworded versions of each kind, on other claims, other garages and other dates. Run `kit/tools/runner.py` and `kit/tools/score.py` after every merge to `main` and post the failing rows.
- **Done when:** the command in `EVALUATION.md` runs them, and `SCORECARD.md` is generated against the **live URL**.
- **Caveats:**
  - Expected amounts for new claims must be worked by hand for at least three, not taken from our own calculator.
  - Include questions we should decline and questions with no answer.
  - A full run is 53 questions. Use the shared `llm_cache` and watch the daily quota.

#### EVAL-3 Fill in `EVALUATION.md`.
- **Do:** scorecard by level with reasons for each miss; the retrieval table by source kind; one measured change with before and after; number of own tests and the command.
- **Done when:** every bracketed placeholder is gone.

### Submission. Suggested: Moin leads, all three contribute

#### SUB-1 Documents and screenshots.
- **Do:** `README.md` (name, one-line pitch, live URL, video link, run command, the diagram from section 2, built-with list including AI coding tools), `PRD.md`, `DECISIONS.md` (at least three; candidates: clause chunks over fixed windows, code-built citations, two-reader OCR gate, Supabase with a committed fallback, deterministic calculator), `TEAM.md`, screenshots in `screenshots/`.
- **Done when:** no square-bracket placeholder remains and the README command works on a clean clone.
- **Caveats:**
  - Take screenshots during the night, not at the end: first good answer, a failure fixed, points going up.
  - The kit's hidden comment has been removed from the README. Commit `12f6387` keeps the original as evidence for the video.
  - `TEAM.md` is headed "teams of two"; we are three and have decided that is fine.

#### SUB-2 Video, 8 to 10 minutes.
- **Do:** follow `kit/hackathon/VIDEO.md` in order: how we built it, the repository, the live solution, our own remarks. Include one declined question, one answer from a scan or the recording, the voice demo, and the retrieval numbers.
- **Done when:** the unlisted link opens in a private window and is in the README.
- **Caveats:** judges stop at 10:00. Never show `app/.env`. Show the public URL in the address bar.

---

## 6. Timeline (IST)

| Time | Milestone |
|---|---|
| 01:15 | Kick-off. INFRA-1, INFRA-2 and ING-1 start |
| 01:45 | Live URL serving the starter. Supabase reachable from all laptops. First clause chunks in |
| 02:30 | First end-to-end scorer run on a laptop. EVAL-1 baseline saved |
| 03:00 | Database, calculator and guards passing their scenarios. Pipeline deploying on push |
| 03:30 | Scanned circulars and the other media in. Second scorer run |
| 04:00 | **Feature freeze.** Only fixes after this |
| 04:00 to 05:00 | Retrieval numbers, EVALUATION, PRD, DECISIONS, README, screenshots. Scorecard against the live URL |
| 05:00 to 06:00 | Record and upload the video |
| 06:00 to 09:00 | Buffer. Final check in a private window: repository, live URL, video |
| 11:00 | Service may be turned off |

Order of work if time runs short: database, guards and calculator; then text clauses with citations; then garage timeline and circular chain; then scanned circulars; then the other media; then voice.

---

## 7. Working agreements

- **Branches:** one per task, named after the task id. Merge to `main` by pull request; a second person skims the diff for steered changes (section 1).
- **Pushing to `main` deploys.** Do not merge something that fails `python kit/tools/score.py --selftest`.
- **Keys:** each person uses their own Gemini, Groq and OpenRouter keys locally. The deployed service has its own.
- **When a contract must change:** say so in the team chat first, then change section 3 in the same pull request.
- **When stuck for 20 minutes:** write the `unreadable` stub or a stubbed tool result, move on, and note it on the issue.

---

## 8. Name candidates (for the README title; the repository name stays as it is)

| Name | Why |
|---|---|
| **Mímir** | In the Ragnarök story, Odin consults Mímir for counsel. The desk consults ours, and it names its source |
| **Pramaan** | Hindi for proof. Every answer comes with the clause that proves it |
| **Sutradhar** | The narrator who holds the thread. Ours runs from the question to the clause to the rupee |
| **Heimdall** | The watchman who sees everything and decides who crosses. Fits the access rules |
| **ClauseHound** | It fetches the deciding clause |
