# [Project name]: a claims desk assistant for LaneSure

**Built at FDE Academy Hackathon RAGnarök** · FDE Academy Founding Summit, Goa · 18 to 19 December 2026 · Hiring partner: Algoleap

> **Status, 05:10 IST:** live, 103 of 110 checked points on the live URL ([SCORECARD.md](SCORECARD.md)). Lines in square brackets are still to be filled in.

Answers LaneSure's customers and claims staff from the policy documents and the claims database, names the clause that decides every answer, works out payable amounts from the wording, and declines what it must.

| | |
|---|---|
| Live assistant | https://13-233-31-18.sslip.io (web page with voice), API at https://13-233-31-18.sslip.io/ask |
| Video walkthrough | [link, 8 to 10 minutes, see kit/hackathon/VIDEO.md] |
| Team | [name and GitHub handle for each person] |

## What it does

- [The three things you are proudest of, each with one question it answers well]

## How it works

```mermaid
flowchart LR
    A["Your assistant<br/>POST /ask"]
    C([Customer]) --> A
    E([Claims executive]) --> A
    M([Claims manager]) --> A
    A --> D[("LaneSure documents")]
    A --> B[("Claims database<br/>read-only")]
    A --> L["Free AI model"]
```

[Redraw this diagram to show your own design: how you search the documents, query the database, check who may see what, and work out amounts.]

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
| Retrieval, 33 hops from the kit questions | deciding clause in the top 5: 28 of 33 with planner fields; 0 leaks across every role |

The details are in [EVALUATION.md](EVALUATION.md), the product brief in [PRD.md](PRD.md) and the key decisions in [DECISIONS.md](DECISIONS.md).

## Built with

[Models, libraries, the cloud you deployed on, and the AI coding tools you used.]

---

*LaneSure General Insurance is a fictional company. Every name, number and record in this repository is synthetic.*
