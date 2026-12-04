"""Stage 1 shadow mode — host-facing API surface.

The host agent's only door into the engine (Stage 0 design §2.1,
hop [6]: the host polls outbound over HTTPS; nothing is pushed).
Every endpoint is guarded by the operator write key
(``require_write_key``, injected from server.py — the ati/proof
router pattern): no key configured on the server → 503, wrong key →
401. The surface fails closed in exactly the operator surface's way.

Endpoints (all under ``/api`` via the server router):

* ``GET  /shadow/status`` — flag state, intent counts, limits.
* ``GET  /shadow/session-limits`` — the founder-decided limits the
  host syncs at arm time (design §3.4).
* ``GET  /shadow/intents`` — pending (unexpired, unconsumed) intents.
* ``POST /shadow/intents/{id}/consume`` — single-use consumption.
* ``POST /shadow/reports`` — host/AddOn outcome ingest.
* ``GET  /shadow/journal`` — the shadow event stream (kept strictly
  separate from the paper journal; see :mod:`shadow_mode`).

With ``SHADOW_MODE_ENABLED`` off (the default), the read endpoints
report the disabled state and every mutating endpoint answers 409 —
the surface exists so its state is observable, and it can do nothing.
"""

from __future__ import annotations

import threading
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

import paper_bridge_api
import shadow_mode as sm

_store: Optional[sm.ShadowStore] = None
_lock = threading.Lock()


def get_store() -> sm.ShadowStore:
    """The process-wide shadow store (created once, lazily). Its DB
    sits beside the paper bridge DB — a different file, always."""
    global _store
    if _store is None:
        with _lock:
            if _store is None:
                bridge = paper_bridge_api.get_bridge()
                _store = sm.ShadowStore(
                    sm.default_shadow_db_path(bridge.db_path))
    return _store


class ConsumeRequest(BaseModel):
    host_id: str


class ReportRequest(BaseModel):
    kind: str
    intent_id: Optional[str] = None
    host_id: Optional[str] = None
    ts: Optional[str] = None
    signal_id: Optional[str] = None
    detail: Optional[Dict[str, Any]] = None


def _require_enabled() -> None:
    if not sm.shadow_enabled():
        raise HTTPException(status_code=409,
                            detail="SHADOW_MODE_DISABLED")


def build_shadow_router(require_write_key) -> APIRouter:
    router = APIRouter(prefix="/shadow", tags=["operator"])
    guard = [Depends(require_write_key)]

    @router.get("/status", dependencies=guard)
    def shadow_status() -> Dict[str, Any]:
        enabled = sm.shadow_enabled()
        return {
            "surface": "shadow_mode",
            "environment": "SHADOW",
            "data_label": "SHADOW",
            "enabled": enabled,
            "target_account": sm.TARGET_ACCOUNT,
            "intent_counts": get_store().counts() if enabled else {},
            "limits": sm.session_limits(),
        }

    @router.get("/session-limits", dependencies=guard)
    def shadow_session_limits() -> Dict[str, Any]:
        return {"surface": "shadow_session_limits",
                "limits": sm.session_limits()}

    @router.get("/intents", dependencies=guard)
    def shadow_intents() -> Dict[str, Any]:
        _require_enabled()
        intents = get_store().pending_intents()
        return {"surface": "shadow_intents", "count": len(intents),
                "intents": intents}

    @router.post("/intents/{intent_id}/consume", dependencies=guard)
    def shadow_consume(intent_id: str,
                       body: ConsumeRequest) -> Dict[str, Any]:
        _require_enabled()
        return get_store().consume_intent(intent_id, body.host_id)

    @router.post("/reports", dependencies=guard)
    def shadow_reports(body: ReportRequest) -> Dict[str, Any]:
        _require_enabled()
        report = body.model_dump(exclude_none=True)
        if body.detail:
            report.update(body.detail)
        result = get_store().record_report(report)
        if result["status"] == "REJECTED":
            raise HTTPException(status_code=422, detail=result)
        return result

    @router.get("/journal", dependencies=guard)
    def shadow_journal(
            limit: int = Query(50),
            kind: Optional[str] = Query(None)) -> Dict[str, Any]:
        clamped = max(1, min(int(limit), 200))
        data = get_store().events(clamped, kind)
        return {"surface": "shadow_journal", "environment": "SHADOW",
                "data_label": "SHADOW",
                "journal": {"entries": data["entries"],
                            "count": len(data["entries"]),
                            "total": data["total"],
                            "limit": clamped, "kind": kind}}

    return router
