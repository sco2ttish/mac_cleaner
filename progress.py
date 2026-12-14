"""Cross-cutting scan progress state, polled by the dashboard."""

from __future__ import annotations

import threading

_lock = threading.Lock()
_state = {"phase": "", "running": False}


def set_phase(phase: str) -> None:
    with _lock:
        _state["phase"] = phase
        _state["running"] = True


def done() -> None:
    with _lock:
        _state["phase"] = "Done"
        _state["running"] = False


def get() -> dict:
    with _lock:
        return dict(_state)
