"""TradingView alert -> dashboard PAPER execution (Dec 28, 2026).

Founder order Dec 28: dashboard gets signals from TradingView AND
executes paper trades, fixing the ~11m delayed Yahoo tape missing
setups. Signal ONLY: the Pine alert carries action + entry/stop/tp1
levels + timestamp; no TradingView price tape is ingested as a feed
(PRICE ingestion stays disabled, display-only Terms). The simulated
fill is the signal's own entry level through the paper bridge's
existing supplied-price seam, journaled SIMULATED.

Every existing gate still applies, in order: TV gate (secret
fail-closed, founder arm flag default OFF, MNQ qty 1, dedup, stale
120s, $369 cap, -$600 day, flat) then PaperBridge.execute_record
(qualification, Analyst, kill switch, automation_paused, one
position, $369 incl. fees/slippage, operational risk approval,
session windows). This module places no live order ever;
can_place_orders stays False (no broker). CLOSE alerts do not
execute here: exits run on the dashboard bracket (same stop/tp
levels) + time flatten; a TV CLOSE is journaled as an alert only
until a founder-approved close seam exists.
"""
from __future__ import annotations
import hashlib
from datetime import datetime, timezone
from typing import Any, Dict, Optional

def _iso(ts: Any) -> str:
    try:
        v = float(ts)
        if v > 1e11:
            v /= 1000.0
        return datetime.fromtimestamp(v, tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError):
        return datetime.now(timezone.utc).isoformat()

def build_tv_signal_record(event: Dict[str, Any],
                           decision: Dict[str, Any]) -> Dict[str, Any]:
    """Canonical Strategy B record from a QUALIFIED TV decision."""
    action = decision["action"]  # BUY | SELL
    direction = "LONG" if action == "BUY" else "SHORT"
    entry, stop, tp = (float(decision["entry"]), float(decision["stop"]),
                       float(decision["tp1"]))
    eid = str(decision.get("event_id") or "")
    return {
        "signal_id": hashlib.sha256(
            f"tv-paper:{eid}".encode()).hexdigest()[:32],
        "schema_version": "1.0",
        "instrument": "MNQ", "contract": "MNQ1!",
        "data_provider": "tradingview_alert",
        "data_source": "signal_only_no_price_ingestion",
        "data_timestamp": _iso(event.get("ts")),
        "received_timestamp": datetime.now(timezone.utc).isoformat(),
        "session": "TV_ALERT", "timeframe": "alert",
        "strategy_id": "STRATEGY_B",
        "strategy_version": "MQU-SB-001 v1.0",
        "environment": "PAPER",
        "source_event_id": eid,
        "idempotency_key": f"tv-paper:{eid}",
        "market_state": {
            "price": entry, "setup_mode": "BREAKOUT",
            "target_price": tp,
            "range_high": tp if direction == "LONG" else stop,
            "range_low": stop if direction == "LONG" else tp,
            "source": "tradingview_pine_alert_levels_only",
        },
        "classification": {
            "classification": direction,
            "qualification_status": "qualified",
            "rejection_status": None, "gate_results": {},
            "qualification_reasons": [
                "TradingView Pine EMA8/EMA21+VWAP confirmed-bar alert; "
                "TV gate qualified (secret/arm/dedup/stale/$369/-$600)"],
            "rejection_reasons": [], "missing_data_reasons": [],
            "stale_data_reasons": [],
        },
        "risk": {
            "proposed_entry": entry, "structural_stop": stop,
            "target": tp,
            "stop_distance_points": abs(entry - stop),
            "reward_risk": (abs(tp - entry) / abs(entry - stop)
                            if entry != stop else None),
            "quantity": None, "max_simulated_exposure": None,
            "risk_config_version": "UNAPPROVED-v0",
            "risk_approval_status": "UNAPPROVED",
            "exit_conditions": "bracket stop/tp1 from Pine levels; "
                               "time flatten per session window",
        },
        "ai_explanation": {
            "analyst_disposition": None, "explanation": None,
            "supporting_evidence_refs": [], "contradictory_evidence": [],
            "data_limitations": [
                "Signal levels only; no TradingView price ingestion. "
                "Pine EMA cross is not the 15m boundary+engulfing rule."],
            "provider_metadata": {"provider": None, "model": None,
                                  "connected": False},
            "explanation_source":
                "DETERMINISTIC_FALLBACK — PROVIDER_NOT_CONNECTED",
            "review_status": "UNREVIEWED",
        },
        "persistence_status": "NOT_PERSISTED",
    }

def execute_tv_signal(bridge: Any, event: Dict[str, Any],
                      decision: Dict[str, Any]) -> Dict[str, Any]:
    """Execute a QUALIFIED BUY/SELL in the paper bridge. Never raises
    for a gate rejection; the bridge journals every outcome."""
    if decision.get("decision") != "QUALIFIED_PAPER":
        return {"executed": False, "execution": "NOT_EXECUTED_REJECTED"}
    if decision.get("action") == "CLOSE":
        return {"executed": False,
                "execution": "NOT_EXECUTED_CLOSE_ALERT_ONLY",
                "note": "Exits run on dashboard bracket + time flatten; "
                        "TV CLOSE does not flatten the bridge."}
    record = build_tv_signal_record(event, decision)
    try:
        outcome = bridge.execute_record(record)
    except Exception as exc:  # malformed record / engine fault: report
        return {"executed": False, "execution": "NOT_EXECUTED_ERROR",
                "reason": f"{type(exc).__name__}: {exc}",
                "signal_id": record["signal_id"]}
    status = str(outcome.get("status") or "")
    return {
        "executed": status in ("EXECUTED", "EXECUTED_JOURNAL_FAILED"),
        "execution": ("PAPER_EXECUTED" if status == "EXECUTED"
                      else status or "NOT_EXECUTED_REJECTED"),
        "reason": outcome.get("reason"),
        "signal_id": record["signal_id"],
        "paper_only": True, "can_place_orders": False,
    }
