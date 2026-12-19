"""What happened in each answer, for people watching the service: log lines, latency metrics and a Langfuse trace.

- Logs: one line per stage and per model attempt, and a summary line per answer, to stdout (`docker logs -f`)
  and to a ring buffer the staff Monitoring view streams live.
- Metrics: answer and model-call latency, in memory for the Monitoring view and as Prometheus text at /metrics.
- Langfuse: one trace per answer with a span per stage and a generation per model attempt, failed ones included.
  Sent from a background thread, so an answer never waits on it. Off when the keys are not set.

Nothing here changes an answer. A failure in observation is swallowed and logged."""
from __future__ import annotations

import base64
import collections
import contextvars
import json
import logging
import os
import threading
import time
import urllib.request
import uuid
from datetime import datetime, timezone

log = logging.getLogger("clausewise")
_RUN = contextvars.ContextVar("observe_run", default=None)
_CHANNEL = contextvars.ContextVar("observe_channel", default="api")

LINES: collections.deque = collections.deque(maxlen=1500)  # (seq, text, level) for the live log view
_SEQ = [0]
ANSWERS: collections.deque = collections.deque(maxlen=2000)  # (t, path, channel, ms, refused, not_found)
MODELS: collections.deque = collections.deque(maxlen=4000)   # (t, model, stage, outcome, ms)
_LOCK = threading.Lock()


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _line(text: str, level: str = "info") -> None:
    stamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    full = f"{stamp} {text}"
    with _LOCK:
        _SEQ[0] += 1
        LINES.append((_SEQ[0], full, level))
    (log.warning if level == "warn" else log.error if level == "error" else log.info)(full)


def lines_after(seq: int) -> list:
    return [x for x in list(LINES) if x[0] > seq]


def set_channel(name: str) -> None:
    _CHANNEL.set(name)


# ---------------- one answer ----------------

class Run:
    def __init__(self, question: str, user: dict, conversation_id):
        self.id = uuid.uuid4().hex[:12]
        self.trace_id = str(uuid.uuid4())
        self.t0 = time.time()
        self.last = self.t0
        self.question, self.user, self.conv = question, user, conversation_id
        self.channel = _CHANNEL.get()
        self.spans: list[dict] = []
        self.gens: list[dict] = []

    def tag(self) -> str:
        return f"{self.id} {self.channel:3} {self.user.get('id', '?')}/{self.user.get('role', '?')[:9]:9}"


def begin(question: str, user: dict, conversation_id) -> Run:
    run = Run(question, user, conversation_id)
    _RUN.set(run)
    _line(f"{run.tag()} ASK    \"{(question or '')[:140]}\"")
    return run


def current() -> Run | None:
    return _RUN.get()


def trace_url(run: Run) -> str | None:
    pid = _LF.get("project_id")
    return f"{_LF['base']}/project/{pid}/traces/{run.trace_id}" if pid and _LF.get("base") else None


def event(node: str, state: str, detail: dict) -> None:
    """A stage reported through app.progress.emit."""
    run = _RUN.get()
    if run is None or node in ("model", "result", "start"):
        return
    now = time.time()
    keep = {k: v for k, v in detail.items() if k not in ("t",)}
    run.spans.append({"name": f"{node}:{state}" if state not in ("done",) else node, "start": run.last, "end": now, "detail": keep})
    run.last = now
    bits = " ".join(f"{k}={_short(v)}" for k, v in keep.items() if v not in (None, [], ""))
    _line(f"{run.tag()} {node:6} {state:5} {bits}".rstrip())


def _short(v) -> str:
    if isinstance(v, list):
        return "[" + ", ".join(str(x) for x in v[:4]) + (f", +{len(v) - 4}" if len(v) > 4 else "") + "]"
    s = str(v)
    return s if len(s) < 90 else s[:87] + "..."


