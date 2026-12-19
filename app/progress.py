"""Live progress of one answer, for the web app's process view. POST /ask never sets a sink, so it is unaffected.

emit() sends an event to the sink set for the current request, if any. fresh() is True when the person asked
to skip saved model replies (to show the live path); the reply is still saved afterwards."""
from __future__ import annotations

import contextvars
import time

_SINK = contextvars.ContextVar("progress_sink", default=None)
_FRESH = contextvars.ContextVar("progress_fresh", default=False)
_HISTORY = contextvars.ContextVar("progress_history", default=None)
_WEB = contextvars.ContextVar("progress_web", default=False)
_LANG = contextvars.ContextVar("progress_lang", default=None)


def listen(sink, fresh: bool = False, history: list | None = None, lang: str | None = None) -> None:
    _LANG.set(lang or None)
    _SINK.set(sink)
    _FRESH.set(bool(fresh))
    _HISTORY.set(history or None)
    _WEB.set(True)


def web() -> bool:
    """True inside the web app, where answers also carry the model's reasoning and next questions."""
    return _WEB.get()


def lang() -> str | None:
    """The language the person chose at sign-in (web app only): a code such as kn, or auto."""
    return _LANG.get()


def history() -> list | None:
    """Earlier turns of this web conversation, for the composer. POST /ask never sets it."""
    return _HISTORY.get()


def fresh() -> bool:
    return _FRESH.get()


def emit(node: str, state: str, **detail) -> None:
    try:
        from app import observe
        observe.event(node, state, detail)
    except Exception:  # noqa: BLE001
        pass
    sink = _SINK.get()
    if sink is not None:
        try:
            sink({"node": node, "state": state, "t": round(time.time() * 1000), **detail})
        except Exception:  # noqa: BLE001  (a closed browser must never break an answer)
            pass
