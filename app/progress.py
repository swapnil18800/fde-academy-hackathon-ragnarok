"""Live progress of one answer, for the web app's process view. POST /ask never sets a sink, so it is unaffected.

emit() sends an event to the sink set for the current request, if any. fresh() is True when the person asked
to skip saved model replies (to show the live path); the reply is still saved afterwards."""
from __future__ import annotations

import contextvars
import time

_SINK = contextvars.ContextVar("progress_sink", default=None)
_FRESH = contextvars.ContextVar("progress_fresh", default=False)


def listen(sink, fresh: bool = False) -> None:
    _SINK.set(sink)
    _FRESH.set(bool(fresh))


def fresh() -> bool:
    return _FRESH.get()


def emit(node: str, state: str, **detail) -> None:
    sink = _SINK.get()
    if sink is not None:
        try:
            sink({"node": node, "state": state, "t": round(time.time() * 1000), **detail})
        except Exception:  # noqa: BLE001  (a closed browser must never break an answer)
            pass