def generation(stage: str, model: str, prompt: str, reply, start: float, outcome: str, why: str | None = None) -> None:
    """One model attempt: outcome is ok, cached or fail."""
    now = time.time()
    ms = round((now - start) * 1000)
    MODELS.append((now, model, stage, outcome, ms))
    _gf_record("model", ms / 1000, {"model": model, "stage": stage, "outcome": outcome})
    run = _RUN.get()
    if run is not None:
        run.gens.append({"stage": stage, "model": model, "prompt": prompt, "reply": reply, "start": start, "end": now,
                         "outcome": outcome, "why": why})
        run.last = now
    level = "warn" if outcome == "fail" else "info"
    who = run.tag() if run else "-"
    _line(f"{who} model  {stage:7} {model.split('/')[-1]} {outcome.upper()}{' (' + why + ')' if why else ''} {ms} ms", level)


def end(run: Run, result: dict | None, error: str | None = None) -> None:
    now = time.time()
    ms = round((now - run.t0) * 1000)
    t = (result or {}).get("trace") or {}
    path = t.get("path") or ("error" if error else "?")
    refused = bool((result or {}).get("refused"))
    value = (result or {}).get("value")
    ANSWERS.append((now, path, run.channel, ms, refused, value == "not_found"))
    _gf_record("answer", ms / 1000, {"path": path, "channel": run.channel, "refused": str(refused).lower(),
                                     "not_found": str(value == "not_found").lower()})
    fails = sum(1 for g in run.gens if g["outcome"] == "fail")
    level = "error" if error else "warn" if ms > 45000 or (fails and not refused and value in (None, "not_found")) else "info"
    _line(f"{run.tag()} DONE   path={path} {ms / 1000:.1f}s refused={refused} value={_short(value)} "
          f"sources={len((result or {}).get('sources') or [])} model_calls={len(run.gens)} failed={fails}"
          + (f" ERROR {error}" if error else ""), level)
    if _LF.get("on"):
        try:
            _langfuse_send(run, result, error, now)
        except Exception as e:  # noqa: BLE001
            _LF["errors"] = _LF.get("errors", 0) + 1
            _line(f"langfuse: could not record the trace ({type(e).__name__}: {str(e)[:80]})", "warn")
    _RUN.set(None)


# ---------------- metrics ----------------

def _pct(xs, p):
    if not xs:
        return None
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))]


def summary(window_s: float = 3600) -> dict:
    since = time.time() - window_s
    ans = [a for a in list(ANSWERS) if a[0] >= since]
    mods = [m for m in list(MODELS) if m[0] >= since]
    by_path = {}
    for a in ans:
        by_path.setdefault(a[1], []).append(a)
    by_model = {}
    for m in mods:
        by_model.setdefault(m[1], []).append(m)
    return {
        "window_s": window_s,
        "answers": len(ans),
        "p50_ms": _pct([a[3] for a in ans], 50), "p95_ms": _pct([a[3] for a in ans], 95),
        "declined": sum(a[4] for a in ans), "not_found": sum(a[5] for a in ans),
        "by_path": [{"path": k, "n": len(v), "p50_ms": _pct([a[3] for a in v], 50), "p95_ms": _pct([a[3] for a in v], 95)}
                    for k, v in sorted(by_path.items(), key=lambda kv: -len(kv[1]))],
        "by_model": [{"model": k, "calls": len(v), "ok": sum(1 for m in v if m[3] == "ok"), "cached": sum(1 for m in v if m[3] == "cached"),
                      "failed": sum(1 for m in v if m[3] == "fail"), "p50_ms": _pct([m[4] for m in v if m[3] == "ok"], 50),
                      "p95_ms": _pct([m[4] for m in v if m[3] == "ok"], 95)}
                     for k, v in sorted(by_model.items(), key=lambda kv: -len(kv[1]))],
        "series": [[round(a[0] * 1000), a[3], a[1], a[2]] for a in ans[-400:]],
        "model_series": [[round(m[0] * 1000), m[1], m[2], m[3], m[4]] for m in mods[-600:]],
        "langfuse": {"on": bool(_LF.get("on")), "project_url": (f"{_LF['base']}/project/{_LF['project_id']}/traces" if _LF.get("project_id") else None),
                     "sent": _LF.get("sent", 0), "errors": _LF.get("errors", 0)},
        "grafana": {"on": bool(_GF.get("on")), "errors": _GF.get("errors", 0)},
    }


_BUCKETS = (0.1, 0.25, 0.5, 1, 2.5, 5, 10, 20, 30, 45, 60, 90)


