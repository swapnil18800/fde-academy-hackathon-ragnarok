"""LaneSure claims assistant: POST /ask, as in kit/hackathon/API.md, plus a small web page with voice.

Run (from the repository folder):
       pip install -r app/requirements.txt
       cp app/.env.example app/.env        then paste a free key into app/.env
       python app/app.py                   then open http://localhost:8000
Test:  bash eval/run.sh http://127.0.0.1:8000/ask
The pipeline is app/pipeline.py; the plan and the numbers behind it are in PLAN_ACCURACY.md.
"""
import csv
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from app import config, pipeline  # noqa: E402  (config reads app/.env first)

app = FastAPI(title="LaneSure claims assistant")
WEB = config.ROOT / "app" / "web"
RESULTS = config.ROOT / "eval" / "results"
MAX_AUDIO = 8 * 1024 * 1024  # about four minutes of compressed speech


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


@app.post("/transcribe")
async def transcribe(request: Request):
    """Speech to text for the voice button (scenario D9): Groq's Whisper on the free plan. The audio is not stored."""
    audio = await request.body()
    if not audio or len(audio) > MAX_AUDIO:
        return JSONResponse({"error": "no audio, or longer than about four minutes"}, status_code=400)
    key = os.environ.get("GROQ_API_KEY", "")
    if not key:
        return JSONResponse({"error": "speech to text is not configured"}, status_code=503)
    kind = (request.headers.get("content-type") or "audio/webm").split(";")[0]
    ext = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "mp4", "audio/mpeg": "mp3", "audio/wav": "wav"}.get(kind, "webm")
    try:
        from openai import OpenAI
        client = OpenAI(base_url="https://api.groq.com/openai/v1", api_key=key, timeout=30, max_retries=1)
        out = client.audio.transcriptions.create(model=os.environ.get("STT_MODEL", "whisper-large-v3-turbo"),
                                                 file=(f"question.{ext}", audio, kind), temperature=0)
        return {"text": (out.text or "").strip()}
    except Exception as e:  # noqa: BLE001
        print(f"transcribe failed: {type(e).__name__}")
        return JSONResponse({"error": "speech to text failed; type the question instead"}, status_code=502)


@app.get("/examples")
def examples():
    """Sample people and questions for the demo page, read from the kit's scenario list."""
    out = []
    p = config.ROOT / "kit" / "scenarios" / "questions.jsonl"
    if p.exists():
        for line in open(p, encoding="utf-8"):
            if line.strip():
                q = json.loads(line)
                out.append({"id": q["id"], "question": q["question"], "user": q.get("user", {}),
                            "conversation_id": q.get("conversation_id")})
    return out


@app.get("/evals")
def evals():
    """Saved eval reports for the page: run history, the latest end-to-end summaries and retrieval recall.
    Raw replies are never served (they can quote customer records)."""
    out = {"history": [], "e2e": {}, "retrieval": None}
    h = RESULTS / "history.csv"
    if h.exists():
        out["history"] = list(csv.DictReader(open(h, encoding="utf-8")))
    for name in ("kit", "extra"):
        p = RESULTS / f"e2e_{name}_latest.json"
        if p.exists():
            r = json.loads(p.read_text(encoding="utf-8"))
            out["e2e"][name] = {k: r.get(k) for k in ("when", "label", "points", "points_possible", "questions_passed",
                                                      "by_level", "questions_by_path", "fail_reasons", "checks",
                                                      "source_precision", "latency_ms", "failed")}
    p = RESULTS / "retrieval_latest.json"
    if p.exists():
        out["retrieval"] = json.loads(p.read_text(encoding="utf-8"))
    return out


@app.get("/health")
def health():
    from app import llm
    return {"ok": True, "today": str(config.TODAY), "model_calls": llm.STATS}


@app.get("/")
def page():
    return FileResponse(WEB / "index.html")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
