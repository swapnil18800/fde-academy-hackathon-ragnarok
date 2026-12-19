# Who built what

| Person | GitHub handle | What they built | Key commits |
|---|---|---|---|
| Swapnil Padhi | `swapnil18800` | Plan and contracts (`docs/PLAN.md`, `AGENTS.md`); AWS deploy with CI over OIDC; ingestion of every file kind, including scans, the photo and the recording; the answering pipeline (guard, plan, database, payable calculator, garage timeline, compose, output guard); the protected SIU file opened in memory; evals for retrieval and end to end; the web app with role-based sign-in and voice | `19786a8` plan, `2f2acde` deploy, `7a58da9` full index, `112c4de` evals, `0e09eb6` pipeline, `771a4fc` voice, `7874c08` web app |
| Sanjay Peringayil | `sanjayperingayil2000` | Hybrid search over the index (word search plus embeddings, rank fusion, exact ids) and its recall eval; claim numbers for claim-file records (A1); reference and definition following (A2); the ingestion audit | `e981f7e` search, `1a82fa4` A1, `0019f32` A2, `566985a` audit |

Commits `7a58da9` and `2ff4b67` were pushed from a second laptop and carry the author name Mohammed Moin. Commits authored "Claude" were made by an AI coding tool during ingestion.

## How we split the work

- **First:** one plan with fixed contracts: the chunk format, the `/ask` reply and the trace. With those agreed, ingestion, search and the pipeline could be built at the same time without waiting on each other.
- **After the first end-to-end eval:** two tracks with separate files. Sanjay owned `app/retrieval/*` and recall; Swapnil owned `app/pipeline.py`, the tools and the end-to-end score. Each change was kept only if its eval did not drop. The plans are in `docs/PLAN_ACCURACY.md`.
