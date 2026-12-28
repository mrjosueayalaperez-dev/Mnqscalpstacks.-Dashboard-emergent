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
from signal_alerts import BLOCKED_REASONS, build_signal_alerts
from tv_paper_execution import handle_tv_paper_webhook, tv_paper_status
from tv_signal_execution import execute_tv_signal
from signal_pipeline import default_store_path

#: Journal read defaults / hard cap (Stage B, Dec 3, 2026).
JOURNAL_DEFAULT_LIMIT = 50
JOURNAL_MAX_LIMIT = 200

#: Bounded journal windows (Dec 24, 2026). ``_journal_rows_by_kind``
#: used to SELECT every row of the requested kinds with no LIMIT and
#: JSON-parse + redact each one per request; with the journal past
#: 22,5xx rows (mostly routine REJECTIONs) signal-alerts took
#: 4.4-5.8 s against health's 0.4-0.6 s and added CPU/memory
#: pressure on the 512 MB backend. Every read below is now bounded
#: at the query level: at most ``limit`` newest rows PER KIND are
#: materialized, parsed and redacted, however large the journal
#: grows. Windows are sized per caller so response semantics hold:
#:
#: - signal-alerts returns at most 200 alerts (clamped in
#:   ``build_signal_alerts``), so the newest 200 rows of each
#:   alertable kind are provably sufficient for an identical alerts
#:   list, and the routine-rejection count stays exact via a SQL
#:   COUNT that materializes no rows.
#: - trade-markers returns at most 200 markers; 1,000 newest
#:   EXECUTION + 1,000 newest EXIT rows give pairing/dedup headroom.
#:   ``markers_total``/complete counts are then window-scoped (the
#:   response discloses the window); the capped marker list is the
#:   newest markers as before.
#: - pnl-sessions reads the newest 2,000 EXIT rows (at the observed
#:   ~10 exits/day that is roughly 200 days of sessions, and the
#:   bridge counter is the latest journaled ``daily_pnl`` inside the
#:   window). Counters for dates inside the window are identical;
#:   ``exits_considered`` is window-scoped and disclosed.
JOURNAL_KIND_WINDOW = 2000
SIGNAL_ALERT_KIND_WINDOW = 200
TRADE_MARKER_KIND_WINDOW = 1000
PNL_EXIT_WINDOW = 2000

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


def _journal_rows_by_kind(db_path, kinds, limit=JOURNAL_KIND_WINDOW,
                          entry_reason_in=None):
    """Read-only SELECT of the newest journal rows for kinds.

    Bounded at the query level (Dec 24, 2026): at most ``limit``
    rows per kind (``ORDER BY seq DESC LIMIT ?`` per kind), merged
    back into ascending seq order exactly as the old unbounded read
    returned them, so caller order/dedup semantics are unchanged
    within the window. Only window rows are JSON-parsed/redacted.
    ``entry_reason_in`` optionally filters in SQL on the entry's
    ``reason`` field (``json_extract``), so e.g. blocked REJECTIONs
    are found without materializing the routine-rejection flood;
    ``json_valid`` guards malformed rows, which the old read skipped
    after a failed parse. Missing DB/table reads as empty, as
    before. This reads only; it never writes or journals."""
    rows = []
    kinds = tuple(kinds or ())
    if not kinds or not db_path or not Path(db_path).exists():
        return rows
    limit = max(1, int(limit))
    reason_clause = ""
    reason_params: tuple = ()
    if entry_reason_in:
        reasons = tuple(sorted(entry_reason_in))
        marks = ",".join("?" for _ in reasons)
        reason_clause = (" AND json_valid(entry)"
                         " AND json_extract(entry, '$.reason')"
                         f" IN ({marks})")
        reason_params = reasons
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        for kind in kinds:
            for r in conn.execute(
                    "SELECT seq, ts, signal_id, kind, entry"
                    " FROM bridge_journal WHERE kind = ?"
                    f"{reason_clause}"
                    " ORDER BY seq DESC LIMIT ?",
                    (kind,) + reason_params + (limit,)):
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
    rows.sort(key=lambda r: r["seq"])
    return rows


