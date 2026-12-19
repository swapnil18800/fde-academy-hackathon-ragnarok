"""Clausewise, a claims desk assistant for LaneSure: POST /ask as in kit/hackathon/API.md, plus a web app with voice.

Run (from the repository folder):
       pip install -r app/requirements.txt
       cp app/.env.example app/.env        then paste a free key into app/.env
       python app/app.py                   then open http://localhost:8000
Test:  bash eval/run.sh http://127.0.0.1:8000/ask
The pipeline is app/pipeline.py; the plan and the numbers behind it are in docs/PLAN_ACCURACY.md.
"""
import csv
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from app import config, observe, pipeline  # noqa: E402  (config reads app/.env first)

app = FastAPI(title="Clausewise: claims desk assistant for LaneSure")


def _include_web_api():
    from app.web_api import router
    app.include_router(router)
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
    observe.start()
    pipeline.warm()


@app.get("/metrics", response_class=PlainTextResponse)
def metrics():
    """Answer and model-call latency in Prometheus format, for a Prometheus or Grafana Cloud scraper."""
    return observe.prometheus_text()


@app.post("/ask")
def ask(req: Ask):
    try:
        observe.set_channel("api")
        return pipeline.answer(req.question, req.user.model_dump(), req.conversation_id, req.debug)
    except Exception as e:  # noqa: BLE001  the contract holds even when something breaks
        print(f"ask failed: {type(e).__name__}: {e}")
        return {"answer": "Something went wrong while answering. Please try again.", "value": None, "sources": [], "refused": False}


WHISPER_LANGS = {"en", "hi", "mr", "kn", "ta", "te", "ml", "bn", "gu", "pa"}


async def transcribe(request: Request):
    """Speech to text for voice mode (scenario D9), called by /api/transcribe after sign-in: Groq's Whisper on the
    free plan. The audio is not stored."""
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
        # The language chosen at sign-in, when Whisper knows it; Odia, Hinglish and "auto" are left to detection.
        lang = request.query_params.get("lang", "")
        hint = {"language": lang} if lang in WHISPER_LANGS else {}
        out = client.audio.transcriptions.create(model=os.environ.get("STT_MODEL", "whisper-large-v3-turbo"),
                                                 file=(f"question.{ext}", audio, kind), temperature=0, **hint)
        return {"text": (out.text or "").strip()}
    except Exception as e:  # noqa: BLE001
        print(f"transcribe failed: {type(e).__name__}")
        return JSONResponse({"error": "speech to text failed; type the question instead"}, status_code=502)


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


_include_web_api()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
