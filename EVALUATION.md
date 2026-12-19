# Evaluation

Updated 05:10 IST, 19 December 2026. Numbers below are from `eval/results/`; every run is appended to `eval/results/history.csv`. The plan that follows from them is `docs/PLAN_ACCURACY.md`.

## Scorecard

| Run | Points | Questions | Note |
|---|---|---|---|
| Kit starter on the live URL (baseline) | 6 of 110 | 5 of 53 | No planner, database tool, calculator or guards |
| Pipeline, first local run | 101 of 110 | 49 of 53 | Missed D1 (policy number in the search text), D2 (Hinglish), F1 ("hauled on a flatbed"), F2 (the Manual's cap taken over the wording) |
| Plus a query rewrite call, id-free search text, a precedence rule, neighbouring clauses | 103 of 110 | 50 of 53 | Fixed D1, F1, F2. Missed B3 (yes/no value on a "who" question), D2, E9b |
| Live URL, 06:26, after the id fix below and the OpenRouter fallback fix | 103 of 110 | 50 of 53 | Same misses: D2, F1, F2. No regressions. Median 0.6 s, because the replies are saved on the server |
| **Live URL, 08:40, final (c57124a): Gemini in the chain, classifier, no-guess fallback, web-only follow-ups** | **103 of 110** | 50 of 53 | No regression from the evening's changes: same misses D2, F1, F2. `POST /ask` output unchanged; `SCORECARD.md` is this run |
| Unseen-style set (`eval/extra_questions.jsonl`), live, 06:40 | 27 of 29 | 13 of 14 | Kit starter: 2 of 29. X14 (a question naming wording version 3) missed at retrieval; fixed in 76ef934 and checked on live (7 days, v3 clause F1). Median 24 s: fresh questions ran on the slowest fallback, as Groq's quota was spent |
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

## Free model quota and fallbacks, checked at 05:45 on 19 December

- **Groq, rolling daily limit of 100 requests per model:** gpt-oss-20b and gpt-oss-120b were at 100 of 100, and qwen3.8-27b had 32 left. When the judges call the service, most model calls will go to the OpenRouter fallbacks.
- **A failure found:** Nemotron 3.5 Super, a free reasoning model on OpenRouter, spent the whole token cap thinking and returned no reply. The short rewrite call, capped at 400 tokens, failed on it every time. GLM 5.3, the first OpenRouter fallback in the live chain, is also a reasoning model, but was rate-limited upstream and could not be tested. Gemma 4 is not a reasoning model.
- **The fix, in `app/llm.py`:** OpenRouter calls ask for low reasoning effort with the reasoning excluded, and get at least 1,400 tokens. Measured on a compose-size prompt: Nemotron replied in 15 s at a 1,400-token cap, 26 s at 3,000. It was added as the last fallback because it is too slow to come first under the 60-second limit.
- **Saved replies:** the server keeps every model reply on a host volume, keyed by prompt. A kit question asked again with the same passages costs no model call.

## A regression found at 06:20, and the check that now guards it

A kit run at 05:50 (OpenRouter models only, local) scored 72 of 110. It is recorded in `history.csv`, but it does not measure the models: the four calculator questions lost points without any model involved. The cause was our change for spoken claim numbers. It ate the space after a typed number ("CL-26-0004802 under" became "CL-26-0004802under"), so the plan found no claim, and payable, status and claim-file questions went to document search. It had been live since about 05:10. Fixed in `app/pipeline.py`. `tests/test_no_model_paths.py` now runs every kit question that needs no model through the pipeline in CI and checks each with the organisers' scorer. It fails on the old pattern.

## Is a miss the model or the pipeline?

The same 53 kit questions, the same code, with only the model chain changed:

| Chain | Points | Missed | Latency p95 |
|---|---|---|---|
| Groq first (gpt-oss-20b, qwen3.8-27b, gpt-oss-120b), live | 103 of 110 | D2, F1, F2 | under 1 s (saved replies); 37 s on the first run |
| OpenRouter only, Nemotron 3.5 Super first, local | 81 of 110 | D8, E10, E1b, E2b, E4, E5, E9b, F1, F7 | 54 s |

- **D2 and F2 are the model's decision.** Nemotron got both right with the same passages in front of it. A stronger model in first place would likely recover them, at the cost of speed.
- **F1 is the pipeline's.** Both chains miss it: the definition it needs (Manual 1.14, Metro City) is not among the linked passages.
- **Nemotron stays last in the chain.** It loses 8 questions the Groq models pass, and its 95th percentile is too close to the 60-second limit.
