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
import hashlib, hmac, math, time
from typing import Any, Dict, Optional

MAX_RISK_USD = 369.0
DAILY_MAX_LOSS_USD = -600.0
MNQ_POINT_VALUE = 2.0  # $2 per point per MNQ contract
ALLOWED_ACTIONS = frozenset({"BUY", "SELL", "CLOSE"})
ALLOWED_SYMBOLS = frozenset({"MNQ", "MNQ1!", "CME_MINI:MNQ1!"})

def verify_secret(provided: Optional[str], expected: Optional[str]) -> bool:
    # Fail closed on any non-string; compare as UTF-8 bytes so a
    # non-ASCII secret cannot raise TypeError (500) in compare_digest.
    if not isinstance(provided, str) or not isinstance(expected, str):
        return False
    if not expected or not provided:
        return False
    return hmac.compare_digest(provided.encode("utf-8"),
                               expected.encode("utf-8"))

def _finite_number(v: Any) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(float(v)))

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
    qty = event.get("qty", 1)
    # Strict: 1.9 must not truncate to 1, "1"/[1]/True are not qty 1.
    if isinstance(qty, bool) or not isinstance(qty, (int, float)) \
            or not math.isfinite(float(qty)) or float(qty) != 1.0:
        return deny("QTY_MUST_BE_1_MNQ")
    eid = str(event.get("event_id") or "")
    if not eid:
        return deny("EVENT_ID_REQUIRED")
    if eid in seen_ids:
        return deny("DUPLICATE_EVENT")
    ts = event.get("ts")
    if now_ts is not None:
        # Fail closed: a missing/non-numeric ts used to bypass the
        # stale check entirely (the Pine alert sent no ts at all).
        # NaN is a float but every comparison with it is False, so a
        # bare type check waved ts=NaN past stale AND future checks.
        if not _finite_number(ts):
            return deny("TS_REQUIRED")
        ts_s = float(ts) / 1000.0 if float(ts) > 1e11 else float(ts)
        if now_ts - ts_s > max_age_s:
            return deny("STALE_EVENT")
        if ts_s - now_ts > max_age_s:
            return deny("FUTURE_EVENT")
    if daily_pnl <= DAILY_MAX_LOSS_USD:
        return deny("DAILY_MAX_LOSS_REACHED")
    if action in ("BUY", "SELL"):
        if open_qty != 0:
            return deny("POSITION_ALREADY_OPEN")
        entry, stop, tp = event.get("entry"), event.get("stop"), event.get("tp1")
        if not all(_finite_number(v) for v in (entry, stop, tp)):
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
          f"Dashboard signal only, not a TradingView Paper fill; "
          f"mirror in TradingView Paper manually. Not live.")
    es = (f"PAPER {a} 1 MNQ entrada {decision.get('entry')} stop {decision.get('stop')} "
          f"TP1 {decision.get('tp1')} riesgo ${decision.get('planned_risk_usd')} / $369. "
          f"Solo senal del dashboard, no es un fill de TradingView "
          f"Paper; replica manual en TradingView Paper. No es live.")
    return {"en": en, "es": es, "discord_configured": bool(discord_configured),
            "discord_note": ("Discord ON" if discord_configured else
                "Discord OFF: founder sets DISCORD_WEBHOOK_URL on Render himself, never in chat"),
            "dashboard_note": "SignalAlertsPanel + browser Notification (dashboard/APK open)",
            "paper_only": True, "can_place_orders": False}

# --- Route wiring helpers (Dec 24, 2026, founder order: connect the
# TradingView Paper route to the dashboard). Pure functions: the API
# layer supplies env + bridge status; nothing here executes, journals,
# or touches a broker. Execution stays with the dashboard Strategy B
# pipeline under its own paused/risk-approval gates; a qualified TV
# event produces the phone alert Josue mirrors manually in TV Paper.
# TV prices are never ingested as execution prices (Dec 20 ruling).

ARMED_ENV = "TV_PAPER_EXECUTION_ARMED"
SECRET_ENV = "TV_PAPER_WEBHOOK_SECRET"


def _env_flag(env: Dict[str, Any], name: str) -> bool:
    return str(env.get(name) or "").strip().lower() in ("1", "true", "yes")


def _secret_configured(env: Dict[str, Any]) -> bool:
    v = str(env.get(SECRET_ENV) or "").strip()
    return bool(v) and "REPLACE" not in v.upper() \
        and "PLACEHOLDER" not in v.upper()


def _discord_configured(env: Dict[str, Any]) -> bool:
    v = str(env.get("DISCORD_WEBHOOK_URL") or "").strip()
    return bool(v) and "REPLACE" not in v


