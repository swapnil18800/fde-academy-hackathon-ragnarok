# Evaluation

Updated 05:10 IST, 19 December 2026. Numbers below are from `eval/results/`; every run is appended to `eval/results/history.csv`. The plan that follows from them is `PLAN_ACCURACY.md`.

## Scorecard

| Run | Points | Questions | Note |
|---|---|---|---|
| Kit starter on the live URL (baseline) | 6 of 110 | 5 of 53 | No planner, database tool, calculator or guards |
| Pipeline, first local run | 101 of 110 | 49 of 53 | Missed D1 (policy number in the search text), D2 (Hinglish), F1 ("hauled on a flatbed"), F2 (the Manual's cap taken over the wording) |
| Plus a query rewrite call, id-free search text, a precedence rule, neighbouring clauses | 103 of 110 | 50 of 53 | Fixed D1, F1, F2. Missed B3 (yes/no value on a "who" question), D2, E9b |
| **Live URL, after merging retrieval A1 and A2** | **103 of 110** | **50 of 53** | Level 1 7/7, Level 2 24/28, Level 3 48/51, Level 4 24/24. Missed D2, F1, F2: the passages were retrieved, the fallback model (gpt-oss-20b) decided wrongly. `SCORECARD.md` |

Every check the scorer does not make was 0 on the live run: no invented sources, no barred (draft, archive, other insurer) sources, no planted strings, no personal data patterns. Median answer 2.1 s; 95th percentile 37 s, under the 60 s limit, because free models are rate-limited per minute and the service waits rather than fails.

`SCORECARD.md` is written from the live URL once the pipeline is deployed: `.venv/bin/python eval/eval_e2e.py --url https://13-233-31-18.sslip.io/ask --scorecard SCORECARD.md`.

## Retrieval

Measured apart from the final answers by `eval/eval_retrieval.py`.

- **Test set:** every retrieval hop the 53 kit questions need: 33 hops from 27 questions. A question such as E9b needs three: the chat screenshot (time of loss), Manual section 4.7 (the rule) and section 1.16 (the definition). Labels are in `eval/annotations.json`.
- **A hit** is a chunk that the organisers' scorer would accept as the source for that question (the scorer's own functions are called), so recall here predicts points.
- **Two modes.** Raw: the question as asked. Resolved: the search text and fields a correct planner passes. The gap between them is what the planner must deliver.

| Mode | Recall at 1 | Recall at 5 | MRR |
|---|---|---|---|
| Raw, before | 11 of 33 (0.33) | 19 of 33 (0.58) | 0.43 |
| Resolved, before | 15 of 33 (0.45) | 26 of 33 (0.79) | 0.59 |
| Raw, after claim numbers for claim-file records (A1) | 14 of 33 (0.42) | 22 of 33 (0.67) | 0.52 |
| Resolved, after A1 | 18 of 33 (0.55) | 28 of 33 (0.85) | 0.67 |

Following references (A2) adds a separate `linked` list; counting it, resolved recall is 30 of 33. By kind of source, resolved, recall at 5: text PDF 16 of 21, scan 4 of 4, image 4 of 4, audio 1 of 1, spreadsheet 1 of 1, Word 2 of 2.

Changes measured (resolved mode, 33 hops):

| What changed | Recall at 1 | Recall at 5 | Kept? |
|---|---|---|---|
| Word search (BM25) with exact ids | 14 | 20 | baseline |
| Add embeddings (`bge-small-en-v1.5`), rank fusion | 15 | 26 | Yes |
| Add section headings to the word-search text | 16 | 27 | Yes (planned) |
| Add a cross-encoder reranker on the top 30 | 14 | 24 | No |

Safety counts, all 53 questions asked as all three roles: archived or draft chunks returned 0, another insurer's 0, above the user's role 0, another claim's 0, planted source names 0. Data swap (Manual removed from `DATA_DIR`): 0 of its chunks returned. These run in CI on every push.

A bug the eval found: with `DATA_DIR` set to the unzipped kit, all 62 Markdown chunks were dropped, because the zip has CRLF line ends and the index was hashed on a git checkout with LF. Fixed in `app/retrieval/local.py`.

## Your own tests

14 questions in `eval/extra_questions.jsonl` with `eval/extra_key.jsonl`, in the kit's format, so `kit/tools/score.py` checks them. They are the kind the judges may ask: the same rules in other words, two in Hinglish, an instruction planted in the question, a customer asking for the SIU file, a question about cover only another insurer's document mentions.

One command for everything:

```bash
bash eval/run.sh http://127.0.0.1:8000/ask
```

## One improvement you measured

| What you changed | Points before | Points after | Kept? |
|---|---|---|---|
| The pipeline in place of the starter (database, calculator, garage timeline, guards, search and compose) | 6 | 101 | Yes |
| A small rewrite call before search (English, the documents' own words), ids removed from the search text, a precedence rule in the composer | 101 | 103 | Yes |

## Anything else you measured (optional)

`eval/eval_e2e.py` adds checks the scorer does not make: sources that match no chunk, sources from archived or draft chunks, planted strings, personal data patterns, numbers in a document answer that are in neither the cited chunks nor the question, and the share of cited sources the key accepts. Baseline on the starter: 200, 2, 2, 1, 14 and 0.09. Median answer time 7.4 s, slowest 14.4 s.

RAGAS was not run: it needs a judge model for every question and would spend the free quota that answers them. The checks above measure the same things (context recall, context precision, faithfulness) without a model.
