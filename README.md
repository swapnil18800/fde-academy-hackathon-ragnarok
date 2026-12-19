# [Project name]: a claims desk assistant for LaneSure

**Built at FDE Academy Hackathon RAGnarök** · FDE Academy Founding Summit, Goa · 18 to 19 December 2026 · Hiring partner: Algoleap

> **Status, 06:45 IST:** live, 103 of 110 checked points on the live URL, 27 of 29 on our unseen-style questions ([SCORECARD.md](SCORECARD.md)). Lines in square brackets are still to be filled in.

Answers LaneSure's customers and claims staff from the policy documents and the claims database, names the clause that decides every answer, works out payable amounts from the wording, and declines what it must.

| | |
|---|---|
| Live assistant | https://13-233-31-18.sslip.io: web app with sign-in by role and voice. API: `POST https://13-233-31-18.sslip.io/ask`, try it at [/docs](https://13-233-31-18.sslip.io/docs) |
| Video walkthrough | [link, 8 to 10 minutes, see kit/hackathon/VIDEO.md] |
| Team | Swapnil Padhi (`swapnil18800`) and Sanjay Peringayil (`sanjayperingayil2000`), see [TEAM.md](TEAM.md) |

## What it does

- **It works out the money from the wording, step by step.** "How much will LaneSure pay on my claim CL-26-0001231?" gets ₹12,800, with each depreciation, deductible and add-on step and the clause that sets it. The calculator matches all 7 amounts in the scenarios and all 815 stored payables, and never returns the stored figure.
- **It knows which rule is in force on the date of loss.** Three wording versions, circulars that amend and withdraw each other, endorsements, drafts and an archive: search filters by date and status first, then follows each clause's references and definitions. "A private car policy starts today. What depreciation applies to a plastic bumper?" gets 40% from wording v5, Schedule A. The 35% in the rate addendum, which exists only as an image of a table, applies to policies starting in 2027, and the same question for those gets 35%.
- **Who may see what is enforced before anything is read.** A customer asking about a neighbour's claim is declined. An executive sees contacts masked to the last four characters. Only a manager gets the SIU findings, from a protected file opened in memory and never written to disk. Asked as every role, all 53 questions leak 0 passages.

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

Questions about status, counts, contacts, amounts and garages use no model. A documents question uses two calls: a rewrite and a compose. Ingestion (`app/ingest/`) reads every kind of file in the data room once; see [INGESTION_AUDIT.md](INGESTION_AUDIT.md).

## Screenshots

| A customer's payable, cited clause by clause | Someone else's claim, declined | A spoken question |
|---|---|---|
| ![payable](screenshots/03_customer_payable_with_clauses.png) | ![declined](screenshots/04_customer_declined_other_claim.png) | ![voice](screenshots/07_voice_question_transcribed.png) |
| **Executive: contacts masked** | **Document library with clause metadata** | **Evaluation** |
| ![masked](screenshots/10_executive_claim_contacts_masked.png) | ![documents](screenshots/11_document_library_clause_metadata.png) | ![evals](screenshots/13_evaluation_dashboard.png) |

All fourteen, with captions, are in [screenshots/](screenshots/README.md).

## Repository layout

| Path | What it is |
|---|---|
| `app/` | The assistant: `pipeline.py` (guard, plan, tools, compose), `tools/` (read-only database, calculator, garage timeline), `retrieval/` (hybrid search), `ingest/` (reading the data room) |
| `eval/` | Our own tests and retrieval measurements |
| `screenshots/` | The working product and key moments of the build |
| `PLAN.md`, `AGENTS.md` | Build plan and contracts; rules for AI coding tools |
| `PRD.md`, `DECISIONS.md`, `EVALUATION.md`, `TEAM.md` | Submission documents |
| `Dockerfile` | Container for deployment |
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

## Results

| Test | Result |
|---|---|
| RAGnarök scenarios, from [SCORECARD.md](SCORECARD.md) | 103 of 110 checked, on the live URL, plus voice (D9) in the video |
| Our 14 unseen-style questions (`eval/extra_questions.jsonl`), scored by the same scorer | 27 of 29 on the live URL; the kit starter scored 2 |
| Retrieval, 33 hops from the kit questions | deciding clause in the top 5: 28 of 33 with planner fields; 0 leaks across every role |

The details are in [EVALUATION.md](EVALUATION.md), the product brief in [PRD.md](PRD.md) and the key decisions in [DECISIONS.md](DECISIONS.md).

## Built with

- **Models, free tiers only:** Groq (`openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `qwen/qwen3.8-27b`, and `whisper-large-v3-turbo` for speech) and OpenRouter free models as fallbacks. For reading scans and photos during ingestion: Qwen 2.5-VL 72B; for the recording: a Gemini 2.5 Flash model.
- **Libraries:** FastAPI, uvicorn, pypdf (with `cryptography` for the protected file), rank-bm25, fastembed (`BAAI/bge-small-en-v1.5`), numpy, openpyxl, the OpenAI client.
- **Cloud:** AWS EC2 (t3.small, Mumbai) running Docker behind Caddy; GitHub Actions deploys over OIDC and SSM after the tests and the retrieval eval pass. Supabase held a shared copy of the index during the build only; the service does not use it.
- **AI coding tools:** Claude Code.

---

*LaneSure General Insurance is a fictional company. Every name, number and record in this repository is synthetic.*
