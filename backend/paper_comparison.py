"""Dashboard paper vs NinjaTrader Sim101 vs TradingView reference comparison.

Paper-only, read-only reconciliation. Never places orders.
- TradingView: human-read reference only (PR #119: webhook auto-execution
  disabled, HTTP 410). TV CME data is for the founder's eyes, never ingested;
  reference prices here must be founder-entered/observed values, labeled.
- NinjaTrader: Sim101 only. Any other account is refused.
- Dashboard: journal is source of truth (entry/stop/TP/exit/P&L traceable).
"""
from __future__ import annotations

SIM101 = "Sim101"
PER_TRADE_CAP = 369.0
DAILY_MAX_LOSS = -600.0
TICK = 0.25
MNQ_TICK_VALUE = 0.50


def guard_sim101(account: str) -> dict:
    if account != SIM101:
        return {"ok": False, "reason": "WRONG_ACCOUNT_REFUSED",
                "detail": f"account {account!r} refused; Sim101 only, no live path"}
    return {"ok": True, "account": SIM101, "live_orders": False}


def _diff(a, b):
    if a is None or b is None:
        return None
    return round(float(a) - float(b), 4)


def compare_trade(dashboard: dict, sim101: dict | None = None,
                  tv_reference: dict | None = None) -> dict:
    """Reconcile one trade. dashboard/sim101 keys: signal_id, direction,
    entry, stop, tp1, tp2, exit, pnl. tv_reference: founder-observed
    {entry, exit, observed_at_et, source:'founder_eyes'} only."""
    flags = []
    if sim101 is not None:
        g = guard_sim101(sim101.get("account", ""))
        if not g["ok"]:
            return {"signal_id": dashboard.get("signal_id"), "status": "REFUSED",
                    "flags": [g["reason"]], "can_place_orders": False}
        if sim101.get("signal_id") != dashboard.get("signal_id"):
            flags.append("SIGNAL_ID_MISMATCH")
    row = {"signal_id": dashboard.get("signal_id"),
           "direction": dashboard.get("direction"),
           "dashboard": {k: dashboard.get(k) for k in
                         ("entry", "stop", "tp1", "tp2", "exit", "pnl")},
           "sim101": None, "tv_reference": None, "flags": flags,
           "can_place_orders": False}
    if dashboard.get("tp2") is None:
        flags.append("TP2_NOT_RECORDED")  # never invent TP2
    if sim101 is None:
        flags.append("SIM101_FILL_MISSING")
    else:
        row["sim101"] = {k: sim101.get(k) for k in
                         ("entry", "stop", "tp1", "tp2", "exit", "pnl")}
        row["entry_diff_ticks"] = (None if _diff(sim101.get("entry"), dashboard.get("entry")) is None
                                   else _diff(sim101["entry"], dashboard["entry"]) / TICK)
        row["exit_diff_ticks"] = (None if _diff(sim101.get("exit"), dashboard.get("exit")) is None
                                  else _diff(sim101["exit"], dashboard["exit"]) / TICK)
        row["pnl_diff"] = _diff(sim101.get("pnl"), dashboard.get("pnl"))
        for f in ("stop", "tp1"):
            if _diff(sim101.get(f), dashboard.get(f)) not in (None, 0.0):
                flags.append(f"{f.upper()}_MISMATCH")
    if tv_reference is not None:
        if tv_reference.get("source") != "founder_eyes":
            flags.append("TV_REFERENCE_SOURCE_UNLABELED")
        row["tv_reference"] = {"entry": tv_reference.get("entry"),
                               "exit": tv_reference.get("exit"),
                               "observed_at_et": tv_reference.get("observed_at_et"),
                               "label": "TradingView human reference only; not ingested, not execution"}
        row["tv_entry_diff_ticks"] = (None if _diff(tv_reference.get("entry"), dashboard.get("entry")) is None
                                      else _diff(tv_reference["entry"], dashboard["entry"]) / TICK)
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
