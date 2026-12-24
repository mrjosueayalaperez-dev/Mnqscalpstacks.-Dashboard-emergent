"""Temporal workflow <-> signal correlation (Phase II, Dec 24, 2026).

Paper only. Deterministic workflow ID derived from signal_id, persisted
workflow_id/run_id pair, idempotent processing with duplicate rejection,
read-only correlation extraction for e2e-proof, and journal compatibility:
legacy journal rows without a temporal stamp read as UNCORRELATED, never
invented. Nothing here places orders, arms anything, or changes Strategy B
or risk controls. Shadow/observe-only until founder merge+deploy+arm taps.
"""
from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

WORKFLOW_PREFIX = "mnq-paper-"
_SIGNAL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{7,127}$")
DEFAULT_MAX_AGE_SECONDS = 900  # Gate 2A staleness threshold, unchanged


def workflow_id_for(signal_id: str) -> str:
    """Deterministic workflow ID: same signal always maps to same workflow."""
    sid = str(signal_id or "").strip()
    if not _SIGNAL_RE.match(sid):
        raise ValueError("INVALID_SIGNAL_ID")
    return f"{WORKFLOW_PREFIX}{sid}"


def validate_event(event: Dict[str, Any], now: Optional[float] = None,
                   max_age_seconds: int = DEFAULT_MAX_AGE_SECONDS) -> Dict[str, Any]:
    """Classify one simulated/paper event before correlation. Pure."""
    now = time.time() if now is None else now
    sid = str((event or {}).get("signal_id") or "").strip()
    if not _SIGNAL_RE.match(sid):
        return {"ok": False, "reason": "INVALID_SIGNAL_ID"}
    if event.get("candle_complete") is False:
        return {"ok": False, "reason": "INCOMPLETE_CANDLE"}
    ts = event.get("ts_epoch")
    if not isinstance(ts, (int, float)) or isinstance(ts, bool):
        return {"ok": False, "reason": "MISSING_TIMESTAMP"}
    if now - float(ts) > max_age_seconds:
        return {"ok": False, "reason": "STALE_EVENT",
                "age_seconds": round(now - float(ts), 1)}
    if float(ts) - now > 60:
        return {"ok": False, "reason": "FUTURE_TIMESTAMP"}
    return {"ok": True, "reason": "VALID", "signal_id": sid,
            "workflow_id": workflow_id_for(sid)}


class CorrelationStore:
    """SQLite persistence for (signal_id, workflow_id, run_id).

    Idempotent: re-registering the same signal after success is a duplicate
    rejection returning the original pair; a different run_id for the same
    signal is a conflict rejection. A WEBHOOK_FAILED row may be retried
    (restart/recovery) without creating a second correlation.
    """

    def __init__(self, db_path: str):
        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS temporal_correlation ("
            " signal_id TEXT PRIMARY KEY, workflow_id TEXT UNIQUE NOT NULL,"
            " run_id TEXT, status TEXT NOT NULL,"
            " created_at REAL NOT NULL, updated_at REAL NOT NULL)")
        self._conn.commit()

    def close(self):
        self._conn.close()

    def get(self, signal_id: str) -> Optional[Dict[str, Any]]:
        row = self._conn.execute(
            "SELECT * FROM temporal_correlation WHERE signal_id=?",
            (str(signal_id),)).fetchone()
        return dict(row) if row else None

    def register(self, signal_id: str, run_id: Optional[str],
                 status: str = "REGISTERED") -> Dict[str, Any]:
        wf = workflow_id_for(signal_id)
        now = time.time()
        existing = self.get(signal_id)
        if existing:
            if existing["status"] == "WEBHOOK_FAILED" and status != "WEBHOOK_FAILED":
                self._conn.execute(
                    "UPDATE temporal_correlation SET run_id=?, status=?,"
                    " updated_at=? WHERE signal_id=?",
                    (run_id, status, now, str(signal_id)))
                self._conn.commit()
                return {**self.get(signal_id), "outcome": "RECOVERED_RETRY"}
            if run_id and existing.get("run_id") and run_id != existing["run_id"]:
                return {**existing, "outcome": "DUPLICATE_REJECTED_RUN_CONFLICT"}
            return {**existing, "outcome": "DUPLICATE_REJECTED"}
        self._conn.execute(
            "INSERT INTO temporal_correlation VALUES (?,?,?,?,?,?)",
            (str(signal_id), wf, run_id, status, now, now))
        self._conn.commit()
        return {**self.get(signal_id), "outcome": "REGISTERED"}

    def set_status(self, signal_id: str, status: str) -> None:
        self._conn.execute(
            "UPDATE temporal_correlation SET status=?, updated_at=?"
            " WHERE signal_id=?", (status, time.time(), str(signal_id)))
        self._conn.commit()


