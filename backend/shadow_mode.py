"""Stage 1 shadow mode — engine side (Live-Execution Program).

Implements §3.1 of the founder-approved Stage 1 proposal (Dec 4,
2026): when the paper bridge reaches an APPROVED decision — the full
paper gate chain, including the §2A operational risk-approval gate,
has passed and the paper (simulated) execution has been booked — the
bridge ALSO emits a shadow order intent into a shadow journal that is
kept strictly separate from the paper journal. A host agent on the
founder's desktop polls for intents, re-checks them against its own
copy of the hard limits, forwards valid ones to the NinjaTrader AddOn
(Sim101 simulator ONLY), and reports simulated outcomes back through
the key-guarded ingest surface in :mod:`shadow_api`.

Hard boundaries (founder decisions, Stage 0 §7 — fixed inputs):

* ``SHADOW_MODE_ENABLED`` env flag, default OFF. With the flag off,
  nothing in this module is constructed, no file is created, and the
  paper system's behavior is byte-identical to before this module
  existed (proven by tests).
* Simulator only. Every intent carries ``target_account="Sim101"``
  and the store refuses to emit an intent naming any other account.
* This module NEVER calls the Stage 2 engine's order path, the
  (refusing) order stub, or any broker path. It writes intents and
  records reports — nothing else.
* The shadow journal is a SEPARATE SQLite database file from the
  paper bridge DB, so no shadow record can land in the paper journal
  and no paper record can land in the shadow journal.

Failure discipline: emission failures are raised to the bridge,
which journals them visibly in the paper journal as
``SHADOW_EMIT_FAILED`` — a shadow failure never breaks, blocks, or
alters a paper execution, and is never silent.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from zoneinfo import ZoneInfo

import signal_contract as sc

ET_ZONE = ZoneInfo("America/New_York")

#: Stage 1's only permitted order destination (founder decision,
#: Stage 0 §7 item 7: no brokerage account exists in Stage 1).
TARGET_ACCOUNT = "Sim101"

#: Founder-decided Stage 1 limits (Stage 0 §7, Dec 4, 2026). These
#: are the values the host agent syncs at session arm time; they are
#: never editable on the host.
DAILY_LOSS_LIMIT_DOLLARS = 600.00  # founder ruling Dec 17, 2026
MAX_TRADES_PER_DAY = 6
ENTRIES_CLOSE_ET = "15:15"        # no new entries after 15:15 ET
FLATTEN_DEADLINE_ET = "15:30"     # engine-side flatten deadline
HOST_HARD_FLATTEN_ET = "15:40"    # host/AddOn independent hard flatten

#: Paper-profile values carried verbatim (founder-approved Nov 21,
#: 2026; cap raised $200 -> $369 by founder decision, Dec 5, 2026):
#: 1 MNQ, $369 planned-risk cap incl. estimated fees/slippage.
PAPER_PROFILE_QTY = 1
PLANNED_RISK_CAP_DOLLARS = 369.00

#: An intent is single-use and short-lived: it dies unused seconds
#: after issue (design §2.2, hop [5]→[6]).
INTENT_TTL_SECONDS = 30

#: Report kinds the host agent may post back. Anything else is
#: rejected at ingest.
REPORT_KINDS = (
    "HEARTBEAT",        # host liveness / session state
    "INTENT_REFUSED",   # host re-check refused an intent
    "ACK",              # AddOn accepted the instruction
    "FILL",             # simulator entry fill (bracket attached)
    "BRACKET_ANOMALY",  # fill without an attached bracket — critical
    "EXIT",             # simulator position closed (stop/target/flatten)
    "REJECTION",        # simulator/platform rejected an order
    "FLATTEN",          # a flatten path fired (15:30 / 15:40 / kill)
    "KILL",             # a kill path fired on the host/AddOn side
    "ALARM",            # host/AddOn alarm (incl. non-sim account seen)
)


def shadow_enabled() -> bool:
    """The Stage 1 master flag. Default OFF."""
    return os.environ.get("SHADOW_MODE_ENABLED", "").strip().lower() in (
        "1", "true", "yes", "on")


def default_shadow_db_path(bridge_db_path: Optional[str] = None) -> str:
    """The shadow journal lives beside the paper bridge DB unless
    ``SHADOW_JOURNAL_DB`` overrides it — always a DIFFERENT file."""
    env = os.environ.get("SHADOW_JOURNAL_DB")
    if env:
        return env
    if bridge_db_path:
        return str(Path(bridge_db_path).with_name("shadow_journal.db"))
    return str(Path("shadow_journal.db"))


def session_limits() -> Dict[str, Any]:
    """The founder-decided limits, served to the host agent at arm
    time (design §3.4: synced from the cloud gate, never editable on
    the host)."""
    return {
        "target_account": TARGET_ACCOUNT,
        "symbol": "MNQ",
        "qty": PAPER_PROFILE_QTY,
        "strategy_scope": "STRATEGY_B_ONLY",
        "planned_risk_cap_dollars": PLANNED_RISK_CAP_DOLLARS,
        "daily_loss_limit_dollars": DAILY_LOSS_LIMIT_DOLLARS,
        "max_trades_per_day": MAX_TRADES_PER_DAY,
        "entries_close_et": ENTRIES_CLOSE_ET,
        "flatten_deadline_et": FLATTEN_DEADLINE_ET,
        "host_hard_flatten_et": HOST_HARD_FLATTEN_ET,
        "intent_ttl_seconds": INTENT_TTL_SECONDS,
    }


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def build_intent(*, record: Dict[str, Any], review: Optional[Dict[str, Any]],
                 risk: Dict[str, Any], order_entry: Dict[str, Any],
                 approval_record: Optional[Dict[str, Any]],
                 now: datetime) -> Dict[str, Any]:
    """Build one shadow order intent from an APPROVED paper decision.

    Pure function of the decision artifacts: the canonical record,
    the Analyst review, the bridge's full risk decision (the gate
    snapshot), the booked paper order entry, and the §2A approval
    record that authorized the execution (None for a test-scoped
    authorization). Raises ValueError on anything that cannot be a
    Stage 1 intent (non-B strategy, wrong size, missing exits) — the
    caller journals the failure; an intent is never half-built.
    """
    strategy_id = record.get("strategy_id")
    if strategy_id != sc.STRATEGY_B:
        raise ValueError(
            f"shadow intents are Strategy B only; got {strategy_id!r}")
    direction = (record.get("classification") or {}).get("classification")
    if direction not in ("LONG", "SHORT"):
        raise ValueError(f"shadow intent needs a direction; got {direction!r}")
    qty = risk.get("paper_profile_qty", PAPER_PROFILE_QTY)
    if qty != PAPER_PROFILE_QTY:
        raise ValueError(f"shadow intent qty must be 1; got {qty!r}")
    stop = risk.get("structural_stop")
    target = risk.get("target")
    entry_ref = risk.get("entry_reference")
    for name, value in (("structural_stop", stop), ("target", target),
                        ("entry_reference", entry_ref)):
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ValueError(f"shadow intent needs a numeric {name}")
    issued = now.astimezone(ET_ZONE)
    return {
        "intent_id": str(uuid.uuid4()),
        "kind": "SHADOW_ORDER_INTENT",
        "mode": "SHADOW",
        "stage": "STAGE_1",
        "target_account": TARGET_ACCOUNT,
        "signal_id": record["signal_id"],
        "strategy_id": strategy_id,
        "strategy_version": record.get("strategy_version"),
        "direction": direction,
        "action": "BUY" if direction == "LONG" else "SELL",
        "symbol": "MNQ",
        "qty": PAPER_PROFILE_QTY,
        "entry_reference": entry_ref,
        "paper_fill_price": order_entry.get("fill_price"),
        "structural_stop": stop,
        "target": target,
        "stop_ticks": risk.get("stop_ticks"),
        "target_ticks": risk.get("target_ticks"),
        "planned_risk": risk.get("planned_risk"),
        "gate_snapshot": {
            "risk_decision": risk,
            "analyst_disposition": (review or {}).get("disposition"),
            "risk_approval_check": risk.get("risk_approval_check"),
            "execution_authorization_basis":
                risk.get("execution_authorization_basis"),
            "approval_record": approval_record,
        },
        "limits": session_limits(),
        "issued_at": _iso(issued),
        "expires_at": _iso(issued + timedelta(seconds=INTENT_TTL_SECONDS)),
    }


class ShadowStore:
    """The shadow journal: intents + an append-only event stream, in
    its own SQLite file, serialized through one lock (the bridge's
    DR-26 lesson: FastAPI serves from threadpool threads, so the
    connection is created with ``check_same_thread=False`` and every
    access holds the lock)."""

    def __init__(self, db_path: str,
                 now_fn: Optional[Callable[[], datetime]] = None):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._now_fn = now_fn or (lambda: datetime.now(ET_ZONE))
        self._lock = threading.RLock()
        self._db = sqlite3.connect(db_path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._lock:
            self._db.executescript(
                """
                CREATE TABLE IF NOT EXISTS shadow_intents (
                    intent_id TEXT PRIMARY KEY,
                    signal_id TEXT NOT NULL UNIQUE,
                    ts TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    intent TEXT NOT NULL,
                    consumed_ts TEXT,
                    consumed_by TEXT,
                    outcome TEXT
                );
                CREATE TABLE IF NOT EXISTS shadow_events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    signal_id TEXT,
                    kind TEXT NOT NULL,
                    entry TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_shadow_events_signal
                    ON shadow_events(signal_id);
                """)
            self._db.commit()

    # -- internals ---------------------------------------------------------

    def _now(self) -> datetime:
        return self._now_fn().astimezone(ET_ZONE)

    def _event(self, kind: str, entry: Dict[str, Any]) -> Dict[str, Any]:
        self._db.execute(
            "INSERT INTO shadow_events (ts, signal_id, kind, entry)"
            " VALUES (?, ?, ?, ?)",
            (entry.get("ts") or _iso(self._now()),
             entry.get("signal_id"), kind, json.dumps(entry)))
        self._db.commit()
        return entry

    def _row_to_intent(self, row) -> Dict[str, Any]:
        intent = json.loads(row["intent"])
        intent["status"] = row["status"]
        if row["consumed_ts"]:
            intent["consumed_ts"] = row["consumed_ts"]
            intent["consumed_by"] = row["consumed_by"]
        if row["outcome"]:
            intent["outcome"] = json.loads(row["outcome"])
        return intent

    # -- emission ----------------------------------------------------------

    def emit_intent(self, intent: Dict[str, Any]) -> Dict[str, Any]:
        """Persist a built intent. Idempotent per signal_id: a second
        emission for the same signal returns the existing intent and
        journals nothing new (one signal → at most one intent, the
        paper bridge's own idempotency rule carried over)."""
        if intent.get("target_account") != TARGET_ACCOUNT:
            raise ValueError(
                "shadow intents may target the simulator only "
                f"({TARGET_ACCOUNT}); got {intent.get('target_account')!r}")
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM shadow_intents WHERE signal_id = ?",
                (intent["signal_id"],)).fetchone()
            if row is not None:
                return self._row_to_intent(row)
            self._db.execute(
                "INSERT INTO shadow_intents (intent_id, signal_id, ts,"
                " expires_at, status, intent) VALUES (?, ?, ?, ?,"
                " 'PENDING', ?)",
                (intent["intent_id"], intent["signal_id"],
                 intent["issued_at"], intent["expires_at"],
                 json.dumps(intent)))
            self._db.commit()
            self._event("SHADOW_INTENT", {
                "ts": _iso(self._now()), "signal_id": intent["signal_id"],
                "intent_id": intent["intent_id"],
                "action": "SHADOW_INTENT_EMITTED",
                "intent": intent})
            return intent

    def has_intent_for_signal(self, signal_id: Optional[str]) -> bool:
        if not signal_id:
            return False
        with self._lock:
            row = self._db.execute(
                "SELECT 1 FROM shadow_intents WHERE signal_id = ?",
                (signal_id,)).fetchone()
            return row is not None

    def get_intent(self, intent_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM shadow_intents WHERE intent_id = ?",
                (intent_id,)).fetchone()
            return self._row_to_intent(row) if row else None

    def pending_intents(self) -> List[Dict[str, Any]]:
        """Unexpired, unconsumed intents. Expired PENDING intents are
        transitioned to EXPIRED (and journaled) as they are passed —
        an intent that dies unused leaves a record, like the paper
        system's lazy approval expiry."""
        now = self._now()
        out: List[Dict[str, Any]] = []
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM shadow_intents WHERE status = 'PENDING'"
                " ORDER BY ts LIMIT 500").fetchall()
            for row in rows:
                expires = datetime.fromisoformat(row["expires_at"])
                if expires <= now:
                    self._db.execute(
                        "UPDATE shadow_intents SET status = 'EXPIRED'"
                        " WHERE intent_id = ?", (row["intent_id"],))
                    self._db.commit()
                    self._event("INTENT_EXPIRED", {
                        "ts": _iso(now), "signal_id": row["signal_id"],
                        "intent_id": row["intent_id"],
                        "action": "SHADOW_INTENT_EXPIRED_UNUSED"})
                else:
                    out.append(self._row_to_intent(row))
        return out

    def consume_intent(self, intent_id: str, host_id: str) -> Dict[str, Any]:
        """Single-use consumption. Exactly one consumer can win; a
        repeat, an expired intent, or an unknown id is refused and
        journaled — never silently ignored."""
        now = self._now()
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM shadow_intents WHERE intent_id = ?",
                (intent_id,)).fetchone()
            if row is None:
                return {"status": "REFUSED", "reason": "UNKNOWN_INTENT",
                        "intent_id": intent_id}
            if row["status"] == "CONSUMED":
                self._event("INTENT_CONSUME_REFUSED", {
                    "ts": _iso(now), "signal_id": row["signal_id"],
                    "intent_id": intent_id, "host_id": host_id,
                    "action": "SHADOW_INTENT_CONSUME_REFUSED",
                    "reason": "ALREADY_CONSUMED"})
                return {"status": "REFUSED", "reason": "ALREADY_CONSUMED",
                        "intent_id": intent_id}
            if row["status"] != "PENDING":
                return {"status": "REFUSED", "reason": row["status"],
                        "intent_id": intent_id}
            if datetime.fromisoformat(row["expires_at"]) <= now:
                self._db.execute(
                    "UPDATE shadow_intents SET status = 'EXPIRED'"
                    " WHERE intent_id = ?", (intent_id,))
                self._db.commit()
                self._event("INTENT_EXPIRED", {
                    "ts": _iso(now), "signal_id": row["signal_id"],
                    "intent_id": intent_id,
                    "action": "SHADOW_INTENT_EXPIRED_UNUSED"})
                return {"status": "REFUSED", "reason": "EXPIRED",
                        "intent_id": intent_id}
            self._db.execute(
                "UPDATE shadow_intents SET status = 'CONSUMED',"
                " consumed_ts = ?, consumed_by = ? WHERE intent_id = ?",
                (_iso(now), host_id, intent_id))
            self._db.commit()
            intent = self._row_to_intent(self._db.execute(
                "SELECT * FROM shadow_intents WHERE intent_id = ?",
                (intent_id,)).fetchone())
            self._event("INTENT_CONSUMED", {
                "ts": _iso(now), "signal_id": row["signal_id"],
                "intent_id": intent_id, "host_id": host_id,
                "action": "SHADOW_INTENT_CONSUMED"})
            return {"status": "CONSUMED", "intent": intent}

    # -- host reports --------------------------------------------------------

    def record_report(self, report: Dict[str, Any]) -> Dict[str, Any]:
        """Record one host/AddOn outcome report. Validation is strict:
        a known report kind, and — for every kind except HEARTBEAT —
        an intent that exists. A FILL/EXIT also settles the intent's
        outcome so the day-state (trades taken, realized shadow P&L)
        is derivable from the store alone."""
        kind = report.get("kind")
        if kind not in REPORT_KINDS:
            return {"status": "REJECTED", "reason": "UNKNOWN_REPORT_KIND",
                    "kind": kind}
        intent_id = report.get("intent_id")
        with self._lock:
            intent = None
            if kind != "HEARTBEAT":
                if not intent_id:
                    return {"status": "REJECTED",
                            "reason": "MISSING_INTENT_ID", "kind": kind}
                intent = self.get_intent(intent_id)
                if intent is None:
                    return {"status": "REJECTED",
                            "reason": "UNKNOWN_INTENT", "kind": kind}
            entry = {
                "ts": report.get("ts") or _iso(self._now()),
                "signal_id": (intent or {}).get("signal_id")
                or report.get("signal_id"),
                "intent_id": intent_id,
                "kind": kind,
                "host_id": report.get("host_id"),
                "action": f"SHADOW_REPORT_{kind}",
                "report": report,
            }
            self._event(f"REPORT_{kind}", entry)
            if intent is not None and kind in ("FILL", "EXIT",
                                               "REJECTION",
                                               "BRACKET_ANOMALY"):
                outcome = {"kind": kind, "ts": entry["ts"],
                           "report": report}
                self._db.execute(
                    "UPDATE shadow_intents SET outcome = ?"
                    " WHERE intent_id = ?",
                    (json.dumps(outcome), intent_id))
                self._db.commit()
            return {"status": "RECORDED", "kind": kind,
                    "intent_id": intent_id}

    def record_event(self, kind: str, entry: Dict[str, Any]) -> Dict[str, Any]:
        """Append a free-standing shadow event (e.g. the paper-exit
        observation the bridge mirrors for comparison)."""
        with self._lock:
            return self._event(kind, entry)

    # -- reads ---------------------------------------------------------------

    def events(self, limit: int = 50,
               kind: Optional[str] = None) -> Dict[str, Any]:
        limit = max(1, min(int(limit), 200))
        with self._lock:
            where = " WHERE kind = ?" if kind else ""
            params = (kind,) if kind else ()
            total = self._db.execute(
                f"SELECT COUNT(*) AS n FROM shadow_events{where}",
                params).fetchone()["n"]
            rows = self._db.execute(
                "SELECT seq, ts, signal_id, kind, entry FROM"
                f" shadow_events{where} ORDER BY seq DESC LIMIT ?",
                params + (limit,)).fetchall()
            return {"total": int(total), "entries": [
                {"seq": int(r["seq"]), "ts": r["ts"],
                 "signal_id": r["signal_id"], "kind": r["kind"],
                 "entry": json.loads(r["entry"])} for r in rows]}

    def counts(self) -> Dict[str, int]:
        with self._lock:
            rows = self._db.execute(
                "SELECT status, COUNT(*) AS n FROM shadow_intents"
                " GROUP BY status").fetchall()
            return {r["status"]: int(r["n"]) for r in rows}

    def close(self) -> None:
        with self._lock:
            self._db.close()
