"""TradingView Paper execution gate (Dec 24, 2026) — PAPER ONLY.

Honest route: TradingView Paper Trading exposes NO inbound API/webhook to
place orders in the TV Paper account. Pine strategy alerts POST outbound
to our backend; execution therefore happens in the dashboard paper bridge
(simulator), and the TV Paper account is a manual mirror Josue taps from
the phone alert. This module is the pure decision gate for that webhook:
default OFF, founder arm flag required, 1 MNQ, $369/trade, -$600/day,
stop never widened, dedup, stale refusal. It places no orders itself and
never touches live/Apex/Tradovate. can_place_orders stays False until a
separate founder arm tap wires it to the paper bridge.
"""
from __future__ import annotations
import hashlib, hmac
from typing import Any, Dict, Optional

MAX_RISK_USD = 369.0
DAILY_MAX_LOSS_USD = -600.0
MNQ_POINT_VALUE = 2.0  # $2 per point per MNQ contract
ALLOWED_ACTIONS = frozenset({"BUY", "SELL", "CLOSE"})
ALLOWED_SYMBOLS = frozenset({"MNQ", "MNQ1!", "CME_MINI:MNQ1!"})

def verify_secret(provided: Optional[str], expected: Optional[str]) -> bool:
    if not expected or not provided:
        return False
    return hmac.compare_digest(str(provided), str(expected))

def planned_risk_usd(entry: float, stop: float, qty: int = 1) -> float:
    return abs(entry - stop) * MNQ_POINT_VALUE * qty

def evaluate_tv_paper_event(event: Dict[str, Any], *, armed: bool,
    daily_pnl: float, open_qty: int, seen_ids: frozenset = frozenset(),
    now_ts: Optional[float] = None, max_age_s: float = 120.0) -> Dict[str, Any]:
    """Return decision dict; never executes. Reasons are explicit."""
    def deny(reason: str) -> Dict[str, Any]:
        return {"decision": "REJECTED", "reason": reason, "paper_only": True,
                "can_place_orders": False, "venue": "dashboard_paper_bridge",
                "tv_paper_mirror": "manual_tap_from_phone_alert"}
    if not armed:
        return deny("TV_PAPER_EXECUTION_NOT_ARMED")
    action = str(event.get("action") or "").upper()
    if action not in ALLOWED_ACTIONS:
        return deny("ACTION_NOT_ALLOWED")
    if str(event.get("symbol") or "") not in ALLOWED_SYMBOLS:
        return deny("SYMBOL_NOT_MNQ")
    if int(event.get("qty") or 1) != 1:
        return deny("QTY_MUST_BE_1_MNQ")
    eid = str(event.get("event_id") or "")
    if not eid:
        return deny("EVENT_ID_REQUIRED")
    if eid in seen_ids:
        return deny("DUPLICATE_EVENT")
    ts = event.get("ts")
    if now_ts is not None and isinstance(ts, (int, float)) and now_ts - float(ts) > max_age_s:
        return deny("STALE_EVENT")
    if daily_pnl <= DAILY_MAX_LOSS_USD:
        return deny("DAILY_MAX_LOSS_REACHED")
    if action in ("BUY", "SELL"):
        if open_qty != 0:
            return deny("POSITION_ALREADY_OPEN")
        entry, stop, tp = event.get("entry"), event.get("stop"), event.get("tp1")
        if not all(isinstance(v, (int, float)) for v in (entry, stop, tp)):
            return deny("ENTRY_STOP_TP1_REQUIRED")
        if planned_risk_usd(float(entry), float(stop)) > MAX_RISK_USD:
            return deny("RISK_CAP_369_EXCEEDED")
        if action == "BUY" and not (stop < entry < tp):
            return deny("LONG_LEVELS_INVALID")
        if action == "SELL" and not (tp < entry < stop):
            return deny("SHORT_LEVELS_INVALID")
    return {"decision": "QUALIFIED_PAPER", "reason": None, "action": action,
            "symbol": "MNQ", "qty": 1, "entry": event.get("entry"),
            "stop": event.get("stop"), "tp1": event.get("tp1"),
            "planned_risk_usd": (round(planned_risk_usd(float(event["entry"]), float(event["stop"])), 2)
                                 if action in ("BUY", "SELL") else None),
            "paper_only": True, "can_place_orders": False,
            "venue": "dashboard_paper_bridge",
            "tv_paper_mirror": "manual_tap_from_phone_alert",
            "event_id": eid}

def phone_alert_payload(decision: Dict[str, Any], *, discord_configured: bool) -> Dict[str, Any]:
    """EN/ES alert for every qualified/executed/exited paper trade."""
    a = decision.get("action") or "CLOSE"
    en = (f"PAPER {a} 1 MNQ entry {decision.get('entry')} stop {decision.get('stop')} "
          f"TP1 {decision.get('tp1')} risk ${decision.get('planned_risk_usd')} / $369. "
          f"Mirror in TradingView Paper manually. Not live.")
    es = (f"PAPER {a} 1 MNQ entrada {decision.get('entry')} stop {decision.get('stop')} "
          f"TP1 {decision.get('tp1')} riesgo ${decision.get('planned_risk_usd')} / $369. "
          f"Replica manual en TradingView Paper. No es live.")
    return {"en": en, "es": es, "discord_configured": bool(discord_configured),
            "discord_note": ("Discord ON" if discord_configured else
                "Discord OFF: founder sets DISCORD_WEBHOOK_URL on Render himself, never in chat"),
            "dashboard_note": "SignalAlertsPanel + browser Notification (dashboard/APK open)",
            "paper_only": True, "can_place_orders": False}
