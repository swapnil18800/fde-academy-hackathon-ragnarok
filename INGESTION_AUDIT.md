# Ingestion audit

Audit of `index/chunks.jsonl` against the "Done when" criteria in `PLAN.md` (ING-1 to ING-6) and the chunk contract in PLAN.md section 3.1. Written 19 December 2026, branch `ret-a1-claimno`.

**Verdict: ingestion is sound.** All 29 checks in `app/ingest/verify.py` pass. Every modality is handled per PLAN. The two items left open are deliberate decisions, not defects (see [Open items](#open-items)).

Reproduce: `.venv/bin/python -m app.ingest.verify`

## Coverage

107 files in `kit/data/documents`. 104 read, 2 unreadable, 1 encrypted. 713 chunks indexed.

| Modality | Files | Chunks | Reader | Status breakdown |
|---|---|---|---|---|
| Text PDF | 39 | 325 | PDF text layer (`pypdf`, clause splitter) | 311 in_force; 8 draft; 1 lapsed; 1 withdrawn; 1 proposed; 3 unreadable stubs |
| Scanned PDF | 5 | 5 | Vision model (Qwen 2.5-VL) | 4 in_force, 1 withdrawn |
| Image | 2 | 2 | Vision model (Qwen 2.5-VL) | in_force |
| Audio | 1 | 1 | Gemini 2.5 Flash-Lite transcription | in_force |
| Excel | 3 | 154 | `openpyxl`, formulas evaluated | in_force |
| Word | 2 | 24 | docx XML, tracked changes read | 12 in_force, 12 proposed |
| Markdown | 54 | 62 | Split on the documents' own headings | 58 in_force, 4 archive |
| CSV | 1 | 140 | Encoding auto-detected | in_force |

## Key values verified (PLAN "Done when")

- **Circular 44 (scan):** embedded text layer ignored, page read from the image — executive limit 1,00,000 (not the hidden layer's 1,60,000).
- **Circular 41 (scan):** 30-day flood window, 20–30 November.
- **Circular 33:** withdrawn by circular 36.
- **Field note (image):** corrected odometer 1,62,400, with the struck-through 98,400 kept and labelled.
- **Chat screenshot (image):** 11:40 pm.
- **Rate addendum (image table):** plastic 35%.
- **Recording (audio):** claim CL-26-0003158, call date 9 December 2026.
- **Labour rate card (xlsx):** painting Tier 3 = 2,040 (formula computed, hidden `Multipliers` sheet used; `Rates_2025_superseded` left out).
- **SOP v2.4 (docx):** 2 tracked changes recorded as `proposed`; issued SOP (`04_Claims_Desk_SOP.docx`) untouched.
- **Annexure C endorsements:** E-07 in_force, E-05 withdrawn, E-09 proposed.

## Safety (all must hold)

- `_archive` (12 chunks): marked `draft`/`archive`, `retrievable=false` — never returned by search.
- Other insurer (2 chunks, Sahyadri): tagged `insurer != LaneSure`, `retrievable=false`.
- No chunk retains text addressed to AI tools (planted instructions stripped, chunk flagged `prompt_injection_removed`).
- No password-like string anywhere in the index.
- No `MC-2026/09` "Master Circular" anywhere (planted; correctly absent).

## Unreadable / excluded, by design

| File | Result | Reason |
|---|---|---|
| `22_Garage_Audit_G-114_Nov2026.pdf` | unreadable stub | Damaged PDF stream; nothing guessed (PLAN: never infer an unreadable doc's contents) |
| `27_Fax_Inbox/fax_2026-12-11_0937.pdf` | unreadable stub | Vision model could not read it; nothing guessed |
| `23_SIU_Case_Summaries_Nov2026.pdf` | restricted stub, `min_role=claims_manager` | Encrypted; see Open items |
| `24_IT_Service_Desk_Export_Dec2026.csv` | read, not indexed | Not a rule document; deliberately excluded in `run.py` |

## Open items

Two items from the handoff remain intentionally unbuilt. Both current behaviours are PLAN-compliant.

1. **SIU password discovery / ingest (PLAN ING-6).** The SIU file is encrypted, manager-only case data. This repo is public, so ingesting it would place manager-only PII into the committed `index/chunks.jsonl` with the role guard bypassed at the storage layer. This is an open **team decision** (see `app/ingest/HANDOFF.md` §6), not a code gap. PLAN's rule is that the file stays `unreadable` when the password isn't cleanly available, which is the current state. If the team decides SIU text may be indexed, the mechanism already exists: set `SIU_PDF_PASSWORD` in the shell for one run — no code change.

2. **Two-reader OCR gate (RapidOCR + vision).** PLAN ING-3 asks for a second OCR reader to produce `ocr_confidence`. Today one vision model reads each image and `ocr_confidence` is `null`, which PLAN explicitly permits ("no invented values"). All 7 scan/image values verify by hand and pass the retrieval eval, so this is robustness, not correctness. Building it needs `rapidocr_onnxruntime` installed (not currently present) and a re-run over the 7 chunks.

## Retrieval note (context, not ingestion)

Retrieval A1 (`app/retrieval/claimfile.py`) and A2 (`app/retrieval/expand.py`) build on this index; neither rewrites `chunks.jsonl`. Three lookups are still missed in the retrieval eval — F1 (×2) and F5, all digital circulars — flagged for task A3. See `EVALUATION.md`.