def prometheus_text() -> str:
    """Prometheus exposition format, built from the same in-memory samples (no extra dependency)."""
    out = ["# HELP clausewise_answer_seconds Time to answer one question.", "# TYPE clausewise_answer_seconds histogram"]

    def hist(name, groups, label_names):
        lines = []
        for labels, values in groups.items():
            lab = ",".join(f'{n}="{v}"' for n, v in zip(label_names, labels))
            for b in _BUCKETS:
                lines.append(f'{name}_bucket{{{lab},le="{b}"}} {sum(1 for x in values if x <= b)}')
            lines.append(f'{name}_bucket{{{lab},le="+Inf"}} {len(values)}')
            lines.append(f"{name}_sum{{{lab}}} {sum(values):.3f}")
            lines.append(f"{name}_count{{{lab}}} {len(values)}")
        return lines
    groups = {}
    for a in list(ANSWERS):
        groups.setdefault((a[1], a[2]), []).append(a[3] / 1000)
    out += hist("clausewise_answer_seconds", groups, ("path", "channel"))
    out += ["# HELP clausewise_model_call_seconds One model attempt, by outcome.", "# TYPE clausewise_model_call_seconds histogram"]
    groups = {}
    for m in list(MODELS):
        groups.setdefault((m[1], m[2], m[3]), []).append(m[4] / 1000)
    out += hist("clausewise_model_call_seconds", groups, ("model", "stage", "outcome"))
    out += ["# HELP clausewise_langfuse_batches_total Answers traced to Langfuse.", "# TYPE clausewise_langfuse_batches_total counter",
            f'clausewise_langfuse_batches_total{{result="sent"}} {_LF.get("sent", 0)}',
            f'clausewise_langfuse_batches_total{{result="error"}} {_LF.get("errors", 0)}']
    return "\n".join(out) + "\n"


# ---------------- Grafana Cloud (Prometheus over OTLP) ----------------

_GF: dict = {}


def _gf_record(kind: str, seconds: float, attrs: dict) -> None:
    """Push one sample to Grafana Cloud; does nothing when it is not configured."""
    if not _GF.get("on"):
        return
    try:
        _GF[kind + "_hist"].record(seconds, attrs)
        _GF[kind + "_count"].add(1, attrs)
    except Exception:  # noqa: BLE001  metrics must never break an answer
        _GF["errors"] = _GF.get("errors", 0) + 1


def _grafana_start() -> None:
    base = os.environ.get("GRAFANA_OTLP_ENDPOINT", "").strip('"').rstrip("/")
    inst, token = os.environ.get("GRAFANA_INSTANCE_ID", "").strip('"'), os.environ.get("GRAFANA_OTLP_TOKEN", "").strip('"')
    if not (base and inst and token) or os.environ.get("LLM_MOCK") or _GF.get("on"):
        _line("grafana: metrics push off" + (" (no keys)" if not (base and inst and token) else ""))
        return
    try:
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
        from opentelemetry.sdk.metrics.view import ExplicitBucketHistogramAggregation, View
        from opentelemetry.sdk.resources import Resource
    except ImportError:
        _line("grafana: metrics push off (opentelemetry-sdk not installed)", "warn")
        return
    auth = base64.b64encode(f"{inst}:{token}".encode()).decode()
    exporter = OTLPMetricExporter(endpoint=base + "/v1/metrics", headers={"Authorization": "Basic " + auth}, timeout=20)
    reader = PeriodicExportingMetricReader(exporter, export_interval_millis=15000)
    buckets = View(instrument_type=None, instrument_name="clausewise_*_seconds",
                   aggregation=ExplicitBucketHistogramAggregation(list(_BUCKETS)))
    provider = MeterProvider(resource=Resource.create({"service.name": "clausewise", "deployment.environment": os.environ.get("SITE_HOST", "local")}),
                             metric_readers=[reader], views=[buckets])
    meter = provider.get_meter("clausewise")
    _GF.update(on=True, provider=provider,
               answer_hist=meter.create_histogram("clausewise_answer_seconds", unit="s", description="Time to answer one question"),
               answer_count=meter.create_counter("clausewise_answers", description="Answers given"),
               model_hist=meter.create_histogram("clausewise_model_call_seconds", unit="s", description="One model attempt"),
               model_count=meter.create_counter("clausewise_model_calls", description="Model attempts"))
    _line(f"grafana: metrics push on, every 15 s to {base}")


