"""Paper bridge status surface — the minimum truthful API for the join.

One read-only endpoint, ``GET /api/paper-bridge/status``, exposing the
joined chain's actual state (see ``paper_bridge.PaperBridge.status``):
pipeline journal counts and latest qualified signal, per-strategy last
outcomes, Analyst state with the verbatim provider label, paper
positions and simulated order/fill history, risk state (paused, profile,
the gate's validated approval state), and connectivity stated plainly
as NOT_CONNECTED.

The bridge instance is a process-wide singleton created lazily on first
use: constructing a PaperBridge binds the Stage 2 engine's operator
state for its session, so it must happen exactly once per process —
never per request. Scope: this surface serves the LOCAL integrated
system (the bridge's own deployment shape); it reads the bridge's
durable journal and the pipeline's signal store, and it mutates nothing.

Gate 2A (founder decision, November 25, 2026 — evidence standard only):
this singleton is THE product construction seam, so it is constructed
with the adopted Gate 2A values (``pb.GATE2A_STALENESS_THRESHOLD_SECONDS``
and ``pb.GATE2A_RECOVERY_WINDOW_SECONDS``, 900 s each). Bridges
constructed anywhere else (tests, the controlled-testing harness) do
not pass through here and keep the constructor's UNSET defaults, as
protocol v1.2 pins.

The endpoint is a plain ``def`` (FastAPI runs it in a threadpool): the
bridge's engine calls use ``asyncio.run``, which requires a thread
without a running event loop.
"""

from __future__ import annotations

import threading
from typing import Any, Dict, Optional

from fastapi import APIRouter

import paper_bridge as pb
from signal_pipeline import default_store_path

_bridge: Optional[pb.PaperBridge] = None
_lock = threading.Lock()


def get_bridge() -> pb.PaperBridge:
    """The process-wide bridge singleton (created once, lazily).

    Constructed with the Gate 2A values adopted by founder decision
    on November 25, 2026 (900 s each — see the module docstring);
    this is the single seam where the adoption takes effect."""
    global _bridge
    if _bridge is None:
        with _lock:
            if _bridge is None:
                _bridge = pb.PaperBridge(
                    signal_store_path=default_store_path(),
                    staleness_threshold_seconds=(
                        pb.GATE2A_STALENESS_THRESHOLD_SECONDS),
                    recovery_window_seconds=(
                        pb.GATE2A_RECOVERY_WINDOW_SECONDS))
    return _bridge


def build_paper_bridge_router() -> APIRouter:
    router = APIRouter(prefix="/paper-bridge", tags=["operator"])

    @router.get("/status")
    def paper_bridge_status() -> Dict[str, Any]:
        """Joined paper-chain status. Read-only; every value is read
        from the actual journals and engine state at call time."""
        return get_bridge().status()

    return router
