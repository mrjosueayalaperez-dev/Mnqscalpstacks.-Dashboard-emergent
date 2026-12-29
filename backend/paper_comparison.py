"""Dashboard paper vs NinjaTrader Sim101 vs TradingView reference comparison.

Paper-only, read-only reconciliation. Never places orders.
- TradingView: human-read reference only (PR #119: webhook auto-execution
  disabled, HTTP 410). TV CME data is for the founder's eyes, never ingested;
  reference prices here must be founder-entered/observed values, labeled.
- NinjaTrader: Sim101 only. Any other account is refused.
- Dashboard: journal is source of truth (entry/stop/TP/exit/P&L traceable).

MATCH means every reconciled field was present on both sides and agreed
within tolerance. A computed diff that is never flagged is not a match:
entry/exit fills differing by more than MAX_FILL_DIFF_TICKS (e.g. the
4-tick case, 1.00 pt on MNQ), any stop/TP1/TP2 disagreement, a P&L diff
beyond MAX_PNL_DIFF, a missing fill/field, or an excessive TradingView
reference diff all force REVIEW. Missing data is flagged, never treated
as agreement.

Dec 28, 2026 (Priority Repair, three-way honesty):
- MATCH now requires all three legs. Previously tv_reference=None
  produced no flag, so a dashboard-vs-Sim101 pair could read MATCH
  with no TradingView leg at all -- a manufactured three-way match.
  Missing TV leg / TV entry / TV exit now flag REVIEW.
- Extended fields are reconciled when either side supplies them:
  qty (position size), exit_reason, entry/exit timestamps (diff in
  seconds, tolerance MAX_TIME_DIFF_SECONDS), and fees. A field present
  on one side and missing on the other flags REVIEW; absent on both
  sides it is simply not reconciled (and not claimed).
- Sim101 direction missing now flags (previously only a present-but-
  different direction flagged).
"""
from __future__ import annotations

from datetime import datetime, timezone

SIM101 = "Sim101"
PER_TRADE_CAP = 369.0
DAILY_MAX_LOSS = -600.0
TICK = 0.25
MNQ_TICK_VALUE = 0.50
# One tick of fill slippage on entry or exit is normal paper-vs-sim noise
# (existing fixture: +1 tick entry, -$0.50 P&L). Anything beyond that is
# excessive and must be reviewed, not labeled MATCH.
MAX_FILL_DIFF_TICKS = 1.0
# Entry and exit can each slip one tick against the journal, so P&L may
# legitimately differ by up to 2 ticks' value ($1.00 on 1 MNQ).
MAX_PNL_DIFF = 2 * MNQ_TICK_VALUE
# Journal timestamps come off a delayed tape; Sim101 fills are stamped
# by NinjaTrader. Three minutes covers tape delay + clock skew without
# letting a different trade's fill pass as the same trade.
MAX_TIME_DIFF_SECONDS = 180.0
PRICE_FIELDS = ("entry", "stop", "tp1", "tp2", "exit")


def guard_sim101(account: str) -> dict:
    if account != SIM101:
        return {"ok": False, "reason": "WRONG_ACCOUNT_REFUSED",
                "detail": f"account {account!r} refused; Sim101 only, no live path"}
    return {"ok": True, "account": SIM101, "live_orders": False}


def _diff(a, b):
    if a is None or b is None:
        return None
    return round(float(a) - float(b), 4)


def _diff_ticks(a, b):
    d = _diff(a, b)
    return None if d is None else d / TICK


