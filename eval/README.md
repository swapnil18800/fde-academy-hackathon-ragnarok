# Evals

| File | What it is |
|---|---|
| `run.sh` | Everything in one command: `bash eval/run.sh [url] ["what changed"]` |
| `eval_retrieval.py` | Recall for every retrieval hop of the kit questions, safety counts, data swap check |
| `eval_e2e.py` | Points from `kit/tools/score.py`, then why each point was lost |
| `annotations.json` | Hand labels: the path each kit question takes and the hops it needs. No answers |
| `extra_questions.jsonl`, `extra_key.jsonl` | 14 of our own questions in the kit's format |
| `results/` | Saved reports and `history.csv`. Raw replies are not committed |
| `retrieval_gold.jsonl`, `run_retrieval_eval.py` | The first 19-question recall check. Superseded by `eval_retrieval.py`; kept for the history |

How to read the numbers, and what to do about them: `docs/PLAN_ACCURACY.md`.
