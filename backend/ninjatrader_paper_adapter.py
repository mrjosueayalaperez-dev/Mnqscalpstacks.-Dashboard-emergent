"""NinjaTrader paper-only adapter validation (Dec 22, 2026 milestone).

Pure validation/preview/reconciliation. No network, no credentials, no live
order path. Existing stage1 AddOn (Sim101 compile-time constant) + host agent
remain the transport; this module is the safety gate in front of them.
Founder rules: Sim101 only, 1 MNQ, $369/trade, -$600/day, stop never
widened, flatten 15:30 ET primary (15:40 AddOn/host backstop only).
"""
SIM_ACCOUNT = "Sim101"
MAX_QTY = 1
RISK_CAP = 369.0
DAILY_MAX_LOSS = -600.0
FLATTEN_ET = "15:30"
BACKSTOP_ET = "15:40"  # backstop only, never the plan
MNQ_POINT_VALUE = 2.0

def validate_intent(intent, state):
    """Return (ok, reasons). Fail closed on any discrepancy."""
    r = []
    if intent.get("account") != SIM_ACCOUNT: r.append("ACCOUNT_NOT_SIM101")
    if intent.get("instrument") != "MNQ": r.append("INSTRUMENT_NOT_MNQ")
    if not intent.get("contract_expiry"): r.append("CONTRACT_EXPIRY_MISSING")
    if intent.get("qty") != MAX_QTY: r.append("QTY_NOT_1")
    if intent.get("side") not in ("LONG", "SHORT"): r.append("SIDE_INVALID")
    if not intent.get("signal_id"): r.append("SIGNAL_ID_MISSING")
    for k in ("entry", "stop", "target"):
        if not isinstance(intent.get(k), (int, float)): r.append(f"{k.upper()}_MISSING")
    if not r:
        risk = abs(intent["entry"] - intent["stop"]) * MNQ_POINT_VALUE
        if risk > RISK_CAP: r.append("RISK_OVER_369")
        if intent["side"] == "LONG" and not (intent["stop"] < intent["entry"] < intent["target"]): r.append("LEVELS_INVERTED")
        if intent["side"] == "SHORT" and not (intent["target"] < intent["entry"] < intent["stop"]): r.append("LEVELS_INVERTED")
    if state.get("daily_pnl", 0) <= DAILY_MAX_LOSS: r.append("DAILY_LOSS_LIMIT")
    if state.get("position_open"): r.append("POSITION_ALREADY_OPEN")
    if state.get("automation_paused", True): r.append("AUTOMATION_PAUSED")
    if state.get("kill_switch"): r.append("KILL_SWITCH_ON")
    if not state.get("host_heartbeat_ok"): r.append("HOST_AGENT_OFFLINE")
    if not state.get("addon_heartbeat_ok"): r.append("ADDON_OFFLINE")
    if state.get("account_seen") != SIM_ACCOUNT: r.append("SIM101_NOT_VERIFIED")
    return (not r, r)

def order_preview(intent, state):
    ok, reasons = validate_intent(intent, state)
    return {"ok": ok, "reasons": reasons, "account": SIM_ACCOUNT,
            "instrument": intent.get("instrument"), "qty": intent.get("qty"),
            "side": intent.get("side"), "entry": intent.get("entry"),
            "stop": intent.get("stop"), "target": intent.get("target"),
            "signal_id": intent.get("signal_id"), "paper_only": True,
            "live_order_capability": False, "flatten_et": FLATTEN_ET,
            "backstop_et": BACKSTOP_ET}

def reconcile(intent, events):
    """Match execution events to intent by signal_id; report gaps honestly."""
    mine = [e for e in events if e.get("signal_id") == intent.get("signal_id")]
    kinds = {e.get("kind") for e in mine}
    return {"signal_id": intent.get("signal_id"),
            "acknowledged": "ACK" in kinds, "filled": "FILL" in kinds,
            "fill_price": next((e.get("price") for e in mine if e.get("kind") == "FILL"), None),
            "bracket_attached": {"STOP_WORKING", "TARGET_WORKING"} <= kinds,
            "rejected": "REJECT" in kinds, "closed": "EXIT" in kinds,
            "missing": sorted({"ACK", "FILL", "STOP_WORKING", "TARGET_WORKING"} - kinds)}

def emergency_stop(state):
    return {"action": "FLATTEN_SIM101_AND_LATCH_HALT", "account": SIM_ACCOUNT,
            "cancel_working_orders": True, "requires_founder_restart": True,
            "was_position_open": bool(state.get("position_open"))}
