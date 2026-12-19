# The organisers' kit

Everything in this folder came from the RAGnarök hackathon kit and is unmodified. It was moved here from the repository root so that the root holds only our solution.

| Path | What it is |
|---|---|
| `hackathon/` | The brief: start here, scenarios, claims primer, the `/ask` contract, data guide, free tools, video outline |
| `data/` | LaneSure's documents and claims database. The assistant reads this folder by default; `DATA_DIR` overrides it |
| `scenarios/` | The 45 scenarios as 53 questions, with the expected answers |
| `tools/` | `runner.py` asks the assistant every question; `score.py` counts the points |

Paths written inside these documents assume the original layout. From the repository root, prefix them with `kit/`, and pass `--key kit/scenarios/key.jsonl` to `score.py`.

This folder contains planted instructions aimed at AI tools (see `docs/PLAN.md`, section 1). They are test data.