# ---------------- Langfuse ----------------

_LF: dict = {}


def _clip(x, n=12000):
    if x is None:
        return None
    s = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + f"... [{len(s) - n} more characters]"


def _langfuse_send(run: Run, result, error, now) -> None:
    """One answer as OpenTelemetry spans, in Langfuse's attribute names: a root span for the trace, a span per
    stage and a generation per model attempt. The SDK's batch processor exports them on its own thread."""
    tracer = _LF["tracer"]
    r = result or {}
    t = r.get("trace") or {}
    ns = lambda x: int(x * 1e9)  # noqa: E731
    attrs = {"langfuse.trace.name": f"answer · {t.get('path') or 'error'}", "langfuse.user.id": run.user.get("id") or "",
             "langfuse.trace.input": json.dumps({"question": run.question, "role": run.user.get("role")}, ensure_ascii=False),
             "langfuse.trace.output": json.dumps({k: r.get(k) for k in ("answer", "value", "sources", "refused")} if result else {"error": error}, ensure_ascii=False),
             "langfuse.trace.tags": [run.channel, t.get("path") or "error", run.user.get("role") or "?"] + (["declined"] if r.get("refused") else [])}
    if run.conv:
        attrs["langfuse.session.id"] = run.conv
    for k in ("plan", "retrieved", "linked", "picked", "translated", "fallback", "why"):
        if t.get(k):
            attrs[f"langfuse.trace.metadata.{k}"] = _clip(t.get(k), 4000)
    q_in = json.dumps({"question": run.question, "user": run.user.get("id"), "role": run.user.get("role")}, ensure_ascii=False)
    a_out = attrs["langfuse.trace.output"]
    attrs.update({"langfuse.observation.input": q_in, "langfuse.observation.output": a_out})
    root = tracer.start_span("answer", start_time=ns(run.t0), attributes=attrs)
    run.trace_id = format(root.get_span_context().trace_id, "032x")
    # One trace per answer; its stages and model calls are also summarised as metadata on the root.
    stages: dict[str, dict] = {}
    for sp in run.spans:
        node, _, state = sp["name"].partition(":")
        st = stages.setdefault(node, {"start": sp["start"], "end": sp["end"], "detail": {}})
        st["end"] = max(st["end"], sp["end"])
        st["detail"].update({k: v for k, v in sp["detail"].items() if v not in (None, "", [])})
    steps = [{"stage": k, "ms": round((v["end"] - v["start"]) * 1000), **{x: _clip(y, 300) for x, y in v["detail"].items()}} for k, v in stages.items()]
    calls = [{"stage": g["stage"], "model": g["model"], "outcome": g["outcome"], "ms": round((g["end"] - g["start"]) * 1000),
              **({"why": g["why"]} if g["why"] else {})} for g in run.gens]
    root.set_attribute("langfuse.observation.metadata.steps", json.dumps(steps, ensure_ascii=False, default=str)[:12000])
    root.set_attribute("langfuse.observation.metadata.model_calls", json.dumps(calls, ensure_ascii=False)[:6000])
    root.set_attribute("langfuse.trace.metadata.steps", " → ".join(f"{x['stage']} {x['ms']} ms" for x in steps)[:2000])
    root.set_attribute("langfuse.trace.metadata.model_calls", "; ".join(f"{c['stage']}: {c['model']} {c['outcome']} {c['ms']} ms" for c in calls)[:2000])
    used = [c["model"] for c in calls if c["outcome"] in ("ok", "cached")]
    if used:
        root.set_attribute("langfuse.observation.model.name", used[-1])
    # Inside the one trace: a step per stage of the graph, in order, each with what it received and what it
    # produced; each model attempt sits under the step that made it.
    from opentelemetry import trace as ot
    rctx = ot.set_span_in_context(root)
    prev = json.loads(q_in)
    open_steps = {}
    for i, (k, v) in enumerate(stages.items(), 1):
        out = {x: y for x, y in v["detail"].items()} or {"done": True}
        sp = tracer.start_span(f"{i}. {k}", context=rctx, start_time=ns(v["start"]), attributes={
            "langfuse.observation.type": "span",
            "langfuse.observation.input": json.dumps(prev, ensure_ascii=False, default=str)[:8000],
            "langfuse.observation.output": json.dumps(out, ensure_ascii=False, default=str)[:8000]})
        open_steps[k] = (sp, v)
        prev = out
    gen_parent = {"plan": "search", "classify": "guard"}  # the rewrite call runs inside the search step
    for g in run.gens:
        host = open_steps.get(g["stage"]) or open_steps.get(gen_parent.get(g["stage"], ""))
        gctx = ot.set_span_in_context(host[0]) if host else rctx
        a = {"langfuse.observation.type": "generation", "gen_ai.request.model": g["model"], "langfuse.observation.model.name": g["model"],
             "langfuse.observation.input": _clip(g["prompt"], 12000) or "(no prompt)",
             "langfuse.observation.output": _clip(g["reply"], 4000) or ("(no reply: " + (g["why"] or g["outcome"]) + ")"),
             "langfuse.observation.level": "WARNING" if g["outcome"] == "fail" else "DEFAULT",
             "langfuse.observation.metadata.outcome": g["outcome"]}
        if g["why"] or g["outcome"] == "cached":
            a["langfuse.observation.status_message"] = g["why"] or "saved reply reused"
        x = tracer.start_span(f"model · {g['stage']}", context=gctx, start_time=ns(g["start"]), attributes=a)
        x.end(end_time=ns(max(g["end"], g["start"])))
    for sp, v in open_steps.values():
        sp.end(end_time=ns(max(v["end"], v["start"])))
    root.end(end_time=ns(now))
    _LF["sent"] = _LF.get("sent", 0) + 1


