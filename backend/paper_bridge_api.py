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

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

import paper_bridge as pb
from pnl_sessions import pnl_session_summary
from trade_markers import build_trade_markers
from signal_alerts import build_signal_alerts
from tv_paper_execution import handle_tv_paper_webhook, tv_paper_status
from signal_pipeline import default_store_path

#: Journal read defaults / hard cap (Stage B, Dec 3, 2026).
JOURNAL_DEFAULT_LIMIT = 50
JOURNAL_MAX_LIMIT = 200

#: Key fragments that must never leave this surface. Verified Dec 3,
#: 2026: no bridge journal writer (``PaperBridge._journal`` call sites
#: or the Analyst wiring) puts a secret-bearing field into an entry —
#: entries are built by ``_base_entry`` and the dedicated journal
#: helpers from signal records, reviews and risk decisions only. This
#: redaction is defense-in-depth in case a future writer changes that.
_SECRET_KEY_FRAGMENTS = ("secret", "password", "api_key", "apikey",
                         "access_token", "auth_token", "authorization")


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: ("[REDACTED]" if any(f in str(k).lower()
                                         for f in _SECRET_KEY_FRAGMENTS)
                    else _redact(v))
                for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    return value


def _journal_rows_by_kind(db_path, kinds):
    """Read-only SELECT of journal rows for kinds, seq order."""
    rows = []
    if not db_path or not Path(db_path).exists():
        return rows
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        marks = ",".join("?" for _ in kinds)
        for r in conn.execute(
                "SELECT seq, ts, signal_id, kind, entry"
                f" FROM bridge_journal WHERE kind IN ({marks})"
                " ORDER BY seq", tuple(kinds)):
            try:
                entry = json.loads(r["entry"])
            except (TypeError, ValueError):
                continue
            rows.append({"seq": int(r["seq"]), "ts": r["ts"],
                         "signal_id": r["signal_id"],
                         "kind": r["kind"],
                         "entry": _redact(entry)})
    except sqlite3.DatabaseError:
        return []
    finally:
        conn.close()
    return rows


