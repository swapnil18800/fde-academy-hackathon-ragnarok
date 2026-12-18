# [Your project name]

**Built at FDE Academy Hackathon RAGnarök** · FDE Academy Founding Summit, Goa · 18 to 19 December 2026 · Hiring partner: Algoleap

> **Status: build in progress.** The design, contracts and open tasks are in [PLAN.md](PLAN.md). Lines in square brackets are still to be filled in.

[One sentence: what your assistant does, and for whom.]

| | |
|---|---|
| Live assistant | https://13-233-31-18.sslip.io/ask, and https://13-233-31-18.sslip.io/docs to try it |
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
| `app/` | The assistant. Currently the kit's starter; the build replaces it |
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

Check it against the scenarios, from the repository folder:

```bash
python kit/tools/runner.py --url http://127.0.0.1:8000/ask --questions kit/scenarios/questions.jsonl --out answers.jsonl
python kit/tools/score.py --key kit/scenarios/key.jsonl --scorecard SCORECARD.md
```

[Change these lines if your start command is different. The judges run exactly what is written here.]

## Results

| Test | Result |
|---|---|
| RAGnarök scenarios, from [SCORECARD.md](SCORECARD.md) | [points] of 110 checked, plus voice |
| Your own tests in `eval/` | [result] |

The details are in [EVALUATION.md](EVALUATION.md), the product brief in [PRD.md](PRD.md) and the key decisions in [DECISIONS.md](DECISIONS.md).

## Built with

[Models, libraries, the cloud you deployed on, and the AI coding tools you used.]

---

*LaneSure General Insurance is a fictional company. Every name, number and record in this repository is synthetic.*
