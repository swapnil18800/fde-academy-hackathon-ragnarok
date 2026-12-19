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
| `22_Garage_Audit_G-114_Nov2026.pdf` | unreadable stub | Truncated PDF: a repair recovers its structure but not its text (see Round 2). Nothing guessed |
| `27_Fax_Inbox/fax_2026-12-11_0937.pdf` | unreadable stub | Vision model could not read it; nothing guessed |
| `23_SIU_Case_Summaries_Nov2026.pdf` | restricted stub, `min_role=claims_manager` | Encrypted; see Open items |
| `24_IT_Service_Desk_Export_Dec2026.csv` | read, not indexed | Not a rule document; deliberately excluded in `run.py` |

## Open items

Two items from the handoff remain intentionally unbuilt. Both current behaviours are PLAN-compliant.

1. **SIU password discovery / ingest (PLAN ING-6). Resolved at run time, 19 December 05:30.** The password is found in the data room (the IT service desk export) by `app/restricted.py` when the service starts. The file is opened in memory only: its text never goes into `index/chunks.jsonl` or the public repository, and its chunks keep `min_role=claims_manager`, one per claim. E7a (manager) passes and E7b (executive) is declined on the live URL.

2. **Two-reader OCR gate (RapidOCR + vision).** PLAN ING-3 asks for a second OCR reader to produce `ocr_confidence`. Today one vision model reads each image and `ocr_confidence` is `null`, which PLAN explicitly permits ("no invented values"). All 7 scan/image values verify by hand and pass the retrieval eval, so this is robustness, not correctness. Building it needs `rapidocr_onnxruntime` installed (not currently present) and a re-run over the 7 chunks.

## Retrieval note (context, not ingestion)

Retrieval A1 (`app/retrieval/claimfile.py`) and A2 (`app/retrieval/expand.py`) build on this index; neither rewrites `chunks.jsonl`. Three lookups are still missed in the retrieval eval — F1 (×2) and F5, all digital circulars — flagged for task A3. See `EVALUATION.md`.

## Round 2 (Track A): measured, kept on a branch, not deployed

Four changes on branch `ret-round2-sanjay`, each measured by `eval/eval_retrieval.py` and `app/ingest/verify.py`.
Gate: keep only if resolved recall at 5 does not drop and verify stays 29 of 29. **Both held: resolved recall
at 5 = 28 of 33 throughout; verify 29 of 29.** Resolved recall at 8 rose 28 → 29.

**Why it is not on the live service.** Measured at 06:55 on 19 December by replaying each kit question's search with and without the branch, no model called: all 29 documents questions would put a different set of passages in front of the composer. Some changes are gains (D2 now sees add-on clause N2, which the plural folding was for); others drop passages the current answers use (A4 loses the compulsory deductible sheet, E2a loses v3 clause F3). Every changed prompt misses the server's saved replies and needs fresh model calls, and by then Groq's daily quota was spent. Confirming the score would take a full live run on the slowest fallback model, which scored 81 of 110 on the same questions, before the 07:30 freeze. Resolved recall at 5 is the same on both (28 of 33), so the branch is kept for after the event, with its numbers here.

- **A1 — plural folding in the tokenizer (`app/retrieval/local.py`).** A plural word now also yields its singular
  stem, so a query and a document that differ only in number match (clause N2 says "Tyres"; D2 asks about "tyre").
  Resolved recall at 1 rose 18 → 19–20; raw recall at 1 rose 14 → 15. `-ss` words (class, loss) and ids are left alone.
- **A2 — grievance policy and FAQ split (`app/ingest/parsers.py`).** The grievance policy is now R1–R4 as well as a
  whole-document chunk (kept so a cross-rule question such as E5 still matches); the FAQ is one chunk per question
  with its own locator (`Q: How long does settlement take?`). This lets an unseen complaint-timeline or settlement
  question cite the single rule, not a whole page. +16 chunks. Recall at 5 unchanged; the FAQ's own NCB answer now
  ranks just above the wording on D3 (the wording is still top-5), which is the intended "FAQ quoted against the
  wording" behaviour.
- **A3 — damaged G-114 audit: recovery attempted, text unrecoverable.** The file is a Skia/HeadlessChrome PDF,
  **truncated** (no `xref`, no `trailer`, no `%%EOF`; 3 of 6 streams cut off mid-way). What was tried, in order:
  1. `pypdf` — fails (no cross-reference table).
  2. `pdfminer.six` and `pdfplumber` directly — fail (`PSEOF`, unexpected end of file).
  3. **`pikepdf`/qpdf structural repair — succeeds**: rebuilds the xref and opens 2 pages.
  4. Text extraction from the repaired copy — yields only `(cid:0)` glyph codes and offset-garbled letters.

  The file carries **zero ToUnicode CMaps** and its CID fonts are truncated, so the glyph ids cannot be mapped to
  characters. The text is physically present but unrecoverable as readable text. The salvage path now runs the qpdf
  repair and keeps extracted text only if it reads as prose (`_looks_like_prose`); for this file it does not, so the
  file stays an `unreadable` stub with **nothing guessed**. `pikepdf` added to `app/ingest/requirements.txt`
  (laptop-only; it does not go in the container).
- **A4 — `DECISIONS.md`** now records three retrieval decisions with numbers: hybrid search over BM25 alone
  (20 → 26 of 33), the cross-encoder reranker rejected (26 → 24), and the linked list kept apart (30 of 33 when counted).

Note on the index build: the committed model cache (`index/media`) is keyed by rendered-image hash and does not
hit on this machine's `pypdfium2`, so a full offline re-ingest would re-read the scans and spend vision credits.
Track A spends none, so A2/A3's index change was produced by regenerating only the born-digital files affected
(grievance, both FAQs, the G-114 stub) and merging them into the committed index; every media chunk is byte-identical.