def _parse_ts(value):
    """ISO-8601 string or epoch seconds -> aware datetime, else None."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _time_diff_seconds(a, b):
    da, db = _parse_ts(a), _parse_ts(b)
    if da is None or db is None:
        return None
    return round((da - db).total_seconds(), 3)


def compare_trade(dashboard: dict, sim101: dict | None = None,
                  tv_reference: dict | None = None) -> dict:
    """Reconcile one trade across all three legs.

    dashboard/sim101 keys: signal_id, direction, entry, stop, tp1, tp2,
    exit, pnl; optional qty, exit_reason, entry_time, exit_time, fees.
    tv_reference: founder-observed {entry, exit, observed_at_et,
    source:'founder_eyes'} only. MATCH requires the TV leg present.
    """
    flags = []
    if sim101 is not None:
        g = guard_sim101(sim101.get("account", ""))
        if not g["ok"]:
            return {"signal_id": dashboard.get("signal_id"), "status": "REFUSED",
                    "flags": [g["reason"]], "can_place_orders": False}
        if sim101.get("signal_id") != dashboard.get("signal_id"):
            flags.append("SIGNAL_ID_MISMATCH")
        if sim101.get("direction") is None:
            flags.append("SIM101_DIRECTION_MISSING")
        elif sim101.get("direction") != dashboard.get("direction"):
            flags.append("DIRECTION_MISMATCH")
    row = {"signal_id": dashboard.get("signal_id"),
           "direction": dashboard.get("direction"),
           "dashboard": {k: dashboard.get(k) for k in
                         ("entry", "stop", "tp1", "tp2", "exit", "pnl",
                          "qty", "exit_reason", "entry_time", "exit_time",
                          "fees")},
           "sim101": None, "tv_reference": None, "flags": flags,
           "can_place_orders": False}
    # Dashboard side must itself be complete to reconcile against; a
    # missing journal field is unverifiable, never agreement.
    for f in PRICE_FIELDS + ("pnl",):
        if dashboard.get(f) is None:
            flags.append("TP2_NOT_RECORDED" if f == "tp2"
                         else f"DASHBOARD_{f.upper()}_MISSING")
    if sim101 is None:
        flags.append("SIM101_FILL_MISSING")
    else:
        row["sim101"] = {k: sim101.get(k) for k in
                         ("entry", "stop", "tp1", "tp2", "exit", "pnl",
                          "qty", "exit_reason", "entry_time", "exit_time",
                          "fees")}
        for f in PRICE_FIELDS:
            row[f"{f}_diff_ticks"] = _diff_ticks(sim101.get(f), dashboard.get(f))
            if sim101.get(f) is None:
                flags.append(f"SIM101_{f.upper()}_MISSING")
        row["pnl_diff"] = _diff(sim101.get("pnl"), dashboard.get("pnl"))
        if sim101.get("pnl") is None:
            flags.append("SIM101_PNL_MISSING")
        # Fill prices: excessive slippage vs the journal is REVIEW.
        for f in ("entry", "exit"):
            d = row[f"{f}_diff_ticks"]
            if d is not None and abs(d) > MAX_FILL_DIFF_TICKS:
                flags.append(f"{f.upper()}_DIFF_EXCESSIVE")
        # Bracket levels are planned prices, not fills: exact agreement.
        for f in ("stop", "tp1", "tp2"):
            if _diff(sim101.get(f), dashboard.get(f)) not in (None, 0.0):
                flags.append(f"{f.upper()}_MISMATCH")
        if row["pnl_diff"] is not None and abs(row["pnl_diff"]) > MAX_PNL_DIFF:
            flags.append("PNL_DIFF_EXCESSIVE")
        # Extended fields: reconciled when either side supplies them.
        for f in ("qty", "exit_reason"):
            dv, sv = dashboard.get(f), sim101.get(f)
            if dv is None and sv is None:
                continue
            if dv is None:
                flags.append(f"DASHBOARD_{f.upper()}_MISSING")
            elif sv is None:
                flags.append(f"SIM101_{f.upper()}_MISSING")
            elif sv != dv:
                flags.append(f"{f.upper()}_MISMATCH")
        for f in ("entry_time", "exit_time"):
            dv, sv = dashboard.get(f), sim101.get(f)
            if dv is None and sv is None:
                continue
            if dv is None:
                flags.append(f"DASHBOARD_{f.upper()}_MISSING")
                continue
            if sv is None:
                flags.append(f"SIM101_{f.upper()}_MISSING")
                continue
            d = _time_diff_seconds(sv, dv)
            row[f"{f}_diff_seconds"] = d
            if d is None:
                flags.append(f"{f.upper()}_UNPARSEABLE")
            elif abs(d) > MAX_TIME_DIFF_SECONDS:
                flags.append(f"{f.upper()}_DIFF_EXCESSIVE")
        dv, sv = dashboard.get("fees"), sim101.get("fees")
        if dv is not None or sv is not None:
            row["fees_diff"] = _diff(sv, dv)
            if dv is None:
                flags.append("DASHBOARD_FEES_MISSING")
            elif sv is None:
                flags.append("SIM101_FEES_MISSING")
            elif abs(row["fees_diff"]) > 0.01:
                flags.append("FEES_MISMATCH")
    if tv_reference is None:
        # Three-way means three legs: no TV observation, no MATCH.
        flags.append("TV_REFERENCE_MISSING")
    else:
        if tv_reference.get("source") != "founder_eyes":
            flags.append("TV_REFERENCE_SOURCE_UNLABELED")
        row["tv_reference"] = {"entry": tv_reference.get("entry"),
                               "exit": tv_reference.get("exit"),
                               "observed_at_et": tv_reference.get("observed_at_et"),
                               "label": "TradingView human reference only; not ingested, not execution"}
        for f in ("entry", "exit"):
            if tv_reference.get(f) is None:
                flags.append(f"TV_{f.upper()}_MISSING")
            row[f"tv_{f}_diff_ticks"] = _diff_ticks(tv_reference.get(f),
                                                    dashboard.get(f))
            d = row[f"tv_{f}_diff_ticks"]
            if d is not None and abs(d) > MAX_FILL_DIFF_TICKS:
                flags.append(f"TV_{f.upper()}_DIFF_EXCESSIVE")
    row["status"] = "MATCH" if not flags else "REVIEW"
    return row


def signal_alert(trade: dict, event: str) -> dict:
    """One alert payload per qualified/executed/exited/rejected paper trade,
    for the dashboard signal feed (coordinate with signal-alerts work;
    this only defines the payload, delivery is that system's job)."""
    assert event in ("QUALIFIED", "EXECUTED", "EXITED", "REJECTED")
    d = trade.get("direction") or ""
    return {"event": event, "signal_id": trade.get("signal_id"),
            "en": f"PAPER {event}: {d} MNQ entry {trade.get('entry')} stop {trade.get('stop')} "
                  f"TP1 {trade.get('tp1')} exit {trade.get('exit')} P&L {trade.get('pnl')}",
            "es": f"PAPER {event}: {d} MNQ entrada {trade.get('entry')} stop {trade.get('stop')} "
                  f"TP1 {trade.get('tp1')} salida {trade.get('exit')} P&L {trade.get('pnl')}",
            "paper_only": True, "can_place_orders": False}
