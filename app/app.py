"""LaneSure claims assistant: POST /ask, as in kit/hackathon/API.md.

Run (from the repository folder):
       pip install -r app/requirements.txt
       cp app/.env.example app/.env        then paste a free key into app/.env
       python app/app.py
Test:  bash eval/run.sh http://127.0.0.1:8000/ask
The pipeline is app/pipeline.py; the plan and the numbers behind it are in PLAN_ACCURACY.md.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from fastapi import FastAPI  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from app import config, pipeline  # noqa: E402,F401  (config reads app/.env first)

app = FastAPI(title="LaneSure claims assistant")


class User(BaseModel):
    id: str = ""
    role: str = "customer"


class Ask(BaseModel):
    question: str
    user: User = User()
    conversation_id: str | None = None
    debug: bool = False


@app.on_event("startup")
def _warm():
    pipeline.warm()


@app.post("/ask")
def ask(req: Ask):
    try:
        return pipeline.answer(req.question, req.user.model_dump(), req.conversation_id, req.debug)
    except Exception as e:  # noqa: BLE001  the contract holds even when something breaks
        print(f"ask failed: {type(e).__name__}: {e}")
        return {"answer": "Something went wrong while answering. Please try again.", "value": None, "sources": [], "refused": False}


@app.get("/health")
def health():
    from app import llm
    return {"ok": True, "today": str(config.TODAY), "model_calls": llm.STATS}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