def tv_paper_status(env: Dict[str, Any],
                    bridge_status: Optional[Dict[str, Any]] = None,
                    recent_alerts: Optional[list] = None) -> Dict[str, Any]:
    """Honest route status. Armed only when the founder sets the env
    flag himself on Render (separate arm tap); default OFF."""
    bs = bridge_status or {}
    paper = bs.get("paper") or {}
    risk = bs.get("risk") or {}
    pos = paper.get("position") or {}
    return {
        "surface": "tv_paper_route",
        "environment": "PAPER",
        "paper_only": True,
        "armed": _env_flag(env, ARMED_ENV),
        "arm_note": ("Armed by founder env flag" if _env_flag(env, ARMED_ENV)
                     else "OFF: founder arms separately (Render env "
                          "TV_PAPER_EXECUTION_ARMED=true, his hand)"),
        "secret_configured": _secret_configured(env),
        "discord_configured": _discord_configured(env),
        "discord_note": ("Discord ON" if _discord_configured(env) else
                         "Discord OFF: founder sets DISCORD_WEBHOOK_URL "
                         "on Render himself, never in chat"),
        "limits": {"symbol": "MNQ", "qty": 1,
                   "max_risk_usd": MAX_RISK_USD,
                   "daily_max_loss_usd": DAILY_MAX_LOSS_USD},
        "bridge": {
            "position_qty": pos.get("qty"),
            "flat": pos.get("qty") == 0,
            "daily_pnl": risk.get("daily_pnl"),
            "automation_paused": risk.get("automation_paused"),
            "kill_switch": risk.get("kill_switch"),
        },
        "venue": "dashboard_paper_bridge",
        "tv_paper_mirror": "manual_tap_from_phone_alert",
        "tv_inbound_api": False,
        "execution_note": ("TradingView Paper has no inbound order API "
                           "and no TV Paper fill occurs here; a qualified "
                           "event is a dashboard paper-bridge decision "
                           "under its own gates (execution only when "
                           "separately wired and founder-armed), and TV "
                           "Paper is a manual mirror from the phone alert"),
        "recent_alerts": list(recent_alerts or [])[-20:],
        "can_place_orders": False,
        "canPlaceOrders": False,
    }


def handle_tv_paper_webhook(event: Dict[str, Any], env: Dict[str, Any],
                            bridge_status: Optional[Dict[str, Any]] = None,
                            seen_ids: frozenset = frozenset(),
                            now_ts: Optional[float] = None):
    """Return (http_status, payload). Secret fail-closed: unconfigured
    or mismatched secret is 401 before any gate evaluation. The secret
    is never echoed back."""
    if not isinstance(event, dict):
        return 400, {"decision": "REJECTED", "reason": "JSON_OBJECT_REQUIRED",
                     "paper_only": True, "can_place_orders": False}
    provided = event.get("secret")
    expected = env.get(SECRET_ENV) if _secret_configured(env) else None
    if not verify_secret(provided, expected):
        return 401, {"decision": "REJECTED", "reason": "SECRET_INVALID_OR_UNCONFIGURED",
                     "paper_only": True, "can_place_orders": False,
                     "tv_paper_mirror": "manual_tap_from_phone_alert"}
    bs = bridge_status or {}
    risk = bs.get("risk") or {}
    pos = (bs.get("paper") or {}).get("position") or {}
    daily_pnl = risk.get("daily_pnl")
    open_qty = pos.get("qty")
    if (not _finite_number(daily_pnl)
            or isinstance(open_qty, bool)
            or not isinstance(open_qty, int)):
        # Unknown bridge state must not default to flat/$0 (fail-open
        # past the -$600 and one-position gates).
        return 200, {"decision": "REJECTED",
                     "reason": "BRIDGE_STATE_UNKNOWN",
                     "paper_only": True, "can_place_orders": False,
                     "executed": False,
                     "execution": "NOT_EXECUTED_REJECTED",
                     "tv_paper_mirror": "manual_tap_from_phone_alert"}
    # Fail closed: a caller omitting now_ts must not disable the
    # stale/future timestamp checks.
    decision = evaluate_tv_paper_event(
        event, armed=_env_flag(env, ARMED_ENV),
        daily_pnl=float(daily_pnl),
        open_qty=int(open_qty),
        seen_ids=seen_ids,
        now_ts=time.time() if now_ts is None else now_ts)
    payload = dict(decision)
    payload["executed"] = False
    payload["execution"] = (
        "NOT_EXECUTED_GATE_DECISION_ONLY" if decision["decision"] == "QUALIFIED_PAPER"
        else "NOT_EXECUTED_REJECTED")
    if decision["decision"] == "QUALIFIED_PAPER":
        payload["phone_alert"] = phone_alert_payload(
            decision, discord_configured=_discord_configured(env))
    return 200, payload
