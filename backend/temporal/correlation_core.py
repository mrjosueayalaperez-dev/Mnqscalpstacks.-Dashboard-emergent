"""Operational wiring for temporal_correlation (Dec 24, 2026). PAPER ONLY.

Shadow observe-only: this module records which genuine Temporal workflow
observed which paper signal. It never places orders, arms anything, or
changes Strategy B / risk ($369 per trade, -$600/day, 1 MNQ, 1 position
unchanged and untouched here).

Genuine-ID chain (no invented IDs, no false PROVEN):
  starter (correlation_client) uses the deterministic workflow_id
  ``mnq-paper-<signal_id>`` with REJECT_DUPLICATE + USE_EXISTING, so a
  duplicate delivery attaches to the original run instead of executing
  twice; the workflow passes ``workflow.info().workflow_id/run_id``
  (server-assigned) to the activity; only that pair is persisted here.
  A run_id that is not a Temporal UUID, or a workflow_id that does not
  match the deterministic id for the signal, is rejected and nothing is
  persisted or journaled.

Duplicate / restart safety:
  CorrelationStore (SQLite, signal_id PRIMARY KEY) + a correlation
  journal table (signal_id UNIQUE, INSERT OR IGNORE) in the same DB.
  Re-observing a CORRELATED signal returns the original pair and writes
  nothing. A crash after REGISTERED but before CORRELATED resumes on
  the next observation with the SAME run_id (journal append is
  idempotent); a different run_id for the same signal is a conflict
  rejection. If the DB file is lost (non-persistent disk), Temporal's
  REJECT_DUPLICATE still prevents a second execution server-side and
  proof reads OPEN, never PROVEN.

Journal compatibility: journal rows are shaped exactly like bridge
journal rows ({seq, signal_id, kind, entry}) with the stamp at
entry.temporal.{workflow_id,run_id}, so correlation_from_journal /
e2e-proof read them unchanged. The bridge journal itself is NOT
written from the worker (no interference with paper execution);
stamping bridge rows remains a separate founder-tap decision.

Stdlib-only (plus temporal_correlation) so API-side proof code can
import it without temporalio installed. Default OFF:
TEMPORAL_CORRELATION_ENABLED must be true for the worker to register
the correlation workflow/activity at all.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

import temporal_correlation as tc

TRUE = ("1", "true", "yes")
# No default DB path: an implicit relative path lands on ephemeral
# container storage and silently loses correlation records on restart.
# Activation requires explicit TEMPORAL_CORRELATION_DB_PATH and
# TEMPORAL_USAGE_STATE_PATH on proven restart-safe (mounted) storage.
JOURNAL_KIND = "TEMPORAL_CORRELATION"


def correlation_enabled(env: Optional[Mapping[str, str]] = None) -> bool:
    env = os.environ if env is None else env
    return str(env.get("TEMPORAL_CORRELATION_ENABLED", "false")).strip().lower() in TRUE


def db_path(env: Optional[Mapping[str, str]] = None) -> str:
    """Explicit path only; "" when unset (never an ephemeral default)."""
    env = os.environ if env is None else env
    return env.get("TEMPORAL_CORRELATION_DB_PATH", "").strip()


def _under_mount(path: str) -> bool:
    """True when some ancestor (below /) is a mount point, e.g. a Render
    persistent disk mounted at /var/data. The container overlay root
    itself does not count: it is ephemeral."""
    cur = Path(path).expanduser()
    if not cur.is_absolute():
        return False
    for parent in [cur.parent, *cur.parents]:
        if str(parent) == "/":
            return False
        if os.path.ismount(parent):
            return True
    return False


def storage_status(env: Optional[Mapping[str, str]] = None) -> Dict[str, Any]:
    """Fail-closed activation gate for observe-only correlation.

    Enabled correlation requires BOTH explicit absolute paths
    (TEMPORAL_CORRELATION_DB_PATH, TEMPORAL_USAGE_STATE_PATH) whose
    parent directories exist, are writable, and sit under a mounted
    volume (restart-safe). TEMPORAL_CORRELATION_ALLOW_NONMOUNTED=true
    is a local-test escape only. Dec 28 audit: the escape was honored
    in production too, so one env var could silently defeat the
    mounted-disk gate and lose correlation/usage state on restart.
    It is now ignored on Render / production environments.
    """
    env = os.environ if env is None else env
    if not correlation_enabled(env):
        return {"enabled": False, "ready": False, "blockers": ["DISABLED"],
                "paper_only": True, "can_place_orders": False}
    escape_requested = str(env.get(
        "TEMPORAL_CORRELATION_ALLOW_NONMOUNTED", "false")).strip().lower() in TRUE
    in_production = (
        str(env.get("RENDER", "")).strip().lower() in TRUE
        or bool(str(env.get("RENDER_SERVICE_ID", "")).strip())
        or str(env.get("ENVIRONMENT", "")).strip().lower()
        in ("prod", "production"))
    allow_nonmounted = escape_requested and not in_production
    blockers: List[str] = []
    paths = {}
    for key, label in (("TEMPORAL_CORRELATION_DB_PATH", "DB"),
                       ("TEMPORAL_USAGE_STATE_PATH", "USAGE")):
        raw = str(env.get(key, "") or "").strip()
        paths[key] = raw or None
        if not raw:
            blockers.append(f"{label}_PATH_MISSING")
            continue
        path = Path(raw).expanduser()
        if not path.is_absolute():
            blockers.append(f"{label}_PATH_NOT_ABSOLUTE")
            continue
        if not path.parent.is_dir():
            blockers.append(f"{label}_PARENT_MISSING")
            continue
        if not os.access(path.parent, os.W_OK):
            blockers.append(f"{label}_PARENT_NOT_WRITABLE")
        if not allow_nonmounted and not _under_mount(raw):
            blockers.append(f"{label}_NOT_ON_MOUNTED_STORAGE")
    if escape_requested and in_production:
        blockers.append("NONMOUNTED_ESCAPE_IGNORED_IN_PRODUCTION")
    return {"enabled": True, "ready": not blockers, "blockers": blockers,
            "paths": paths, "allow_nonmounted": allow_nonmounted,
            "escape_ignored_in_production": escape_requested and in_production,
            "paper_only": True, "can_place_orders": False}


def is_genuine_run_id(run_id: Any) -> bool:
    """Temporal server-assigned run ids are UUIDs. Anything else
    (None, 'run-1', a label) is not evidence of a real workflow run."""
    if not isinstance(run_id, str) or not run_id.strip():
        return False
    try:
        return str(uuid.UUID(run_id.strip())) == run_id.strip().lower()
    except (ValueError, AttributeError):
        return False


def genuine_pair(signal_id: Any, workflow_id: Any, run_id: Any) -> Dict[str, Any]:
    """Validate a (signal, workflow, run) triple before persisting it."""
    try:
        expected = tc.workflow_id_for(str(signal_id or ""))
    except ValueError:
        return {"ok": False, "reason": "INVALID_SIGNAL_ID"}
    if workflow_id != expected:
        return {"ok": False, "reason": "WORKFLOW_ID_MISMATCH",
                "expected_workflow_id": expected}
    if not is_genuine_run_id(run_id):
        return {"ok": False, "reason": "RUN_ID_NOT_GENUINE"}
    return {"ok": True, "signal_id": str(signal_id),
            "workflow_id": expected, "run_id": str(run_id).strip().lower()}


class CorrelationJournal:
    """Append-once journal of stamped correlation entries (same DB file
    as CorrelationStore). Row shape matches bridge journal rows so the
    existing e2e-proof reader consumes it unchanged."""

    def __init__(self, path: str):
        self.db_path = str(path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS correlation_journal ("
            " seq INTEGER PRIMARY KEY AUTOINCREMENT,"
            " ts REAL NOT NULL, signal_id TEXT UNIQUE NOT NULL,"
            " kind TEXT NOT NULL, entry TEXT NOT NULL)")
        self._conn.commit()

    def close(self):
        self._conn.close()

    def append_once(self, signal_id: str, entry: Dict[str, Any]) -> bool:
        """True if this call wrote the row; False if already journaled."""
        cur = self._conn.execute(
            "INSERT OR IGNORE INTO correlation_journal"
            " (ts, signal_id, kind, entry) VALUES (?,?,?,?)",
            (time.time(), str(signal_id), JOURNAL_KIND,
             json.dumps(entry, sort_keys=True, default=str)))
        self._conn.commit()
        return cur.rowcount == 1

    def rows(self, limit: int = 200) -> List[Dict[str, Any]]:
        out = []
        for r in self._conn.execute(
                "SELECT seq, ts, signal_id, kind, entry FROM"
                " correlation_journal ORDER BY seq DESC LIMIT ?",
                (max(1, int(limit)),)):
            try:
                entry = json.loads(r["entry"])
            except (TypeError, ValueError):
                entry = {}
            out.append({"seq": r["seq"], "ts": r["ts"],
                        "signal_id": r["signal_id"], "kind": r["kind"],
                        "entry": entry})
        return list(reversed(out))


def observe_event(store: "tc.CorrelationStore", journal: CorrelationJournal,
                  event: Dict[str, Any], workflow_id: Any, run_id: Any,
                  now: Optional[float] = None) -> Dict[str, Any]:
    """Record one shadow observation. Idempotent; paper only.

    Outcomes: CORRELATED (first), RECOVERED (crash-resume, same run),
    DUPLICATE_REJECTED (already correlated; original pair returned,
    nothing rewritten), DUPLICATE_REJECTED_RUN_CONFLICT, REJECTED
    (invalid/stale event or non-genuine IDs; nothing persisted).
    """
    verdict = tc.validate_event(event, now=now)
    if not verdict["ok"]:
        return {"outcome": "REJECTED", "reason": verdict["reason"],
                "paper_only": True, "can_place_orders": False}
    pair = genuine_pair(verdict["signal_id"], workflow_id, run_id)
    if not pair["ok"]:
        return {"outcome": "REJECTED", "reason": pair["reason"],
                "signal_id": verdict["signal_id"],
                "paper_only": True, "can_place_orders": False}
    sid, wf, rid = pair["signal_id"], pair["workflow_id"], pair["run_id"]
    existing = store.get(sid)
    if existing and existing.get("run_id") and existing["run_id"] != rid:
        return {"outcome": "DUPLICATE_REJECTED_RUN_CONFLICT",
                "signal_id": sid, "workflow_id": existing["workflow_id"],
                "run_id": existing["run_id"],
                "paper_only": True, "can_place_orders": False}
    if existing and existing["status"] == "CORRELATED":
        return {"outcome": "DUPLICATE_REJECTED", "signal_id": sid,
                "workflow_id": existing["workflow_id"],
                "run_id": existing["run_id"],
                "paper_only": True, "can_place_orders": False}
    recovered = bool(existing)  # REGISTERED/WEBHOOK_FAILED: resume, same run
    if not existing:
        store.register(sid, rid, status="REGISTERED")
    elif existing["status"] == "WEBHOOK_FAILED":
        store.register(sid, rid, status="REGISTERED")
    entry = tc.stamp_journal_entry(
        {"action": "OBSERVED", "source": "temporal_shadow_correlation",
         "signal_id": sid, "paper_only": True},
        {"workflow_id": wf, "run_id": rid})
    journal.append_once(sid, entry)
    store.set_status(sid, "CORRELATED")
    return {"outcome": "RECOVERED" if recovered else "CORRELATED",
            "signal_id": sid, "workflow_id": wf, "run_id": rid,
            "paper_only": True, "can_place_orders": False}


def verify_against_store(rows: List[Dict[str, Any]],
                         store: Optional["tc.CorrelationStore"]) -> Dict[str, Any]:
    """Proof leg. PROVEN only when a journal stamp carries the
    deterministic workflow_id AND a genuine UUID run_id AND (when a
    store is supplied) the persisted correlation matches exactly with
    status CORRELATED. Stamps that fail any check count as
    stamped_unverified and keep the status OPEN — never PROVEN."""
    verified, unverified, uncorrelated = [], 0, 0
    for row in rows or []:
        entry = row.get("entry") or {}
        temporal = entry.get("temporal") or row.get("temporal") or {}
        sid = row.get("signal_id")
        if not sid:
            continue
        pair = genuine_pair(sid, temporal.get("workflow_id"),
                            temporal.get("run_id"))
        if not pair["ok"]:
            if temporal.get("workflow_id"):
                unverified += 1
            else:
                uncorrelated += 1
            continue
        if store is not None:
            rec = store.get(sid)
            if not rec or rec["workflow_id"] != pair["workflow_id"] \
                    or rec.get("run_id") != pair["run_id"] \
                    or rec["status"] != "CORRELATED":
                unverified += 1
                continue
        verified.append({"signal_id": sid, "workflow_id": pair["workflow_id"],
                         "run_id": pair["run_id"], "seq": row.get("seq")})
    return {
        "surface": "temporal_correlation", "paper_only": True,
        "status": "PROVEN" if verified else "OPEN",
        "verified_in_window": len(verified),
        "stamped_unverified_in_window": unverified,
        "uncorrelated_in_window": uncorrelated,
        "latest": verified[-1] if verified else None,
        "store_checked": store is not None,
        "note": "PROVEN requires deterministic workflow_id + genuine "
                "UUID run_id" + (" + exact store match." if store is not None
                                 else "; full proof also cross-checks the "
                                      "correlation store / Temporal history."),
        "can_place_orders": False,
    }


def correlation_registration(env: Optional[Mapping[str, str]] = None):
    """(workflows, activities) for worker.py; ([], []) unless enabled.
    Lazy temporalio imports keep this module importable on the API path."""
    if not storage_status(env)["ready"]:
        return [], []  # fail closed: disabled or storage not restart-safe
    from temporal.activities.correlation import observe_signal_correlation
    from temporal.workflows.correlation import SignalCorrelationWorkflow
    return [SignalCorrelationWorkflow], [observe_signal_correlation]