def _routine_rejection_count(db_path, blocked_reasons):
    """Exact all-time count of routine (non-alerting) REJECTIONs.

    A SQL COUNT materializes no rows and parses nothing in Python,
    so ``routine_rejections_not_alerted`` keeps its exact all-time
    meaning even though the alert rows themselves are windowed.
    Malformed-JSON rows are excluded, matching the old read, which
    skipped them before counting. Returns None when the count
    cannot be read (caller keeps the window-derived value)."""
    if not db_path or not Path(db_path).exists():
        return 0
    reasons = tuple(sorted(blocked_reasons))
    marks = ",".join("?" for _ in reasons)
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        row = conn.execute(
            "SELECT COUNT(*) FROM bridge_journal"
            " WHERE kind = 'REJECTION' AND json_valid(entry)"
            " AND COALESCE(json_extract(entry, '$.reason'), '')"
            f" NOT IN ({marks})", reasons).fetchone()
        return int(row[0])
    except sqlite3.DatabaseError:
        return None
    finally:
        conn.close()


def read_journal_rows(db_path: str, limit: int,
                      kind: Optional[str] = None,
                      before_seq: Optional[int] = None) -> Dict[str, Any]:
    """STRICTLY READ-ONLY journal read.

    Opens the bridge DB through a SQLite ``mode=ro`` URI connection
    and issues SELECTs only, so the call cannot write, journal a lazy
    transition, or bump any counter — it never calls
    ``PaperBridge.status()`` / ``tick_time_exit()`` / any bridge
    method. A missing DB file or table reads as an empty journal.

    Cursor pagination (Dec 26, 2026): ``before_seq`` returns only
    rows with ``seq < before_seq``, newest first, so a caller can
    walk the whole journal in bounded pages — pass the previous
    page's ``next_before_seq`` until ``has_more`` is false. Without
    it the newest page is returned exactly as before. ``total``
    stays the all-time count for the ``kind`` filter (not
    cursor-scoped), so existing consumers are unchanged; the
    cursor fields are additive. At most ``limit + 1`` rows are
    materialized (the extra row only proves ``has_more``), so the
    Dec 24 bounded-read memory guarantee holds.
    """
    limit = max(1, min(int(limit), JOURNAL_MAX_LIMIT))
    before = int(before_seq) if before_seq is not None else None
    entries: List[Dict[str, Any]] = []
    total = 0
    has_more = False
    if db_path and Path(db_path).exists():
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            clauses: List[str] = []
            params: List[Any] = []
            if kind:
                clauses.append("kind = ?")
                params.append(kind)
            total_where = (" WHERE " + " AND ".join(clauses)
                           if clauses else "")
            total = conn.execute(
                f"SELECT COUNT(*) AS n FROM bridge_journal{total_where}",
                tuple(params)).fetchone()["n"]
            if before is not None:
                clauses.append("seq < ?")
                params.append(before)
            where = (" WHERE " + " AND ".join(clauses)
                     if clauses else "")
            rows = conn.execute(
                "SELECT seq, ts, signal_id, kind, entry FROM"
                f" bridge_journal{where} ORDER BY seq DESC LIMIT ?",
                tuple(params) + (limit + 1,)).fetchall()
            has_more = len(rows) > limit
            rows = rows[:limit]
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
            entries, total, has_more = [], 0, False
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
            "before_seq": before,
            "has_more": has_more,
            "next_before_seq": (entries[-1]["seq"]
                                if has_more and entries else None),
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
            kind: Optional[str] = Query(None),
            before_seq: Optional[int] = Query(None)) -> Dict[str, Any]:
        """Bridge journal rows, newest first. STRICTLY READ-ONLY:
        reads the journal DB directly through a read-only SQLite
        connection (see :func:`read_journal_rows`); it does not call
        ``status()`` and triggers no lazy expiry or other transition.
        ``limit`` defaults to 50 and is clamped to [1, 200]; ``kind``
        is an optional exact-match filter; ``before_seq`` is an
        optional cursor returning only rows with ``seq < before_seq``
        (pass the previous page's ``next_before_seq`` to walk older
        rows until ``has_more`` is false)."""
        clamped = max(1, min(int(limit), JOURNAL_MAX_LIMIT))
        return read_journal_rows(get_bridge().db_path, clamped, kind,
                                 before_seq=before_seq)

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
        rows = _journal_rows_by_kind(get_bridge().db_path, ("EXIT",),
                                     limit=PNL_EXIT_WINDOW)
        # Bridge risk counter, separately labeled: latest journaled
        # daily_pnl. It is NOT overnight/calendar profit (Dec 24,
        # 2026: +$97.50 carried across sessions).
        bridge_counter = None
        for r in reversed(rows):
            v = (r.get("entry") or {}).get("daily_pnl")
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                bridge_counter = float(v)
                break
        summary = pnl_session_summary(rows, on_date,
                                      bridge_counter=bridge_counter)
        # Additive disclosure: counters derive from the newest
        # PNL_EXIT_WINDOW EXIT rows; exits_considered is that
        # window's count, not an all-time total.
        summary["journal_window"] = {
            "kinds": ["EXIT"], "max_rows_per_kind": PNL_EXIT_WINDOW,
            "rows_read": len(rows)}
        return summary

    @router.get("/trade-markers")
    def paper_bridge_trade_markers(
            limit: int = Query(50)) -> Dict[str, Any]:
        """Historical chart markers traced to journal EXECUTION/EXIT
        rows by signal_id + seq (founder Dec 24, 2026). STRICTLY
        READ-ONLY. TP2 only when explicitly recorded; incomplete or
        unmatched records flagged, never invented."""
        rows = _journal_rows_by_kind(
            get_bridge().db_path, ("EXECUTION", "EXIT"),
            limit=TRADE_MARKER_KIND_WINDOW)
        markers = build_trade_markers(
            rows, limit=max(1, min(int(limit), 200)))
        # Additive disclosure: markers_total/complete counts cover
        # the newest TRADE_MARKER_KIND_WINDOW rows per kind.
        markers["journal_window"] = {
            "kinds": ["EXECUTION", "EXIT"],
            "max_rows_per_kind": TRADE_MARKER_KIND_WINDOW,
            "rows_read": len(rows)}
        return markers

    @router.get("/signal-alerts")
    def paper_bridge_signal_alerts(
            limit: int = Query(50)) -> Dict[str, Any]:
        """Visible paper signal feed (founder Dec 24, 2026: trades
        execute but no signals reach him). Journal-derived, STRICTLY
        READ-ONLY: EXECUTION/EXIT always alert, qualified-but-blocked
        rejections alert, routine NOT_QUALIFIED counted only.
        Discord status is boolean-only; webhook never exposed."""
        import os
        db_path = get_bridge().db_path
        # Bounded but exact: build_signal_alerts returns at most
        # 200 alerts, so the newest 200 rows of each alertable kind
        # (EXECUTION, EXIT, blocked REJECTION filtered in SQL)
        # contain every alert the unbounded read could return.
        rows = _journal_rows_by_kind(
            db_path, ("EXECUTION", "EXIT"),
            limit=SIGNAL_ALERT_KIND_WINDOW)
        rows += _journal_rows_by_kind(
            db_path, ("REJECTION",), limit=SIGNAL_ALERT_KIND_WINDOW,
            entry_reason_in=BLOCKED_REASONS)
        rows.sort(key=lambda r: r["seq"])
        configured = bool((os.environ.get("DISCORD_WEBHOOK_URL") or "").strip()
                          and "REPLACE" not in os.environ["DISCORD_WEBHOOK_URL"])
        alerts = build_signal_alerts(rows, limit=limit,
                                     discord_configured=configured)
        # Routine count keeps its exact all-time meaning via a
        # row-free SQL COUNT (see _routine_rejection_count).
        routine = _routine_rejection_count(db_path, BLOCKED_REASONS)
        if routine is not None:
            alerts["routine_rejections_not_alerted"] = routine
        return alerts

    # TradingView Paper route (founder Dec 24, 2026: connect the TV
    # Paper route to the dashboard). Default OFF; armed only by the
    # founder's own Render env flag (separate arm tap), secret
    # fail-closed. TV Paper has no inbound order API: a qualified
    # event executes in the dashboard paper bridge at the signal's
    # own levels under its paused/risk-approval gates (#178); no TV
    # price tape is ingested and no TradingView Paper fill occurs —
    # TV Paper remains a manual mirror from the phone alert.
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
            # Dec 28 founder order: qualified TV signal EXECUTES in
            # the dashboard paper bridge (signal levels only, no TV
            # price ingestion). All bridge gates still apply; the
            # outcome replaces the gate-only placeholder honestly.
            _tv_seen_ids.add(str(payload.get("event_id") or ""))
            result = execute_tv_signal(
                get_bridge(),
                event if isinstance(event, dict) else {}, payload)
            payload.update(result)
            _tv_recent_alerts.append({
                "event_id": payload.get("event_id"),
                "action": payload.get("action"),
                "entry": payload.get("entry"), "stop": payload.get("stop"),
                "tp1": payload.get("tp1"),
                "phone_alert": payload.get("phone_alert"),
                # Signal delivery is not a fill: record the actual
                # execution outcome beside the alert so recent_alerts
                # never implies a dashboard or TV Paper execution.
                "executed": payload.get("executed", False),
                "execution": payload.get("execution"),
                "reason": payload.get("reason"),
                "tv_paper_fill": False,
                "paper_only": True, "can_place_orders": False})
            del _tv_recent_alerts[:-20]
        return JSONResponse(status_code=code, content=payload)

    return router
