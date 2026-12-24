"""Journal-derived P&L session counters (founder directive Dec 23, 2026).

Regression fixed: the dashboard showed ONE shared ``daily_pnl`` counter
for the day session and the overnight/evening session combined, and
rehydration restored the latest journal value regardless of its session
date — so Dec 23 read as a single merged/stale number instead of
day +$39.50 (6 trades, 4W/2L), overnight -$74.00, calendar -$34.50.

This module derives every counter from the execution journal's EXIT
rows at read time. Nothing is kept in memory, so deploys/restarts
cannot lose, duplicate, or incorrectly reset a counter; a
SESSION_RESET row never erases history here (it only zeroes the
operator risk counter elsewhere). Duplicate EXIT rows for the same
signal are counted once.

Approved session boundaries (America/New_York, founder rulings):
  day session      entries to 15:15 ET, flatten 15:30 ET
  evening session  18:00 ET to last entry 03:45 ET, flatten 04:00 ET
An exit stamped exactly 04:00 ET is the evening flatten and belongs
to the overnight session that started the previous evening; it still
counts on its ET calendar date. Paper only: 1 MNQ, $369/trade,
-$600 daily max loss. This module places no orders and changes no risk.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
DAY_FLATTEN_ET = time(15, 30)
EVENING_OPEN_ET = time(18, 0)
EVENING_FLATTEN_ET = time(4, 0)

LIMITS = {"paper_only": True, "can_place_orders": False,
          "contracts": 1, "max_planned_risk_per_trade": 369,
          "daily_max_loss": -600}


def _to_et(stamp: Any) -> Optional[datetime]:
    if isinstance(stamp, datetime):
        dt = stamp
    elif isinstance(stamp, (int, float)) and not isinstance(stamp, bool):
        dt = datetime.fromtimestamp(stamp, tz=timezone.utc)
    elif isinstance(stamp, str) and stamp.strip():
        text = stamp.strip().replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            return None
    else:
        return None
    if dt.tzinfo is None:  # journal stamps are UTC when naive
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ET)


def classify_exit_et(et: datetime) -> Dict[str, Any]:
    """Bucket one exit instant: day vs overnight + session date.

    Overnight window is [18:00, 04:00] ET inclusive of the 04:00
    flatten; its session date is the evening it started. Everything
    else is the day session of its own ET date (a late exit after
    the 15:30 flatten is flagged, never silently re-bucketed)."""
    t = et.time()
    if t >= EVENING_OPEN_ET:
        return {"bucket": "overnight", "session_date": et.date(),
                "late_day_exit": False}
    if t <= EVENING_FLATTEN_ET:
        return {"bucket": "overnight",
                "session_date": et.date() - timedelta(days=1),
                "late_day_exit": False}
    return {"bucket": "day", "session_date": et.date(),
            "late_day_exit": t > DAY_FLATTEN_ET}


def _recorded_attribution(entry: Dict[str, Any],
                          et: datetime) -> Optional[Dict[str, Any]]:
    """Session attribution recorded by the bridge itself wins over
    the exit clock: a delayed 04:00 flatten stamped 04:00:09 ET (or
    a restart-recovery LATE_EXIT_EXCEPTION hours later) still belongs
    to the overnight session that started the prior evening, and a
    delayed 15:30 flatten to that day session. Dec 24, 2026 live
    proof: the 04:00:09 ET TIME_EXIT carried
    time_exit.session_date=2026-12-23 / deadline 04:00 ET, yet the
    clock-only bucket put it in the Dec 24 day session."""
    for block_name in ("time_exit", "late_exit_exception", "recovery"):
        block = entry.get(block_name)
        if not isinstance(block, dict):
            continue
        sess = block.get("session_date")
        deadline = _to_et(block.get("deadline_et")
                          or block.get("deadline"))
        if not sess or deadline is None:
            continue
        try:
            sess_date = date.fromisoformat(str(sess)[:10])
        except ValueError:
            continue
        if deadline.time() <= EVENING_FLATTEN_ET:
            return {"bucket": "overnight", "session_date": sess_date,
                    "late_day_exit": False,
                    "attribution": "recorded_deadline"}
        return {"bucket": "day", "session_date": sess_date,
                "late_day_exit": et > deadline,
                "attribution": "recorded_deadline"}
    reason = str(entry.get("exit_reason")
                 or entry.get("order_type") or "").upper()
    if reason in ("TIME_EXIT", "LATE_EXIT_EXCEPTION"):
        t = et.time()
        # Flatten stamped minutes after the deadline, no recorded
        # block (older rows): grace window, never a new session.
        if EVENING_FLATTEN_ET < t <= time(5, 30):
            return {"bucket": "overnight",
                    "session_date": et.date() - timedelta(days=1),
                    "late_day_exit": False,
                    "attribution": "flatten_grace"}
        if DAY_FLATTEN_ET < t < EVENING_OPEN_ET:
            return {"bucket": "day", "session_date": et.date(),
                    "late_day_exit": True,
                    "attribution": "flatten_grace"}
    return None


def _exit_rows(rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Normalize journal rows (API shape {kind, ts, signal_id, entry}
    or flat entry shape) to deduped {et, pnl, signal_id} exits."""
    seen = set()
    out: List[Dict[str, Any]] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        entry = row.get("entry") if isinstance(row.get("entry"), dict) else row
        kind = str(row.get("kind") or entry.get("action") or "").upper()
        pnl = entry.get("exit_pnl", entry.get("realized_pnl",
                                               entry.get("pnl")))
        if not isinstance(pnl, (int, float)) or isinstance(pnl, bool):
            continue
        if "EXIT" not in kind and entry.get("exit_reason") is None:
            continue
        et = _to_et(entry.get("ts") or row.get("ts")
                    or entry.get("timestamp") or row.get("timestamp"))
        if et is None:
            continue
        signal_id = (row.get("signal_id")
                     or (entry.get("bridge") or {}).get("signal_id")
                     or entry.get("signal_id"))
        key = (signal_id, et.isoformat(), round(float(pnl), 2)) \
            if signal_id else (entry.get("id") or et.isoformat(),
                               round(float(pnl), 2))
        if key in seen:  # duplicate journaling never double-counts
            continue
        seen.add(key)
        cls = _recorded_attribution(entry, et) or {
            **classify_exit_et(et), "attribution": "exit_clock"}
        out.append({"et": et, "pnl": round(float(pnl), 2),
                    "signal_id": signal_id, **cls})
    return out


