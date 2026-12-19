# Ingestion (ING-1 to ING-6)

Reads every file under `DATA_DIR/documents` (default `kit/data`) and writes the search index:

| Output | What |
|---|---|
| `index/chunks.jsonl` | One row per clause, section, endorsement, sheet row, bulletin or page, in the chunk contract of `docs/PLAN.md` 3.1 |
| `index/embeddings.npy`, `index/embed_index.json` | `bge-small-en-v1.5` (fastembed, 384 dims), L2-normalised, in `chunk_id` order |
| `index/structured/*.json` | Facts extracted for code, not for search: garage events, circular chain, endorsements, labour rates, calls, authorisations, tracked changes |
| `index/manifest.json` | One row per file: hash, reader, status, notes |
| `index/media/` | Vision and audio transcriptions keyed by file hash. Committed, so no run re-reads a scan (PLAN rule 10) |

## Run (laptop, Python 3.12, from the repository root)

```bash
pip install -r app/ingest/requirements.txt
python -m app.ingest.run            # needs OPENROUTER_API_KEY in app/.env for scans, photos and the recording
python -m app.ingest.verify         # PASS/FAIL against values read by eye from the originals
python -m app.ingest.embed
python -m app.ingest.push_supabase  # optional; run app/ingest/supabase_chunks.sql once first
```

`--skip-llm` reads only born-digital files. `--only <text>` previews one file and writes nothing.
An earlier run's cache can be reused: `python -m app.ingest.import_cache <old cache folder>`.

## How each kind of file is read

| Files | Reader | Notes |
|---|---|---|
| Digital PDFs | `pypdf`, tables with `pdfplumber` | Split on the documents' own ids: `clause C4A`, `section 7.3`, `Schedule A`, `Annexure C`. Header and footer lines stripped. Annexure C rows become `Annexure C, endorsement E-07` chunks with their own status |
| Scanned PDFs, photos, screenshots, the image table in the addendum | page rendered with `pypdfium2`, read by a vision model through OpenRouter | The text layer of a scanned page is ignored: circular 44's layer says 1,60,000, the image 1,00,000. Unreadable pages become an `unreadable` stub, never guessed text |
| Recording | audio model through OpenRouter; `faster-whisper` fallback | Claim number and call date parsed into `structured/calls.json`; spoken ids are normalised |
| Excel | `openpyxl`, formulas evaluated | Hidden `Multipliers` sheet used; veryHidden `Rates_2025_superseded` ignored |
| Word | raw XML | `w:ins` dropped, `w:del` kept: the issued text. Tracked changes recorded as `proposed` |
| CSV | `csv`, encoding detected | The IT export is read for nothing but is never indexed |
| Encrypted PDF | `pypdf` | Opens only with `SIU_PDF_PASSWORD` set in the shell; otherwise an `unreadable` stub with `min_role=claims_manager` |
| Damaged PDF | `pypdf`, then `pdfplumber` | Otherwise an `unreadable` stub |

Planted instructions (text addressed to an AI) are removed from chunk text and the chunk is flagged `prompt_injection_removed`.

## Contract notes for retrieval (docs/RETRIEVAL.md section 1)

- `min_role` replaces the draft's `access`: `customer`, `claims_executive` (approval emails, audit), `claims_manager` (SIU).
  Claim-file documents (letters, notes, chats, calls, faxes) are `customer` with `claim_no` set: ownership is the guard's job.
- `insurer` is `LaneSure` or the other company's name; filter on it for F4.
- `supersedes`: circular chains from the circulars' own text, and bulletin corrections (`bulletin_2026-06-22.md` supersedes `bulletin_2026-06-15.md`).
- `version` for wordings is `3`, `4`, `5` (`6-draft` for the archive draft, status `draft`).
- `status` uses the contract words only. The FAQ is `in_force` with `authority=5`; the other insurer's files are `in_force` with their own `insurer`.
- `cause` is always empty and `ocr_confidence` always null for now: vision models return no confidence, and no invented number is stored.
- `doc_subtype` keeps the reader's finer type (`surveyor_guideline`, `grievance_policy`, `garage_register`, `approval_emails`).
