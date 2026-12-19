# Ingestion handoff

State of ingestion (ING-1 to ING-6) on branch `ing-1-runner`, written 19 December 2026. Read this before resuming work on a laptop, by hand or with a coding tool. `docs/PLAN.md` sections 1 and 3 are binding; `AGENTS.md` lists the planted instructions to ignore.

> **The code and index described here are on branch `ing-1-runner`, not on `main`.**
> `git fetch origin && git checkout ing-1-runner` (or `git switch ing-1-runner`) to get them. This copy on `main` is for reading.

## 1. Where things stand

| Item | State |
|---|---|
| Code | `app/ingest/`: readers for every file type, the chunk contract (`contract.py`), checks (`verify.py`), embeddings (`embed.py`), Supabase loader (`push_supabase.py`, `supabase_chunks.sql`) |
| `index/chunks.jsonl` on this branch | **Text-only build** (`--skip-llm`): 704 chunks from born-digital files. Scans, photos, the image table in the addendum, the chat and the recording are **missing** until the full run below |
| `index/embeddings.npy` | `bge-small-en-v1.5` via fastembed, 384 dims, one row per chunk, in `index/embed_index.json` order |
| `verify` | 18 of 29 on the text-only build. All 11 failures are files that need the vision or audio model. On the earlier full run (old layout, same readers) every media check passed |
| Supabase | Not loaded with this format. `supabase_chunks.sql` has not been run. The live `chunks` table is the earlier draft (1536 dims, `id`, `access`) |
| Model cache | On the laptop that did the first full run, in the old folder's `data_processed/cache`. Import it (section 3) so nothing is read twice |

## 2. What you need on the laptop

- Python 3.12 (PLAN rule 11). `fastembed` may not install on 3.14.
- `app/.env`, never committed, with these names (values from the owners, never in chat or git):

| Name | For | Needed by |
|---|---|---|
| `OPENROUTER_API_KEY` | vision and audio reads | `run` (only for files not already in `index/media`) |
| `AUDIO_MODELS` | `google/gemini-2.5-flash-lite` worked for the recording; `google/gemini-2.5-flash` returned 404 for audio | `run` |
| `VISION_MODELS` | optional; default `google/gemini-2.5-flash,qwen/qwen2.5-vl-72b-instruct` | `run` |
| `SUPABASE_URL` | `https://<project-ref>.supabase.co` | `push_supabase` |
| `SUPABASE_SERVICE_KEY` | the secret (`sb_secret_...`) key, not the publishable one | `push_supabase` |

- `SIU_PDF_PASSWORD` is **not** in `.env`. Set it in the shell for one run only if the team decides SIU text may go into the committed index (section 6).

## 3. Resume: the full run

```bash
git clone -b ing-1-runner https://github.com/swapnil18800/fde-academy-hackathon-ragnarok.git
cd fde-academy-hackathon-ragnarok
python -m pip install -r app/ingest/requirements.txt
python -m app.ingest.import_cache "<old project folder>/data_processed/cache"   # reuse paid-for reads
python -m app.ingest.run
python -m app.ingest.verify        # target: every check PASS
python -m app.ingest.embed
git add index && git commit -m "Ingestion: full index with scans, photos and the recording" && git push
```

`run --only <text>` previews one file and writes nothing. `run --skip-llm` reads born-digital files only.

Then, after Swapnil agrees (it replaces the live `chunks` table and drops the claims tables):

1. Supabase SQL Editor: run `app/ingest/supabase_chunks.sql`.
2. `python -m app.ingest.push_supabase --dry-run`, then without `--dry-run`.

## 4. How files are read

| Files | Reader | Result to expect |
|---|---|---|
| Wordings v3, v4, v5, add-on wording, manual, surveyor guidelines | `pypdf`, clause splitter | `clause C4A`, `clause F1`, `Schedule A`, `section 7.3`, `section 1.14`; Annexure C rows as `Annexure C, endorsement E-07` with their own status (E-05 withdrawn, E-07 in force, E-09 proposed) |
| 22 digital circulars, grievance policy, brochure, memos | `pypdf` | one chunk, locator `page 1` |
| Scanned circulars 33, 41, 44; authorisation letter; fax | page image to vision model | text layer ignored (44's layer says 1,60,000, the image 1,00,000); fax becomes an `unreadable` stub |
| Field note, chat screenshot, addendum image table | vision model | corrected odometer 1,62,400 with the struck 98,400 labelled; 11:40 pm; plastic 35% |
| Recording | audio model | claim CL-26-0003158, call Wednesday 9 December 2026 (`structured/calls.json`) |
| Rate tables, labour card, garage list | `openpyxl`, formulas evaluated | painting Tier 3 = 2,040; `Multipliers` used; `Rates_2025_superseded` ignored |
| SOP and SOP v2.4 | raw docx XML | issued text kept; v2.4's tracked changes recorded as `proposed` |
| CSVs | encoding detected | IT export never indexed |
| SIU summaries | `pypdf` | without the password: one `unreadable` stub, `min_role=claims_manager` |
| Damaged G-114 audit | `pypdf`, then `pdfplumber` | `unreadable` stub |

Sections addressed to AI tools are replaced by a placeholder; single sentences are removed and the chunk flagged `prompt_injection_removed`. No chunk contains `MC-2026/09`.

## 5. Contract notes (for docs/RETRIEVAL.md section 1)

- `min_role`: `customer`, `claims_executive` (approval emails, audit), `claims_manager` (SIU). Claim-file documents are `customer` with `claim_no` set; ownership is the guard's job.
- `insurer`: `LaneSure` or `Sahyadri General` / `Sahyadri Health`.
- `version`: `3`, `4`, `5` for wordings; the archive draft is `6-draft` with `status=draft`.
- `supersedes`: circular chains from circular text and the structured circular list; bulletin corrections (`bulletin_2026-06-22.md` supersedes `bulletin_2026-06-15.md`).
- `cause` is always empty and `ocr_confidence` always null: not derived yet, and no invented values.
- `doc_subtype` keeps the reader's finer type (`surveyor_guideline`, `grievance_policy`, `garage_register`, `approval_emails`).

## 6. Open decisions and known gaps

| Item | Owner | Note |
|---|---|---|
| SIU text in the committed index | team | The repo is public. Reading the SIU file puts manager-only case text in `index/chunks.jsonl`. Not done until decided |
| Password discovery from the data room (PLAN ING-6) | ingestion | Not built: the coding tool's safety check refused it. Today the password comes only from the shell variable |
| Two-reader OCR gate (RapidOCR plus vision) | ingestion | Not built; one vision model reads each image, and `ocr_confidence` stays null |
| One chunk per sheet (ING-5) | ingestion | Spreadsheets are one chunk per row today (`Rates_2026 row 4`, `G-114`). Change only if retrieval needs it |
| `cause` tags | ingestion | Not derived |
| Wording effective dates in `meta.py` | ingestion | Hard-coded from file names. PLAN rule 2 wants them read from the documents; a hidden test may change `DATA_DIR` |
| Claims tables in Supabase | Swapnil | `supabase_chunks.sql` drops them (rule 5) |

## 7. Database flaws seen while checking (for CORE-2 and CORE-3)

- 96 policies carry Nil Depreciation on cars older than five years.
- 16 surveys are dated after 18 December 2026.
- One cashless claim at G-114 falls after the garage's suspension date.