def read_journal_rows(db_path: str, limit: int,
                      kind: Optional[str] = None) -> Dict[str, Any]:
    """STRICTLY READ-ONLY journal read.

    Opens the bridge DB through a SQLite ``mode=ro`` URI connection
    and issues SELECTs only, so the call cannot write, journal a lazy
    transition, or bump any counter — it never calls
    ``PaperBridge.status()`` / ``tick_time_exit()`` / any bridge
    method. A missing DB file or table reads as an empty journal.
    """
    limit = max(1, min(int(limit), JOURNAL_MAX_LIMIT))
    entries: List[Dict[str, Any]] = []
    total = 0
    if db_path and Path(db_path).exists():
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            where = " WHERE kind = ?" if kind else ""
            params = (kind,) if kind else ()
            total = conn.execute(
                f"SELECT COUNT(*) AS n FROM bridge_journal{where}",
                params).fetchone()["n"]
            rows = conn.execute(
                "SELECT seq, ts, signal_id, kind, entry FROM"
                f" bridge_journal{where} ORDER BY seq DESC LIMIT ?",
                params + (limit,)).fetchall()
            for r in rows:
                raw = r["entry"]
                try:
                    parsed = json.loads(raw)
                except (TypeError, ValueError):
                    parsed = raw
                entries.append({
                    "seq": int(r["seq"]),
                    "ts": r["ts"],
                    "signal_id": r["signal_id"],
                    "kind": r["kind"],
                    "entry": _redact(parsed),
                })
        except sqlite3.DatabaseError:
            entries, total = [], 0
        finally:
            conn.close()
    return {
        "surface": "paper_bridge_journal",
        "environment": "PAPER",
        "data_label": "PAPER",
        "journal": {
            "entries": entries,
            "count": len(entries),
            "total": int(total),
            "limit": limit,
            "kind": kind,
        },
    }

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

    @router.get("/journal")
    def paper_bridge_journal(
            limit: int = Query(JOURNAL_DEFAULT_LIMIT),
            kind: Optional[str] = Query(None)) -> Dict[str, Any]:
        """Bridge journal rows, newest first. STRICTLY READ-ONLY:
        reads the journal DB directly through a read-only SQLite
        connection (see :func:`read_journal_rows`); it does not call
        ``status()`` and triggers no lazy expiry or other transition.
        ``limit`` defaults to 50 and is clamped to [1, 200]; ``kind``
        is an optional exact-match filter."""
        clamped = max(1, min(int(limit), JOURNAL_MAX_LIMIT))
        return read_journal_rows(get_bridge().db_path, clamped, kind)

    @router.get("/pnl-sessions")
    def paper_bridge_pnl_sessions(
            date: Optional[str] = Query(None)) -> Dict[str, Any]:
        """Day / overnight / calendar P&L counters derived from the
        execution journal's EXIT rows at read time (founder Dec 23,
        2026). STRICTLY READ-ONLY: SELECTs on a mode=ro connection;
        no counter is stored, so deploys/restarts cannot lose,
        duplicate, or reset one. ``date`` is an ET calendar date
        (YYYY-MM-DD); default today ET."""
        from datetime import date as _date
        on_date = None
        if date:
            try:
                on_date = _date.fromisoformat(date)
            except ValueError:
                on_date = None
        rows = _journal_rows_by_kind(get_bridge().db_path, ("EXIT",))
        # Bridge risk counter, separately labeled: latest journaled
        # daily_pnl. It is NOT overnight/calendar profit (Dec 24,
        # 2026: +$97.50 carried across sessions).
        bridge_counter = None
        for r in reversed(rows):
            v = (r.get("entry") or {}).get("daily_pnl")
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                bridge_counter = float(v)
                break
        return pnl_session_summary(rows, on_date,
                                   bridge_counter=bridge_counter)

    @router.get("/trade-markers")
    def paper_bridge_trade_markers(
            limit: int = Query(50)) -> Dict[str, Any]:
        """Historical chart markers traced to journal EXECUTION/EXIT
        rows by signal_id + seq (founder Dec 24, 2026). STRICTLY
        READ-ONLY. TP2 only when explicitly recorded; incomplete or
        unmatched records flagged, never invented."""
        rows = _journal_rows_by_kind(
            get_bridge().db_path, ("EXECUTION", "EXIT"))
        return build_trade_markers(
            rows, limit=max(1, min(int(limit), 200)))

    @router.get("/signal-alerts")
    def paper_bridge_signal_alerts(
            limit: int = Query(50)) -> Dict[str, Any]:
        """Visible paper signal feed (founder Dec 24, 2026: trades
        execute but no signals reach him). Journal-derived, STRICTLY
        READ-ONLY: EXECUTION/EXIT always alert, qualified-but-blocked
        rejections alert, routine NOT_QUALIFIED counted only.
        Discord status is boolean-only; webhook never exposed."""
        import os
        rows = _journal_rows_by_kind(
            get_bridge().db_path, ("EXECUTION", "EXIT", "REJECTION"))
        configured = bool((os.environ.get("DISCORD_WEBHOOK_URL") or "").strip()
                          and "REPLACE" not in os.environ["DISCORD_WEBHOOK_URL"])
        return build_signal_alerts(rows, limit=limit,
                                   discord_configured=configured)

    # TradingView Paper route (founder Dec 24, 2026: connect the TV
    # Paper route to the dashboard). Default OFF; armed only by the
    # founder's own Render env flag (separate arm tap), secret
    # fail-closed. TV Paper has no inbound order API: a qualified
    # event returns the EN/ES phone alert Josue mirrors manually;
    # dashboard Strategy B execution stays in this bridge under its
    # own paused/risk-approval gates. TV prices never execute.
    _tv_seen_ids = set()
    _tv_recent_alerts = []

    def _tv_bridge_status():
        try:
            return get_bridge().status()
        except Exception:
            return {}

    @router.get("/tv-paper/status")
    def tv_paper_route_status() -> Dict[str, Any]:
        import os
        return tv_paper_status(dict(os.environ), _tv_bridge_status(),
                               recent_alerts=_tv_recent_alerts)

    @router.post("/tv-paper/webhook")
    async def tv_paper_webhook(request: Request):
        import os, time
        try:
            event = await request.json()
        except Exception:
            event = None
        if isinstance(event, dict) and not event.get("secret"):
            hdr = request.headers.get("x-tv-paper-secret")
            if hdr:
                event = dict(event, secret=hdr)
        code, payload = handle_tv_paper_webhook(
            event if isinstance(event, dict) else {},
            dict(os.environ), _tv_bridge_status(),
            seen_ids=frozenset(_tv_seen_ids), now_ts=time.time())
        if payload.get("decision") == "QUALIFIED_PAPER":
            _tv_seen_ids.add(str(payload.get("event_id") or ""))
            _tv_recent_alerts.append({
                "event_id": payload.get("event_id"),
                "action": payload.get("action"),
                "entry": payload.get("entry"), "stop": payload.get("stop"),
                "tp1": payload.get("tp1"),
                "phone_alert": payload.get("phone_alert"),
                "paper_only": True, "can_place_orders": False})
            del _tv_recent_alerts[:-20]
        return JSONResponse(status_code=code, content=payload)

    return router
