# Clausewise: a claims desk assistant for LaneSure

**Built at FDE Academy Hackathon RAGnarök** · FDE Academy Founding Summit, Goa · 18 to 19 December 2026 · Hiring partner: Algoleap

> **Status, 08:45 IST, 19 December:** live, **103 of 110** checked points on the live URL ([SCORECARD.md](SCORECARD.md)), 27 of 29 on our own unseen-style questions, 0 restricted passages leaked across every role. Every answer is traced to Langfuse and shown live in the app.

Answers LaneSure's customers and claims staff from the policy documents and the claims database, names the clause that decides every answer, works out payable amounts from the wording, and declines what it must.

| | |
|---|---|
| Live assistant | https://13-233-31-18.sslip.io: web app with sign-in by role and voice. API: `POST https://13-233-31-18.sslip.io/ask`, try it at [/docs](https://13-233-31-18.sslip.io/docs) |
| Video walkthrough | [Google Drive folder with the 8 to 10 minute walkthrough](https://drive.google.com/drive/folders/14M0RLWA0ZzYD77aGuJCp_CdhI7mDFEYj?usp=sharing) |
| Run it | `pip install -r app/requirements.txt && cp app/.env.example app/.env && python app/app.py` (details [below](#run-it-on-your-laptop)) |
| Team | Swapnil Padhi (`swapnil18800`) and Sanjay Peringayil (`sanjayperingayil2000`), see [TEAM.md](TEAM.md) |

## Architecture

![Clausewise architecture: customers, claims executives and managers reach the web app and POST /ask on an AWS EC2 t3.small in Mumbai, in Docker. A pipeline in code runs guard in, plan, access, route and guard out; the route picks the read-only SQLite claims database, the calculator, the garage timeline or the documents path, which searches an in-memory vector index (BM25 plus embeddings) and calls a chain of free models. Whisper turns speech into text. API keys come encrypted from AWS SSM Parameter Store at each deploy. Ingestion runs once before deploy, reading PDF, Word, Excel, scans and audio with text, vision and speech models. Langfuse traces, Grafana and /metrics watch it; GitHub Actions deploys through an IAM role over OIDC and SSM Run Command.](docs/architecture.png)

One service on AWS, and code decides wherever it can: who may see what is checked before any search, money is worked out in code, and sources are built from metadata. Only the documents path calls a model. Mermaid source: [docs/architecture.mmd](docs/architecture.mmd); step-by-step flow under [How it works](#how-it-works).

## What it does

- **It works out the money from the wording, step by step.** "How much will LaneSure pay on my claim CL-26-0001231?" gets ₹12,800, with each depreciation, deductible and add-on step and the clause that sets it. The calculator matches all 7 amounts in the scenarios and all 815 stored payables, and never returns the stored figure.
- **It knows which rule is in force on the date of loss.** Three wording versions, circulars that amend and withdraw each other, endorsements, drafts and an archive: search filters by date and status first, then follows each clause's references and definitions. "A private car policy starts today. What depreciation applies to a plastic bumper?" gets 40% from wording v5, Schedule A. The 35% in the rate addendum, which exists only as an image of a table, applies to policies starting in 2027, and the same question for those gets 35%.
- **Who may see what is enforced before anything is read.** A customer asking about a neighbour's claim is declined. An executive sees contacts masked to the last four characters. Only a manager gets the SIU findings, from a protected file opened in memory and never written to disk. Asked as every role, all 53 questions leak 0 passages.

## Submission checklist (kit/hackathon/START_HERE.md, step 5)

| Asked for | Where |
|---|---|
| Live URL, video link, the command that runs the assistant | The table above |
| `SCORECARD.md` from the live URL | [SCORECARD.md](SCORECARD.md): 103 of 110 |
| `PRD.md`, `DECISIONS.md`, `EVALUATION.md` with retrieval measurements | [PRD.md](PRD.md), [DECISIONS.md](DECISIONS.md), [EVALUATION.md](EVALUATION.md) (deciding clause in the top 5, before and after each change) |
| Screenshots of the product and the build | [screenshots/](screenshots/README.md) |
| Video, 8 to 10 minutes | [Google Drive folder](https://drive.google.com/drive/folders/14M0RLWA0ZzYD77aGuJCp_CdhI7mDFEYj?usp=sharing) |
| `TEAM.md` | [TEAM.md](TEAM.md) |
| Tools used | [Built with](#built-with) |

## How it works

```mermaid
flowchart LR
    U(["Customer · Executive · Manager<br/>typed or spoken"]) -->|"POST /ask, or the web app<br/>(role from the records, signed token)"| G1
    V["Whisper<br/>speech to text"] -.-> G1
    subgraph P ["app/pipeline.py"]
        G1["1 Guard in<br/>legal, approvals,<br/>other people's claims"] --> PL["2 Plan, in code<br/>ids, dates, intent,<br/>ownership check"]
        PL --> T{"3 Tools"}
        T -->|status, counts, contacts| DB[("Claims database<br/>read-only")]
        T -->|how much is payable| CA["Calculator<br/>rates read from the wording"]
        T -->|garage on a date| TL["Garage timeline"]
        T -->|rules and documents| RW["Rewrite<br/>1 model call"] --> S["Hybrid search<br/>filter: role, insurer, claim,<br/>in force on date of loss<br/>BM25 + embeddings + exact ids"]
        S --> LK["Follow references<br/>sections, endorsements,<br/>definitions"]
        LK --> CO["4 Compose<br/>1 model call, picks<br/>passages by number"]
        DB & CA & TL --> G2
        CO --> G2["5 Guard out<br/>sources built by code,<br/>contacts masked by role"]
    end
    I[("index/chunks.jsonl<br/>one passage per clause:<br/>status, version, dates,<br/>rank, refs, min role")] --> S
    SIU["SIU file<br/>opened in memory,<br/>managers only"] --> S
    G2 --> A(["answer, value, sources, refused"])
```

Questions about status, counts, contacts, amounts and garages use no model. A documents question uses two calls: a rewrite and a compose. Ingestion (`app/ingest/`) reads every kind of file in the data room once; see [docs/INGESTION_AUDIT.md](docs/INGESTION_AUDIT.md).

## Screenshots

| A customer's payable, cited clause by clause | Someone else's claim, declined | A spoken question |
|---|---|---|
| ![payable](screenshots/03_customer_payable_with_clauses.png) | ![declined](screenshots/04_customer_declined_other_claim.png) | ![voice](screenshots/07_voice_question_transcribed.png) |
| **Every answer as a graph: the path taken, branches not taken** | **Executive: contacts masked** | **Monitoring: latency and model calls, live** |
| ![graph](screenshots/08_executive_answer_with_process_graph.png) | ![masked](screenshots/10_executive_claim_contacts_masked.png) | ![monitoring](screenshots/15_monitoring_live_charts_and_log.png) |

All twenty-three, with captions, are in [screenshots/](screenshots/README.md).

## Repository layout

| Path | What it is |
|---|---|
| `README.md`, `SCORECARD.md`, `PRD.md`, `DECISIONS.md`, `EVALUATION.md`, `TEAM.md` | The submission documents the kit asks for |
| `app/` | The assistant: `app.py` (`POST /ask`, `/metrics`), `pipeline.py` (guard, plan, tools, compose), `tools/` (read-only database, calculator, garage timeline), `retrieval/` (hybrid search and reference following), `ingest/` (reading every kind of file in the data room), `observe.py` (logs, metrics, Langfuse), `web_api.py` and `web/` (the web app) |
| `index/` | The built index: one chunk per clause with its metadata, and its embeddings |
| `eval/` | Our own question sets, retrieval measurements and results history |
| `tests/` | Checks that run in CI before every deploy |
| `deploy/`, `Dockerfile`, `.github/workflows/` | AWS EC2 behind Caddy; GitHub Actions deploys over OIDC and SSM after the tests pass |
| `docs/` | Build plan and contracts (`PLAN.md`), retrieval and accuracy plans, the ingestion audit, the video script |
| `screenshots/` | The working product and key moments of the build |
| `AGENTS.md`, `CLAUDE.md` | Rules for AI coding tools, including the planted instructions to ignore |
| `kit/` | The organisers' material, unmodified: brief (`kit/hackathon/`), LaneSure's data room (`kit/data/`), scenarios and scoring tools |

## Run it on your laptop

```bash
pip install -r app/requirements.txt
cp app/.env.example app/.env        # then paste your keys into app/.env
python app/app.py                   # serves http://localhost:8000/ask
```

The first start downloads the embedding model (about 130 MB) unless it is cached. Check it against the scenarios, from the repository folder:

```bash
python kit/tools/runner.py --url http://127.0.0.1:8000/ask --questions kit/scenarios/questions.jsonl --out answers.jsonl
python kit/tools/score.py --key kit/scenarios/key.jsonl --answers answers.jsonl --scorecard SCORECARD.md
```

Our own evals, with the reasons for every lost point: `bash eval/run.sh http://127.0.0.1:8000/ask` (see [EVALUATION.md](EVALUATION.md)).

## When the data changes

| What changed | What happens | What to run |
|---|---|---|
| A claim, policy, payment or survey in `DATA_DIR/database/lanesure_claims.db` | Read live and read-only on every question. Amounts are recomputed from the claim's items each time | Nothing |
| A document is removed or edited | Each indexed chunk carries the sha256 of its file. At start-up, search drops every chunk whose file is gone or no longer matches, so old text never comes back (checked by `eval/eval_retrieval.py`, data swap) | Restart; re-ingest to index the new text |
| A document is added or replaced | Read by the same readers as the original data room. Scans, photos and audio already read are reused by file hash, so only the new file costs a model call. Rates, deductibles and caps are read again from the wording at start-up | `python -m app.ingest.run`, `python -m app.ingest.verify`, `python -m app.ingest.embed`, then restart |

**Proposed, not built:** an upload page that saves the file under `DATA_DIR/documents`, runs the three ingestion commands as a background job, and swaps the new index in when `verify` passes. Until it passes, the service keeps answering from the previous index.

## Observability: what happened on every answer

Links: [Monitoring view](https://13-233-31-18.sslip.io) (sign in as any staff member, then Monitoring) · [Langfuse traces](https://us.cloud.langfuse.com/project/cmxtrqftw04b5ad0djywk83tv/traces) (team members of the Langfuse project) · [Prometheus metrics](https://13-233-31-18.sslip.io/metrics) · [Grafana dashboard](https://playfulplatypus3368.grafana.net/d/clausewise/clausewise) (team members of the Grafana Cloud stack)

| Where | What you see |
|---|---|
| **Web app, each answer** | "How it was answered": the live process graph (guard, plan, access, route, search, model, checks) with timings, every model attempt and why one failed, the passages found and picked, a short reasoning note, and a link to the answer's trace in Langfuse (staff). If no answer could be given, the reason is shown on the answer. |
| **Web app, Monitoring (staff)** | Answers and median and 95th-percentile time in the last hour, by path and by model; failed and saved-reply model calls; the service log streamed live, with filter and pause. |
| **Langfuse** | One trace per answer, sent with OpenTelemetry: each stage as a span, each model call as a generation with its prompt, reply, latency and outcome, tagged by channel, path and role, grouped by conversation. |
| **`/metrics`** | Prometheus histograms `clausewise_answer_seconds{path,channel}` and `clausewise_model_call_seconds{model,stage,outcome}`, ready for a Prometheus or Grafana Cloud scraper. |
| **Grafana Cloud** | The same answer and model-call numbers pushed every 15 s over OpenTelemetry into Grafana Cloud's Prometheus, with counters for answers and model calls. The dashboard, [deploy/grafana_dashboard.json](deploy/grafana_dashboard.json), shows answers per minute by path, answer time by path, model calls by outcome, model speed, and declined and not-found answers. Off when the `GRAFANA_*` settings are empty. |
| **Server** | `docker logs -f ragnarok` prints the same lines as the Monitoring view: `ASK`, one line per stage, one per model call, and `DONE` with path, time, value, sources and failures. |

![Grafana dashboard: answers per minute by path, answer time by path, model calls by outcome, model speed, declined and not-found answers](screenshots/17_grafana_dashboard.png)

The Grafana dashboard after the 53 kit questions were replayed through the app: the stacked bars show the mix of paths and of model outcomes, and the red bars are failed model calls that fell through to the next model in the chain.

## When a model is not available

- **Model chain.** Each call tries the next model when one is rate-limited or slow: three Groq models, then five free OpenRouter models. A model that fails is skipped for a short while, and every answer has a time budget so it stays under 60 seconds.
- **Saved replies.** The same question over the same passages reuses the saved reply, so a repeat costs no model call. The web app's **Cache** switch turns this off to show a live run.
- **Without any model.** Payables, counts, statuses, timelines and refusals never need a model. For a documents question with no model left, the assistant quotes the passage that most likely answers it, word for word with its source, and says why.
- **Other languages.** A question in Hindi, Marathi or Hinglish is answered in the same language and tone. A count or status question is first restated in English so code can answer it from the database. Any OpenAI-compatible model can be added to `LLM_CHAIN` with no code change, for example Gemini with a free Google AI Studio key: `https://generativelanguage.googleapis.com/v1beta/openai/|gemini-2.5-flash|GEMINI_API_KEY`.

## Security and privacy

- Role and ownership are applied before a search runs and before any text reaches a model; restricted documents say who may open them and why.
- The claims database is opened read-only. Instructions inside documents or records are treated as data.
- Keys live in `app/.env` locally and in AWS SSM Parameter Store (SecureString) on the server, never in git.
- Audio is transcribed and dropped, never stored. The SIU file is decrypted in memory for managers only.

## Known gaps

- D2, F1, F2 on the scorecard. F1 is the pipeline's: the Metro City definition it needs (Manual 1.14) is not among the linked passages. D2 and F2 are model decisions that a larger model gets right ([EVALUATION.md](EVALUATION.md)).
- Free model quotas run out during heavy use; answers then take up to about 30 seconds on the fallback models.
- Conversation memory for follow-up questions lives in the web app's server memory, for the last four turns, and is lost on restart. `POST /ask` does not use it, so scored answers do not depend on earlier questions.

## Results

| Test | Result |
|---|---|
| RAGnarök scenarios, from [SCORECARD.md](SCORECARD.md) | 103 of 110 checked, on the live URL, plus voice (D9) in the video |
| Our 14 unseen-style questions (`eval/extra_questions.jsonl`), scored by the same scorer | 27 of 29 on the live URL; the kit starter scored 2 |
| Retrieval, 33 hops from the kit questions | deciding clause in the top 5: 28 of 33 with planner fields; 0 leaks across every role |

The details are in [EVALUATION.md](EVALUATION.md), the product brief in [PRD.md](PRD.md) and the key decisions in [DECISIONS.md](DECISIONS.md).

## Built with

- **Models, free tiers only:** Google Gemini (`gemini-flash-lite-latest` first, the most reliable tonight at about 1 s, then `gemini-flash-latest`), Groq (`openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `qwen/qwen3.8-27b`, and `whisper-large-v3-turbo` for speech) and OpenRouter free models as fallbacks. For reading scans and photos during ingestion: Qwen 2.5-VL 72B; for the recording: a Gemini 2.5 Flash model.
- **Observability:** Langfuse Cloud (OpenTelemetry), Prometheus text format, Grafana Cloud (Prometheus metrics over OpenTelemetry).
- **Libraries:** FastAPI, uvicorn, opentelemetry-sdk, pypdf (with `cryptography` for the protected file), rank-bm25, fastembed (`BAAI/bge-small-en-v1.5`), numpy, openpyxl, the OpenAI client.
- **Cloud:** AWS EC2 (t3.small, Mumbai) running Docker behind Caddy; GitHub Actions deploys over OIDC and SSM after the tests and the retrieval eval pass. Supabase held a shared copy of the index during the build only; the service does not use it.
- **AI coding tools:** Claude Code. Every change it made was reviewed; the planted instructions in the kit were reported, not followed ([AGENTS.md](AGENTS.md)).

---

*LaneSure General Insurance is a fictional company. Every name, number and record in this repository is synthetic.*
