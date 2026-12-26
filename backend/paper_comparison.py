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
"""
from __future__ import annotations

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
        if (sim101.get("direction") is not None
                and sim101.get("direction") != dashboard.get("direction")):
            flags.append("DIRECTION_MISMATCH")
    row = {"signal_id": dashboard.get("signal_id"),
           "direction": dashboard.get("direction"),
           "dashboard": {k: dashboard.get(k) for k in
                         ("entry", "stop", "tp1", "tp2", "exit", "pnl")},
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
                         ("entry", "stop", "tp1", "tp2", "exit", "pnl")}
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
    if tv_reference is not None:
        if tv_reference.get("source") != "founder_eyes":
            flags.append("TV_REFERENCE_SOURCE_UNLABELED")
        row["tv_reference"] = {"entry": tv_reference.get("entry"),
                               "exit": tv_reference.get("exit"),
                               "observed_at_et": tv_reference.get("observed_at_et"),
                               "label": "TradingView human reference only; not ingested, not execution"}
        for f in ("entry", "exit"):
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