def process_event(store: CorrelationStore, event: Dict[str, Any],
                  run_id: Optional[str] = None,
                  webhook: Optional[Callable[[Dict[str, Any]], bool]] = None,
                  now: Optional[float] = None) -> Dict[str, Any]:
    """Validate -> correlate -> optional webhook. Duplicate-safe, paper only."""
    verdict = validate_event(event, now=now)
    if not verdict["ok"]:
        return {"outcome": "REJECTED", "reason": verdict["reason"],
                "can_place_orders": False}
    sid = verdict["signal_id"]
    existing = store.get(sid)
    if existing and existing["status"] not in ("WEBHOOK_FAILED",):
        return {"outcome": "DUPLICATE_REJECTED",
                "signal_id": sid, "workflow_id": existing["workflow_id"],
                "run_id": existing.get("run_id"), "can_place_orders": False}
    reg = store.register(sid, run_id, status="REGISTERED")
    payload = {"signal_id": sid, "workflow_id": reg["workflow_id"],
               "run_id": run_id, "paper_only": True,
               "can_place_orders": False}
    if webhook is not None:
        try:
            sent = bool(webhook(payload))
        except Exception:
            sent = False
        if not sent:
            store.set_status(sid, "WEBHOOK_FAILED")
            return {**payload, "outcome": "WEBHOOK_FAILED_RETRYABLE"}
    store.set_status(sid, "CORRELATED")
    return {**payload, "outcome": reg["outcome"] if reg["outcome"] == "RECOVERED_RETRY"
            else "CORRELATED"}


def stamp_journal_entry(entry: Dict[str, Any],
                        correlation: Dict[str, Any]) -> Dict[str, Any]:
    """Add temporal pair to a journal entry copy; all legacy fields preserved."""
    out = dict(entry or {})
    out["temporal"] = {"workflow_id": correlation.get("workflow_id"),
                       "run_id": correlation.get("run_id")}
    return out


def correlation_from_journal(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Read-only e2e-proof leg: extract correlation, never invent it."""
    correlated, uncorrelated = [], 0
    for row in rows or []:
        entry = row.get("entry") or {}
        temporal = entry.get("temporal") or row.get("temporal") or {}
        wf = temporal.get("workflow_id")
        sid = row.get("signal_id")
        if wf and sid and wf == f"{WORKFLOW_PREFIX}{sid}":
            correlated.append({"signal_id": sid, "workflow_id": wf,
                               "run_id": temporal.get("run_id"),
                               "seq": row.get("seq")})
        elif sid:
            uncorrelated += 1
    return {
        "surface": "temporal_correlation", "paper_only": True,
        "status": "PROVEN" if correlated else "OPEN",
        "correlated_in_window": len(correlated),
        "uncorrelated_in_window": uncorrelated,
        "latest": correlated[-1] if correlated else None,
        "note": "Legacy rows without a temporal stamp are UNCORRELATED, "
                "never backfilled or invented.",
        "can_place_orders": False,
    }
