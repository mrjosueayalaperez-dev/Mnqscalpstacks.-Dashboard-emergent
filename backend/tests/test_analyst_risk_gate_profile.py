"""Strategy B independent risk gate (analyst_intelligence.risk_gate) —
Directive §7 items 14-20. The gate validates; it never executes.
Founder profile: 1 MNQ, $369 cap incl. $4 fees + $1 slippage, stop
never widened, target = opposite 15m boundary, time exit 16:00 ET.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from analyst_intelligence.risk_gate import (PROFILE, evaluate, planned_risk,
                                            validate_stop_not_widened)

GOOD = {"recommendation": "PROPOSE_FOR_REVIEW", "data_quality": "OK",
        "executable_fields_present": False,
        "range_high": 110.0, "range_low": 100.0}
OPEN = {"kill_switch": False, "automation_paused": False,
        "risk_approval_status": "APPROVED", "open_position_qty": 0}
REAL = {"kill_switch": False, "automation_paused": True,
        "risk_approval_status": "UNAPPROVED", "open_position_qty": 0}


def test_gate_blocks_when_risk_not_approved():  # §7.14
    v = evaluate(GOOD, REAL, entry=100.0, stop=95.0, side="LONG")
    assert v["verdict"] == "BLOCKED" and "RISK_NOT_APPROVED" in v["blocks"]


def test_profile_one_mnq_369_cap():  # §7.15
    assert PROFILE["qty"] == 1
    assert PROFILE["max_planned_risk_dollars"] == 369.0
    assert planned_risk(200.0, 18.0) == 369.0      # 728 ticks exactly
    assert planned_risk(200.0, 17.75) == 369.5     # 729 ticks: over


def test_risk_cap_exceeded_blocks():  # §7.15
    v = evaluate(GOOD, OPEN, entry=100.0, stop=-85.0, side="LONG")
    assert "RISK_CAP_EXCEEDED" in v["blocks"]


def test_stop_never_widened():  # §7.16
    assert validate_stop_not_widened(95.0, 94.0, "LONG") is False
    assert validate_stop_not_widened(95.0, 96.0, "LONG") is True
    assert validate_stop_not_widened(105.0, 106.0, "SHORT") is False
    assert validate_stop_not_widened(105.0, 104.0, "SHORT") is True


def test_target_is_opposite_boundary():  # §7.17
    assert evaluate(GOOD, OPEN, entry=100.0, stop=95.0,
                    side="LONG")["target"] == 110.0
    assert evaluate(GOOD, OPEN, entry=110.0, stop=115.0,
                    side="SHORT")["target"] == 100.0


def test_mid_range_entry_blocked():  # §7.17
    v = evaluate(GOOD, OPEN, entry=105.0, stop=100.0, side="LONG")
    assert "ENTRY_NOT_AT_RANGE_BOUNDARY" in v["blocks"]


def test_time_exit_and_strategy_a_in_profile():  # §7.18
    assert PROFILE["time_exit"] == "16:00 ET"
    assert PROFILE["strategy_a"] == "ATTENDED_ONLY"


def test_pause_enforcement():  # §7.19
    v = evaluate(GOOD, dict(OPEN, automation_paused=True),
                 entry=100.0, stop=95.0, side="LONG")
    assert "AUTOMATION_PAUSED" in v["blocks"]


def test_kill_switch_enforcement():  # §7.20
    v = evaluate(GOOD, dict(OPEN, kill_switch=True),
                 entry=100.0, stop=95.0, side="LONG")
    assert "KILL_SWITCH_ON" in v["blocks"]


def test_eligible_is_not_execution():
    v = evaluate(GOOD, OPEN, entry=100.0, stop=95.0, side="LONG")
    assert v["verdict"] == "ELIGIBLE_FOR_PAPER_REVIEW"
    assert v["executes_orders"] is False