def _stats(exits: List[Dict[str, Any]]) -> Dict[str, Any]:
    pnl = round(sum(e["pnl"] for e in exits), 2)
    wins = sum(1 for e in exits if e["pnl"] > 0)
    return {"trades": len(exits), "exits": len(exits),
            "wins": wins,
            "losses": sum(1 for e in exits if e["pnl"] < 0),
            "flat": sum(1 for e in exits if e["pnl"] == 0),
            "win_rate": (round(wins / len(exits), 4)
                         if exits else None),
            "pnl": pnl}


def pnl_session_summary(rows: Iterable[Dict[str, Any]],
                        on_date: Optional[date] = None,
                        bridge_counter: Optional[float] = None,
                        bridge_trades: Optional[int] = None
                        ) -> Dict[str, Any]:
    """Day / overnight / calendar counters for one ET date.

    ``overnight`` is the session that ENDED that morning (started the
    previous evening — the Dec 23 04:00 -$74.00 flatten);
    ``overnight_starting`` is the session beginning that evening.
    ``calendar`` is every exit stamped on that ET calendar date, so
    calendar == overnight-ending-that-morning (04:00 flatten incl.)
    + day + overnight-starting-before-midnight, by construction."""
    exits = _exit_rows(rows)
    day_date = on_date or datetime.now(ET).date()
    prev = day_date - timedelta(days=1)
    day = [e for e in exits if e["bucket"] == "day"
           and e["session_date"] == day_date]
    over_end = [e for e in exits if e["bucket"] == "overnight"
                and e["session_date"] == prev]
    over_start = [e for e in exits if e["bucket"] == "overnight"
                  and e["session_date"] == day_date]
    calendar = [e for e in exits if e["et"].date() == day_date]
    return {
        "surface": "pnl_sessions",
        "environment": "PAPER",
        "source": "execution_journal_exit_rows",
        "timezone": "America/New_York",
        "date_et": day_date.isoformat(),
        "boundaries_et": {"day_last_entry": "15:15", "day_flatten": "15:30",
                          "evening_open": "18:00",
                          "evening_last_entry": "03:45",
                          "evening_flatten": "04:00"},
        "day_session": {**_stats(day), "session_date": day_date.isoformat(),
                        "late_exits": sum(1 for e in day
                                          if e["late_day_exit"])},
        "overnight_session": {**_stats(over_end),
                              "session_date": prev.isoformat(),
                              "ended_et": f"{day_date.isoformat()} 04:00"},
        "overnight_starting": {**_stats(over_start),
                               "session_date": day_date.isoformat()},
        "calendar_day": {**_stats(calendar), "date": day_date.isoformat()},
        "bridge_risk_counter": {
            "value": (round(float(bridge_counter), 2)
                      if isinstance(bridge_counter, (int, float))
                      and not isinstance(bridge_counter, bool)
                      else None),
            "trades_counter": bridge_trades,
            "label": "Bridge risk counter (operator daily_pnl)",
            "note": ("Existing bridge risk counter only — NOT "
                     "overnight-session or calendar-day profit. "
                     "It can carry a prior session and its trades "
                     "counter resets on restart (Dec 24, 2026: "
                     "+$97.50 preserved, trades 10 -> 0); the "
                     "journal counters above are the session "
                     "truth."),
            "is_session_profit": False,
        },
        "exits_considered": len(exits),
        "derived_from_journal": True,
        "survives_restart": True,
        **LIMITS,
    }
