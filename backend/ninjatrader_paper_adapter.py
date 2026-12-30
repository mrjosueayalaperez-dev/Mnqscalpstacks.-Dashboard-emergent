"""NinjaTrader paper-only adapter validation (Dec 22, 2026 milestone).

Pure validation/preview/reconciliation. No network, no credentials, no live
order path. Existing stage1 AddOn (Sim101 compile-time constant) + host agent
remain the transport; this module is the safety gate in front of them.
Founder rules: Sim101 only, 1 MNQ, $369/trade, -$600/day, stop never
widened, flatten 15:30 ET primary (15:40 AddOn/host backstop only).

Hardened Dec 29, 2026: planned risk includes the same estimated
fees/slippage as the paper bridge ($4.00 round-trip fees + $1.00
slippage = $5.00), and every numeric input must be a finite,
non-boolean number. NaN/infinity fail closed instead of silently
passing comparisons (NaN comparisons are always False).
"""
import math

SIM_ACCOUNT = "Sim101"
MAX_QTY = 1
RISK_CAP = 369.0
DAILY_MAX_LOSS = -600.0
FLATTEN_ET = "15:30"
BACKSTOP_ET = "15:40"  # backstop only, never the plan
MNQ_POINT_VALUE = 2.0
# Same estimates as backend/paper_bridge.py (B_PAPER_EST_*): the $369 cap
# is all-in, so the adapter must charge them against it too.
EST_FEES_RT_DOLLARS = 4.00
EST_SLIPPAGE_DOLLARS = 1.00
EST_FEES_SLIPPAGE_DOLLARS = EST_FEES_RT_DOLLARS + EST_SLIPPAGE_DOLLARS


def _is_finite_number(value):
    """True only for a real int/float. Booleans are not numbers here
    (True == 1 would otherwise pass the qty check), and NaN/infinity
    are rejected explicitly."""
    return (isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value))


def planned_risk_usd(intent):
    """All-in planned risk: stop distance + est. fees/slippage.
    None when entry/stop are not finite numbers."""
    if not (_is_finite_number(intent.get("entry"))
            and _is_finite_number(intent.get("stop"))):
        return None
    return (abs(intent["entry"] - intent["stop"]) * MNQ_POINT_VALUE
            + EST_FEES_SLIPPAGE_DOLLARS)


def validate_intent(intent, state):
    """Return (ok, reasons). Fail closed on any discrepancy."""
    r = []
    if not isinstance(intent, dict):
        return (False, ["INTENT_NOT_OBJECT"])
    if not isinstance(state, dict):
        return (False, ["STATE_NOT_OBJECT"])
    if intent.get("account") != SIM_ACCOUNT: r.append("ACCOUNT_NOT_SIM101")
    if intent.get("instrument") != "MNQ": r.append("INSTRUMENT_NOT_MNQ")
    if not intent.get("contract_expiry"): r.append("CONTRACT_EXPIRY_MISSING")
    qty = intent.get("qty")
    if isinstance(qty, bool) or qty != MAX_QTY: r.append("QTY_NOT_1")
    if intent.get("side") not in ("LONG", "SHORT"): r.append("SIDE_INVALID")
    if not intent.get("signal_id"): r.append("SIGNAL_ID_MISSING")
    for k in ("entry", "stop", "target"):
        v = intent.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            r.append(f"{k.upper()}_MISSING")
        elif not math.isfinite(v):
            r.append(f"{k.upper()}_NOT_FINITE")
    if not r:
        if planned_risk_usd(intent) > RISK_CAP: r.append("RISK_OVER_369")
        if intent["side"] == "LONG" and not (intent["stop"] < intent["entry"] < intent["target"]): r.append("LEVELS_INVERTED")
        if intent["side"] == "SHORT" and not (intent["target"] < intent["entry"] < intent["stop"]): r.append("LEVELS_INVERTED")
    daily_pnl = state.get("daily_pnl", 0)
    if not _is_finite_number(daily_pnl):
        # A NaN daily P&L would make the limit comparison False and
        # bypass the -$600 gate; fail closed instead.
        r.append("DAILY_PNL_NOT_FINITE")
    elif daily_pnl <= DAILY_MAX_LOSS:
        r.append("DAILY_LOSS_LIMIT")
    if state.get("position_open"): r.append("POSITION_ALREADY_OPEN")
    if state.get("automation_paused", True): r.append("AUTOMATION_PAUSED")
    if state.get("kill_switch"): r.append("KILL_SWITCH_ON")
    if not state.get("host_heartbeat_ok"): r.append("HOST_AGENT_OFFLINE")
    if not state.get("addon_heartbeat_ok"): r.append("ADDON_OFFLINE")
    if state.get("account_seen") != SIM_ACCOUNT: r.append("SIM101_NOT_VERIFIED")
    return (not r, r)

def order_preview(intent, state):
    ok, reasons = validate_intent(intent, state)
    if not isinstance(intent, dict): intent = {}
    return {"ok": ok, "reasons": reasons, "account": SIM_ACCOUNT,
            "instrument": intent.get("instrument"), "qty": intent.get("qty"),
            "side": intent.get("side"), "entry": intent.get("entry"),
            "stop": intent.get("stop"), "target": intent.get("target"),
            "signal_id": intent.get("signal_id"), "paper_only": True,
            "planned_risk_usd": planned_risk_usd(intent),
            "est_fees_rt_usd": EST_FEES_RT_DOLLARS,
            "est_slippage_usd": EST_SLIPPAGE_DOLLARS,
            "risk_cap_usd": RISK_CAP,
            "live_order_capability": False, "flatten_et": FLATTEN_ET,
            "backstop_et": BACKSTOP_ET}

def reconcile(intent, events):
    """Match execution events to intent by signal_id; report gaps honestly."""
    mine = [e for e in events if e.get("signal_id") == intent.get("signal_id")]
    kinds = {e.get("kind") for e in mine}
    fill_price = next((e.get("price") for e in mine if e.get("kind") == "FILL"), None)
    if not _is_finite_number(fill_price):
        fill_price = None  # never surface a NaN/inf fill as evidence
    return {"signal_id": intent.get("signal_id"),
            "acknowledged": "ACK" in kinds, "filled": "FILL" in kinds,
            "fill_price": fill_price,
            "bracket_attached": {"STOP_WORKING", "TARGET_WORKING"} <= kinds,
            "rejected": "REJECT" in kinds, "closed": "EXIT" in kinds,
            "missing": sorted({"ACK", "FILL", "STOP_WORKING", "TARGET_WORKING"} - kinds)}

def emergency_stop(state):
    return {"action": "FLATTEN_SIM101_AND_LATCH_HALT", "account": SIM_ACCOUNT,
            "cancel_working_orders": True, "requires_founder_restart": True,
            "was_position_open": bool(state.get("position_open"))}
