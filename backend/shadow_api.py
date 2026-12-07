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
from intelligence_layer import recognition as rec

_store: Optional[sm.ShadowStore] = None
_lock = threading.Lock()

_recognition_store: Optional[rec.RecognitionShadowStore] = None
_recognition_lock = threading.Lock()


def get_recognition_store() -> Optional[rec.RecognitionShadowStore]:
    """The process-wide recognition shadow store — or None when the
    flag is off. Unlike the Stage 1 store, this getter must NEVER
    construct on a disabled flag: ``RecognitionShadowStore`` creates
    its file at construction, and Step 2's discipline is that a
    disabled flag creates no store and no file. Construction happens
    only through :func:`recognition.open_shadow_store`, which itself
    returns None while ``RECOGNITION_SHADOW_ENABLED`` is off."""
    global _recognition_store
    if _recognition_store is None:
        with _recognition_lock:
            if _recognition_store is None:
                _recognition_store = rec.open_shadow_store()
    return _recognition_store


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


def build_recognition_router(require_write_key) -> APIRouter:
    """Intelligence Layer Step 3 — the recognition shadow read surface.

    Same guard and fail-closed posture as the Stage 1 shadow surface
    above (operator write key: unconfigured → 503, wrong → 401). The
    surface is read-only: recognition executes nothing, and this door
    can only observe what the live runner journaled.

    * ``GET /recognition-shadow/status`` — flag state and event
      counts by kind.
    * ``GET /recognition-shadow/events`` — the recent recognition
      events (SETUP_ARMED / SETUP_CONFIRMED / WAIT / NO_SETUP) with
      their evidence snapshots, most recent last.

    With ``RECOGNITION_SHADOW_ENABLED`` off (the default), both
    endpoints report the disabled state and no store is constructed
    and no file created — the surface exists so its state is
    observable, and it holds nothing.
    """
    router = APIRouter(prefix="/recognition-shadow", tags=["operator"])
    guard = [Depends(require_write_key)]

    @router.get("/status", dependencies=guard)
    def recognition_status() -> Dict[str, Any]:
        enabled = rec.recognition_enabled()
        counts: Dict[str, int] = {}
        total = 0
        if enabled:
            store = get_recognition_store()
            if store is not None:
                for ev in store.events():
                    counts[ev["kind"]] = counts.get(ev["kind"], 0) + 1
                total = store.count()
        return {"surface": "recognition_shadow",
                "environment": "SHADOW",
                "data_label": "RECOGNITION_SHADOW",
                "enabled": enabled,
                "event_counts": counts,
                "total_events": total}

    @router.get("/events", dependencies=guard)
    def recognition_events(
            limit: int = Query(50),
            kind: Optional[str] = Query(None),
            session_date: Optional[str] = Query(None)) -> Dict[str, Any]:
        clamped = max(1, min(int(limit), 200))
        entries: list = []
        total = 0
        if rec.recognition_enabled():
            store = get_recognition_store()
            if store is not None:
                all_events = store.events(session_date)
                if kind is not None:
                    all_events = [e for e in all_events
                                  if e["kind"] == kind]
                total = len(all_events)
                entries = all_events[-clamped:]
        return {"surface": "recognition_shadow_events",
                "environment": "SHADOW",
                "data_label": "RECOGNITION_SHADOW",
                "journal": {"entries": entries,
                            "count": len(entries),
                            "total": total,
                            "limit": clamped, "kind": kind,
                            "session_date": session_date}}

    return router
