"""Strategy B independent risk gate — validation ONLY.

The Analyst never approves its own output. This gate independently
validates an Analyst result against the founder-approved Strategy B
paper profile and the live operator state (pause / kill switch /
risk-approval status). It returns a verdict; it creates, modifies, and
cancels NO orders, and an ELIGIBLE verdict is NOT an execution — the
paper bridge remains the only simulated-execution path, and automation
stays paused until the founder's explicit resume word.

Founder-approved profile (Nov 21, 2026; risk cap raised to $369
by founder decision, Dec 5, 2026) — DO NOT CHANGE HERE:
  Strategy B only · 1 MNQ · max planned risk $369 incl. $4 fees + $1
  slippage (=$5) · stop never widened · target = opposite confirmed 15m
  range boundary · time exit 16:00 ET · Strategy A ATTENDED_ONLY.
MNQ point value: $2 per point per contract (0.25 tick = $0.50).
"""

from __future__ import annotations

from typing import Dict, List

PROFILE = {
    "strategy": "B",
    "qty": 1,
    "max_planned_risk_dollars": 369.0,
    "fees_dollars": 4.0,
    "slippage_dollars": 1.0,
    "dollars_per_point": 2.0,      # MNQ, 1 contract
    "time_exit": "16:00 ET",
    "strategy_a": "ATTENDED_ONLY",
}


def planned_risk(entry: float, stop: float) -> float:
    """Planned risk $ for 1 MNQ incl. the profile's fees + slippage."""
    return abs(entry - stop) * PROFILE["dollars_per_point"] \
        + PROFILE["fees_dollars"] + PROFILE["slippage_dollars"]


def validate_stop_not_widened(original_stop: float, new_stop: float,
                              side: str) -> bool:
    """A stop may only stay or move TOWARD the entry side (tighten).
    For LONG the stop may not move down; for SHORT it may not move up."""
    if side == "LONG":
        return new_stop >= original_stop
    if side == "SHORT":
        return new_stop <= original_stop
    return False


def evaluate(analyst_result: Dict, operator_state: Dict,
             *, entry: float, stop: float, side: str) -> Dict:
    """Independent gate. Returns {verdict, blocks[]} where verdict is
    BLOCKED or ELIGIBLE_FOR_PAPER_REVIEW. ELIGIBLE never executes."""
    blocks: List[str] = []

    if operator_state.get("kill_switch"):
        blocks.append("KILL_SWITCH_ON")
    if operator_state.get("automation_paused", True):
        blocks.append("AUTOMATION_PAUSED")
    if operator_state.get("risk_approval_status") != "APPROVED":
        blocks.append("RISK_NOT_APPROVED")
    if operator_state.get("open_position_qty", 0):
        blocks.append("POSITION_ALREADY_OPEN")

    if analyst_result.get("recommendation") != "PROPOSE_FOR_REVIEW":
        blocks.append("ANALYST_NOT_PROPOSING")
    if analyst_result.get("data_quality") != "OK":
        blocks.append("DATA_QUALITY_NOT_OK")
    if analyst_result.get("executable_fields_present"):
        blocks.append("ANALYST_EMITTED_EXECUTABLE_FIELDS")

    rh, rl = analyst_result.get("range_high"), analyst_result.get("range_low")
    if rh is None or rl is None:
        blocks.append("NO_ACTIVE_RANGE")
        target = None
    else:
        # Entry must sit at a boundary; target is the OPPOSITE boundary.
        if side == "LONG":
            at_boundary = abs(entry - rl) <= 1.0
            target = rh
            stop_ok = stop < entry
        elif side == "SHORT":
            at_boundary = abs(entry - rh) <= 1.0
            target = rl
            stop_ok = stop > entry
        else:
            at_boundary, target, stop_ok = False, None, False
        if not at_boundary:
            blocks.append("ENTRY_NOT_AT_RANGE_BOUNDARY")
        if not stop_ok:
            blocks.append("STOP_ON_WRONG_SIDE")

    risk = planned_risk(entry, stop)
    if risk > PROFILE["max_planned_risk_dollars"]:
        blocks.append("RISK_CAP_EXCEEDED")

    return {
        "verdict": "BLOCKED" if blocks else "ELIGIBLE_FOR_PAPER_REVIEW",
        "blocks": blocks,
        "planned_risk_dollars": round(risk, 2),
        "target": target,
        "profile": dict(PROFILE),
        "executes_orders": False,
    }