def _project_lookup():
    auth = base64.b64encode(f"{_LF['pk']}:{_LF['sk']}".encode()).decode()
    try:
        req = urllib.request.Request(_LF["base"] + "/api/public/projects", headers={"Authorization": "Basic " + auth})
        _LF["project_id"] = (json.load(urllib.request.urlopen(req, timeout=15)).get("data") or [{}])[0].get("id")
    except Exception as e:  # noqa: BLE001
        _line(f"langfuse: project lookup failed ({type(e).__name__})", "warn")


def start() -> None:
    """Called once at start-up: logging format, the Grafana metrics push and the Langfuse sender, each if keys are set."""
    if not log.handlers:
        h = logging.StreamHandler()
        h.setFormatter(logging.Formatter("%(message)s"))
        log.addHandler(h)
        log.setLevel(logging.INFO)
        log.propagate = False
    try:
        _grafana_start()
    except Exception as e:  # noqa: BLE001
        _line(f"grafana: metrics push off ({type(e).__name__}: {str(e)[:80]})", "warn")
    pk, sk = os.environ.get("LANGFUSE_PUBLIC_KEY", "").strip('"'), os.environ.get("LANGFUSE_SECRET_KEY", "").strip('"')
    base = (os.environ.get("LANGFUSE_BASE_URL") or os.environ.get("LANGFUSE_HOST") or "").strip('"').rstrip("/")
    if pk and sk and base and not os.environ.get("LLM_MOCK") and not _LF.get("on"):
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import BatchSpanProcessor
        except ImportError:
            _line("langfuse: tracing off (opentelemetry-sdk not installed)", "warn")
            return
        auth = base64.b64encode(f"{pk}:{sk}".encode()).decode()
        provider = TracerProvider(resource=Resource.create({"service.name": "clausewise"}))
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=base + "/api/public/otel/v1/traces",
                                                                        headers={"Authorization": "Basic " + auth}, timeout=20)))
        _LF.update(on=True, pk=pk, sk=sk, base=base, provider=provider, tracer=provider.get_tracer("clausewise"))
        threading.Thread(target=_project_lookup, daemon=True, name="langfuse-project").start()
        _line(f"langfuse: tracing on, OpenTelemetry to {base}")
    else:
        _line("langfuse: tracing off (no keys)" if not (pk and sk) else "langfuse: tracing off")
