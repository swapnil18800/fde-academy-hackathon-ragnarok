"""One function to call a model. Tries each model in LLM_CHAIN in turn, asks for JSON, and saves every reply.

- Saved replies are keyed by the prompt alone, so a repeated question costs no call and gives the same answer,
  whichever model answered first. Free tiers here allow about 100 calls a day per model; without this the
  service would stop answering during a scoring run.
- A model that fails is skipped for a short while, so one rate-limited provider does not slow every question.
- LLM_MOCK=1 returns None at once: the pipeline then gives its no-model answer. Used in CI.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time

from app import config, observe, progress

_LOCK = threading.Lock()
_SKIP_UNTIL: dict[str, float] = {}
STATS = {"calls": 0, "cache_hits": 0, "failures": 0}


def chain() -> list[tuple[str, str, str]]:
    return [tuple(m.split("|")) for m in os.environ.get("LLM_CHAIN", "").split(",") if m.count("|") == 2]


def _cache_path(prompt: str):
    return config.CACHE_DIR / (hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:32] + ".json")


def parse_json(text: str) -> dict | None:
    if not text:
        return None
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    for candidate in (text, text[text.find("{"): text.rfind("}") + 1]):
        try:
            out = json.loads(candidate)
            if isinstance(out, dict):
                return out
        except (ValueError, TypeError):
            continue
    return None


def is_saved(prompt: str) -> bool:
    return _cache_path(prompt).exists()


def ask_json(prompt: str, trace: dict | None = None, stage: str = "compose", max_tokens: int = 1400,
             budget_s: float | None = None) -> dict | None:
    """Return the model's JSON reply, or None when no model answered."""
    path = _cache_path(prompt)
    if path.exists() and not progress.fresh():
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            STATS["cache_hits"] += 1
            if trace is not None:
                trace.setdefault("models", []).append({"stage": stage, "model": saved.get("model"), "ms": 0, "cached": True})
            progress.emit("model", "cached", stage=stage, model=saved.get("model"))
            observe.generation(stage, saved.get("model") or "?", prompt, saved["reply"], time.time(), "cached")
            return saved["reply"]
        except (ValueError, KeyError):
            pass
    if os.environ.get("LLM_MOCK"):
        return None
    deadline = time.time() + (budget_s or float(os.environ.get("LLM_BUDGET_S", "38")))
    while True:
        reply = _try_chain(prompt, path, trace, stage, max_tokens, deadline)
        if reply is not None or time.time() >= deadline:
            return reply
        soonest = min([t for t in _SKIP_UNTIL.values() if t > time.time()] or [time.time() + 3])
        if soonest > deadline:
            return None
        time.sleep(max(0.5, soonest - time.time()))


def _try_chain(prompt, path, trace, stage, max_tokens, deadline):
    from openai import OpenAI

    models = chain()
    if stage == "localise":  # writing an Indian language well needs the larger Gemini model first
        models = sorted(models, key=lambda m: 0 if ("gemini" in m[1] and "lite" not in m[1]) else 1)
    elif stage in ("plan", "insight", "classify"):  # the small rewrite call goes to the small models first, to save the large model's quota
        models = sorted(models, key=lambda m: 0 if ("lite" in m[1] or "20b" in m[1]) else 1 if "27b" in m[1] else 2)
    for base_url, model, key_env in models:
        key = os.environ.get(key_env, "")
        if (key_env != "NONE" and not key) or _SKIP_UNTIL.get(model, 0) > time.time():
            continue
        t0 = time.time()
        progress.emit("model", "try", stage=stage, model=model)
        try:
            # fast providers get a short leash so a stalled call moves on to the next model; never past the budget
            cap = float(os.environ.get("LLM_TIMEOUT", "25")) if "openrouter" in base_url else float(os.environ.get("LLM_FAST_TIMEOUT", "12"))
            client = OpenAI(base_url=base_url, api_key=key or "none", timeout=max(3.0, min(cap, deadline - time.time())),
                            max_retries=0)
            kwargs = dict(model=model, messages=[{"role": "user", "content": prompt}], max_tokens=max_tokens, temperature=0)
            if "gpt-oss" in model:
                kwargs["extra_body"] = {"reasoning_effort": "low"}
            elif "generativelanguage" in base_url:  # Gemini: thinking counts against the cap, so leave room
                kwargs["max_tokens"] = max(max_tokens, 4000)
            elif "openrouter" in base_url:  # reasoning models there spend the token budget thinking unless told not to
                kwargs["extra_body"] = {"reasoning": {"effort": "low", "exclude": True}}
                kwargs["max_tokens"] = max(max_tokens, 4000)  # the cap counts thinking too; a short reply still ends early
            out = None
            for attempt in (1, 2):
                try:
                    out = client.chat.completions.create(response_format={"type": "json_object"}, **kwargs)
                    break
                except Exception as e:  # noqa: BLE001
                    msg = str(e)
                    wait = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", msg)
                    per_day = "per day" in msg or "RPD" in msg or "per-day" in msg
                    if attempt == 1 and "429" in msg and not per_day and wait and not wait.group(1) \
                            and time.time() + float(wait.group(2)) + 1 < deadline:
                        time.sleep(float(wait.group(2)) + 0.5)  # a per-minute token limit: wait it out once
                        continue
                    if attempt == 1 and ("response_format" in msg or "json_validate" in msg):
                        out = client.chat.completions.create(**kwargs)  # no JSON mode, or the JSON check failed
                        break
                    raise
            reply = parse_json(out.choices[0].message.content or "")
            if reply is None:
                raise ValueError("reply was not JSON")
            STATS["calls"] += 1
            ms = round((time.time() - t0) * 1000)
            if trace is not None:
                trace.setdefault("models", []).append({"stage": stage, "model": model, "ms": ms})
            progress.emit("model", "ok", stage=stage, model=model, ms=ms)
            observe.generation(stage, model, prompt, reply, t0, "ok")
            with _LOCK:
                config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({"model": model, "reply": reply}, ensure_ascii=False), encoding="utf-8")
            return reply
        except Exception as e:  # noqa: BLE001
            STATS["failures"] += 1
            msg = str(e)
            limited = "429" in msg or "rate" in msg.lower()
            per_day = "per day" in msg or "RPD" in msg or "per-day" in msg
            wait = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", msg)
            secs = (int(wait.group(1) or 0) * 60 + float(wait.group(2))) if wait else 10
            _SKIP_UNTIL[model] = time.time() + (3600 if per_day else min(secs + 1, 120) if limited else 10)
            if trace is not None:
                trace.setdefault("models", []).append({"stage": stage, "model": model, "error": type(e).__name__ + (" 429" if limited else "")})
            why = "rate limit" if limited else "timed out" if "imeout" in type(e).__name__ else "no usable reply"
            progress.emit("model", "fail", stage=stage, model=model, ms=round((time.time() - t0) * 1000), why=why)
            observe.generation(stage, model, prompt, None, t0, "fail", f"{why}: {type(e).__name__} {str(e)[:160]}")
    return None
