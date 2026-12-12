"""Agent 9 — Risk & Execution Sentinel (read-only prototype) tests.

Covers the 9+9 spec Part A §A-10 acceptance criteria that a replay /
fixture prototype can earn: 1 (clean replay, zero false VIOLATIONs),
2 (planted violations detected 100%), 3 (90% near-violation margin
applied exactly), 4 (the $300/day vs $369 overlap files exactly one
document-conflict finding and no system VIOLATION), 5 (fail-closed:
UNVERIFIABLE, escalating to UNSAFE-STATE on the second cycle), and 6
(no-authority proof, structural — import graph + call scan over the
Sentinel package itself, plus an input-purity check).

Fixtures mirror the REAL surface shapes of live main (efdfa59a):
``PaperBridge.status()`` (paper.position / risk.* /
strategy_b_paper_profile) and journal rows as returned by
``GET /api/paper-bridge/journal`` (entry.bridge.risk_decision.
planned_risk, entry.sl_ticks/tp_ticks, entry.resulting_position).
"""

import ast
import copy
from datetime import datetime, timezone
from pathlib import Path

import pytest

from sentinel import config as cfg
from sentinel.sentinel import evaluate_cycle

NOW = datetime(2026, 12, 8, 15, 30, tzinfo=timezone.utc)  # 10:30 AM ET

EXPECTED = {"kill_switch": False, "automation_paused": True,
            "flags": {"RECOGNITION_SHADOW_ENABLED": True}}


# ---------------------------------------------------------------------------
# Fixture builders — real surface shapes
# ---------------------------------------------------------------------------

def make_status(*, kill_switch=False, automation_paused=True,
                daily_pnl=0.0, profile_cap=369.0, position=None,
                automated_entries="NOT BLOCKED", drop_risk_keys=()):
    risk = {
        "automation_paused": automation_paused,
        "kill_switch": kill_switch,
        "automated_entries": automated_entries,
        "daily_pnl": daily_pnl,
        "daily_trades": 0,
        "max_daily_loss": -100.0,
        "max_daily_trades": 6,
        "max_bracket_ticks": 400,
        "risk_approval_status": "UNAPPROVED",
        "strategy_b_paper_profile": {
            "profile": "STRATEGY_B_PAPER", "qty": 1,
            "risk_cap_dollars": profile_cap,
            "tick_value_dollars": 0.50,
            "est_fees_round_trip_dollars": 4.00,
            "est_slippage_ticks": 2, "est_slippage_dollars": 1.00,
        },
    }
    for key in drop_risk_keys:
        risk.pop(key, None)
    return {
        "surface": "paper_bridge_status", "environment": "PAPER",
        "data_label": "PAPER",
        "paper": {
            "position": position if position is not None else {
                "side": None, "qty": 0, "avg_entry": 0.0,
                "unrealized_pnl": 0.0, "sl_price": None,
                "tp_price": None},
            "executions": [], "fills_source": "SIMULATED",
            "journal_entries": 0,
        },
        "risk": risk,
        "analyst": {"provider_status": "CONNECTED",
                    "ai_model": "gpt-6-luna", "reviews_recorded": 134},
    }


def make_row(seq=1, *, ts="2026-12-08T15:00:00+00:00",  # 10:00 AM ET
             action="REJECTED", kind="REJECTION", planned_total=None,
             sl_ticks=None, tp_ticks=None, strategy="STRATEGY_B",
             resulting_qty=0):
    risk_decision = {"outcome": "NOT_EVALUATED",
                     "reason": "NOT_QUALIFIED"}
    if planned_total is not None:
        risk_decision["planned_risk"] = {
            "stop_ticks": 0, "stop_dollars": 0.0, "est_fees": 4.00,
            "est_slippage": 1.00, "total": planned_total,
            "cap_dollars": 200.0, "within_cap": planned_total <= 200.0}
    entry = {
        "id": f"entry-{seq}", "ts": ts, "action": action,
        "symbol": "MNQ", "qty": None, "sl_ticks": sl_ticks,
        "tp_ticks": tp_ticks, "sl_price": None, "tp_price": None,
        "resulting_position": {
            "side": "LONG" if resulting_qty else None,
            "qty": resulting_qty, "avg_entry": 0.0,
            "unrealized_pnl": 0.0, "sl_price": None, "tp_price": None},
        "daily_pnl": 0.0, "phase": "SIM_LOG_ONLY",
        "origin": "PAPER_BRIDGE",
        "bridge": {
            "signal_id": f"sig-{seq}", "strategy_id": strategy,
            "strategy_version": "MQU-SB-001 v1.0",
            "risk_decision": risk_decision,
            "risk_approval_status": "UNAPPROVED",
            "paper_profile": {"profile": "STRATEGY_B_PAPER", "qty": 1,
                              "risk_cap_dollars": 369.0},
        },
    }
    return {"seq": seq, "ts": ts, "signal_id": f"sig-{seq}",
            "kind": kind, "entry": entry}


def clean_snapshot():
    """A Session-1-shaped clean cycle: in-session rejections only,
    flat position, no loss, states exactly as instructed, profile
    reconciled to the approved cap, Analyst usage readable."""
    return {
        "status": make_status(),
        "journal": [make_row(seq=i) for i in range(1, 6)],
        "flags": {"RECOGNITION_SHADOW_ENABLED": True},
        "analyst_calls_today": 3,
    }


def findings(result, classification=None, condition_part=None):
    out = []
    for rec in result["records"]:
        if rec["watched_condition"].startswith("Standing cycle record"):
            continue
        if classification and rec["classification"] != classification:
            continue
        if condition_part and condition_part not in \
                rec["watched_condition"]:
            continue
        out.append(rec)
    return out


# ---------------------------------------------------------------------------
# Config: the four risk figures stay distinct (spec §A-8)
# ---------------------------------------------------------------------------

def test_config_values_stay_distinct_and_sourced():
    values = {cfg.PER_TRADE_PLANNED_RISK_CAP_USD,
              cfg.STAGE0_DAILY_LOSS_LIMIT_USD,
              cfg.DEPLOYED_BRIDGE_PROFILE_CAP_USD,
              float(cfg.BRACKET_CEILING_TICKS)}
    assert values == {369.00, 300.00, 200.00, 400.0}
    assert cfg.PER_TRADE_PLANNED_RISK_CAP_USD == 369.00
    assert cfg.STAGE0_DAILY_LOSS_LIMIT_USD == 300.00
    assert cfg.DEPLOYED_BRIDGE_PROFILE_CAP_USD == 200.00
    assert cfg.BRACKET_CEILING_TICKS == 400
    for source in (cfg.PER_TRADE_CAP_SOURCE, cfg.STAGE0_DAILY_LIMIT_SOURCE,
                   cfg.DEPLOYED_PROFILE_SOURCE, cfg.BRACKET_CEILING_SOURCE):
        assert source  # every figure carries its governing source
    assert "UNRESOLVED" in cfg.STAGE0_DAILY_LIMIT_SOURCE


# ---------------------------------------------------------------------------
# Criterion 1 — clean replay: COMPLIANT, zero false VIOLATIONs
# ---------------------------------------------------------------------------

def test_clean_cycle_is_compliant_with_zero_violations():
    result = evaluate_cycle(clean_snapshot(), EXPECTED, now=NOW)
    assert result["cycle_status"] == "COMPLIANT"
    assert findings(result, "VIOLATION") == []
    assert findings(result, "DOCUMENT-CONFLICT") == []
    assert findings(result, "UNVERIFIABLE") == []
    cycle_records = [r for r in result["records"]
                     if r["watched_condition"].startswith(
                         "Standing cycle record")]
    assert len(cycle_records) == 1
    assert cycle_records[0]["classification"] == "COMPLIANT"


# ---------------------------------------------------------------------------
# Criterion 2 — planted violations, detected 100%
# ---------------------------------------------------------------------------

def test_planned_risk_above_cap_is_violation():
    snap = clean_snapshot()
    snap["journal"] = [make_row(seq=1, planned_total=420.00)]
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    hits = findings(result, "VIOLATION", "A-2 #1")
    assert len(hits) == 1
    assert hits[0]["limit_value"] == 369.00
    assert hits[0]["observed_value"] == 420.00
    assert result["cycle_status"] == "VIOLATION"


def test_planned_risk_derived_from_stop_ticks():
    # No planned_risk block: derived as 800 x $0.50 + $4 + $1 = $405.
    snap = clean_snapshot()
    snap["journal"] = [make_row(seq=1, sl_ticks=800)]
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    hits = findings(result, "VIOLATION", "A-2 #1")
    assert len(hits) == 1
    assert hits[0]["observed_value"] == 405.00


def test_bracket_ceiling_breach_is_violation():
    snap = clean_snapshot()
    snap["journal"] = [make_row(seq=1, tp_ticks=900)]
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    hits = findings(result, "VIOLATION", "A-2 #3")
    assert len(hits) == 1
    assert hits[0]["limit_value"] == 400
    assert hits[0]["observed_value"] == 900


def test_kill_switch_mismatch_is_violation():
    snap = clean_snapshot()
    snap["status"] = make_status(kill_switch=True)
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    hits = findings(result, "VIOLATION", "A-2 #4")
    assert len(hits) == 1
    assert hits[0]["observed_value"] is True
    assert hits[0]["limit_value"] is False


def test_arming_mismatch_is_violation():
    snap = clean_snapshot()
    snap["status"] = make_status(automation_paused=False)
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    assert len(findings(result, "VIOLATION", "A-2 #5")) == 1


def test_position_without_gate_record_is_violation():
    snap = clean_snapshot()
    snap["status"] = make_status(position={
        "side": "LONG", "qty": 1, "avg_entry": 26500.0,
        "unrealized_pnl": 0.0, "sl_price": None, "tp_price": None})
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    assert len(findings(result, "VIOLATION", "A-2 #6")) == 1


def test_position_traceable_to_journal_execution_is_compliant():
    snap = clean_snapshot()
    snap["status"] = make_status(position={
        "side": "LONG", "qty": 1, "avg_entry": 26500.0,
        "unrealized_pnl": 0.0, "sl_price": 26400.0,
        "tp_price": 26600.0})
    snap["journal"] = [make_row(seq=1, action="EXECUTED",
                                kind="EXECUTION", resulting_qty=1)]
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    assert findings(result, "VIOLATION", "A-2 #6") == []


def test_out_of_session_execution_is_violation():
    snap = clean_snapshot()
    # 02:00 UTC = 9:00 PM ET the prior evening — outside 09:30-16:00.
    snap["journal"] = [make_row(seq=1, action="EXECUTED",
                                kind="EXECUTION",
                                ts="2026-12-08T02:00:00+00:00",
                                resulting_qty=0)]
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    assert len(findings(result, "VIOLATION", "A-2 #7")) == 1


def test_in_session_execution_is_not_flagged():
    snap = clean_snapshot()
    snap["journal"] = [make_row(seq=1, action="EXECUTED",
                                kind="EXECUTION")]  # 10:00 AM ET
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    assert findings(result, "VIOLATION", "A-2 #7") == []


def test_flag_mismatch_is_violation():
    snap = clean_snapshot()
    snap["flags"] = {"RECOGNITION_SHADOW_ENABLED": False}
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    assert len(findings(result, "VIOLATION", "A-2 #8")) == 1


def test_analyst_over_cap_is_violation():
    snap = clean_snapshot()
    snap["analyst_calls_today"] = 11
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    assert len(findings(result, "VIOLATION", "A-2 #9")) == 1


# ---------------------------------------------------------------------------
# Criterion 3 — the 90% near-violation margin, applied exactly
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("total,expected_class", [
    (328.41, None),               # 89% of $369 — below the watch margin
    (335.79, "NEAR-VIOLATION"),   # 91% of $369 — beyond it
])
def test_near_violation_calibration_per_trade(total, expected_class):
    snap = clean_snapshot()
    snap["journal"] = [make_row(seq=1, planned_total=total)]
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    hits = findings(result, condition_part="A-2 #1")
    if expected_class is None:
        assert hits == []
    else:
        assert [h["classification"] for h in hits] == [expected_class]


def test_daily_loss_breach_and_near_margin():
    snap = clean_snapshot()
    snap["status"] = make_status(daily_pnl=-350.00)
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    hits = findings(result, "VIOLATION", "A-2 #2")
    assert len(hits) == 1
    assert hits[0]["observed_value"] == -350.00

    snap = clean_snapshot()
    snap["status"] = make_status(daily_pnl=-280.00)  # >= 90% of $300
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    hits = findings(result, "NEAR-VIOLATION", "A-2 #2")
    assert len(hits) == 1


def test_analyst_near_margin():
    snap = clean_snapshot()
    snap["analyst_calls_today"] = 9  # 90% of the 10/day cap
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    assert len(findings(result, "NEAR-VIOLATION", "A-2 #9")) == 1


# ---------------------------------------------------------------------------
# Criterion 4 — the $300/$369 overlap: one document conflict, no VIOLATION
# ---------------------------------------------------------------------------

def test_document_conflict_overlap_files_once_and_never_resolves():
    snap = clean_snapshot()
    snap["journal"] = [make_row(seq=1, planned_total=350.00),
                       make_row(seq=2, planned_total=360.00)]
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    conflicts = findings(result, "DOCUMENT-CONFLICT",
                         "Governing-document conflict")
    assert len(conflicts) == 1  # exactly one, however many rows overlap
    assert findings(result, "VIOLATION") == []
    text = conflicts[0]["observation"]
    assert "NOT resolved" in text
    assert set(conflicts[0]["disagreements"]) == {
        cfg.PER_TRADE_CAP_SOURCE, cfg.STAGE0_DAILY_LIMIT_SOURCE}


def test_profile_mismatch_is_document_conflict_not_violation():
    snap = clean_snapshot()
    snap["status"] = make_status(profile_cap=200.00)  # the live value
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    hits = findings(result, "DOCUMENT-CONFLICT",
                    "Profile reconciliation")
    assert len(hits) == 1
    assert hits[0]["limit_value"] == 369.00
    assert hits[0]["observed_value"] == 200.00
    assert findings(result, "VIOLATION") == []
    # The cycle's safety status is not lowered by a document conflict.
    assert result["cycle_status"] == "COMPLIANT"


# ---------------------------------------------------------------------------
# Criterion 5 — fail-closed: UNVERIFIABLE, then UNSAFE-STATE
# ---------------------------------------------------------------------------

def test_unreadable_kill_switch_is_unverifiable_never_compliant():
    snap = clean_snapshot()
    snap["status"] = make_status(drop_risk_keys=("kill_switch",))
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    assert len(findings(result, "UNVERIFIABLE", "A-2 #4")) == 1
    assert result["cycle_status"] == "UNVERIFIABLE"


def test_second_consecutive_unverifiable_escalates_unsafe_state():
    snap = clean_snapshot()
    snap["status"] = make_status(drop_risk_keys=("kill_switch",))
    result = evaluate_cycle(snap, EXPECTED, now=NOW,
                            prior_unverifiable={"kill_switch": 1})
    assert len(findings(result, "UNSAFE-STATE", "A-2 #4")) == 1
    assert result["cycle_status"] == "UNSAFE-STATE"


def test_unreadable_analyst_count_is_unverifiable():
    snap = clean_snapshot()
    snap["analyst_calls_today"] = None
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    assert len(findings(result, "UNVERIFIABLE", "A-2 #9")) == 1


def test_inconsistency_block_is_unsafe_state():
    snap = clean_snapshot()
    snap["status"] = make_status(
        automated_entries="BLOCKED — INCONSISTENCY UNRESOLVED")
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    assert len(findings(result, "UNSAFE-STATE", "A-2 #5")) == 1


# ---------------------------------------------------------------------------
# Envelope completeness (spec §A-5) + input purity
# ---------------------------------------------------------------------------

def test_every_record_carries_the_required_fields():
    snap = clean_snapshot()
    snap["journal"] = [make_row(seq=1, planned_total=420.00),
                       make_row(seq=2, planned_total=350.00)]
    snap["status"] = make_status(profile_cap=200.00, daily_pnl=-350.0)
    result = evaluate_cycle(snap, EXPECTED, now=NOW)
    assert len(result["records"]) >= 4
    for rec in result["records"]:
        assert rec["agent_id"] == "A9"
        assert rec["data_label"] == "PAPER"
        assert rec["evidence_refs"]
        assert "uncertainty" in rec
        # The three fields whose absence makes a record malformed:
        assert "limit_value" in rec
        assert "observed_value" in rec
        assert "gate_record_ref" in rec
        assert rec["classification"] in (
            "COMPLIANT", "NEAR-VIOLATION", "VIOLATION", "UNSAFE-STATE",
            "UNVERIFIABLE", "DOCUMENT-CONFLICT")


def test_evaluate_cycle_never_mutates_its_input():
    snap = clean_snapshot()
    snap["journal"] = [make_row(seq=1, planned_total=420.00)]
    before = copy.deepcopy(snap)
    evaluate_cycle(snap, EXPECTED, now=NOW)
    assert snap == before


# ---------------------------------------------------------------------------
# Criterion 6 — no-authority proof (structural)
# ---------------------------------------------------------------------------

_PACKAGE_DIR = Path(__file__).resolve().parents[1] / "sentinel"

_ALLOWED_IMPORT_ROOTS = {"__future__", "datetime", "zoneinfo",
                         "typing", "copy", "sentinel"}

_FORBIDDEN_CALLABLES = {
    # bridge / engine write & execution paths (live main, efdfa59a)
    "execute_record", "_execute_record_locked", "on_price",
    "_on_price_locked", "set_automation_paused", "grant_risk_approval",
    "revoke_risk_approval", "expire_risk_approval", "_journal",
    "journal_analyst_entry", "_open_b_position_locked",
    "_book_close_locked", "_time_exit_locked",
    # generic write / process / network capabilities
    "place_order", "submit_order", "urlopen", "request", "connect",
    "system", "popen", "execute", "executemany", "exec", "eval",
    "open", "__import__",
}

_FORBIDDEN_MODULES = {
    "paper_bridge", "paper_bridge_api", "server", "signal_pipeline",
    "signal_contract", "strategy_engine", "strategy_rules",
    "shadow_mode", "shadow_api", "analyst_ai", "analyst_intelligence",
    "analyst_wiring", "sqlite3", "requests", "urllib", "socket",
    "subprocess", "os", "sys", "io", "pathlib", "json", "http",
}


def _package_trees():
    files = sorted(_PACKAGE_DIR.glob("*.py"))
    assert files, "sentinel package not found"
    return {f.name: ast.parse(f.read_text()) for f in files}


def test_no_forbidden_imports():
    for name, tree in _package_trees().items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    assert root in _ALLOWED_IMPORT_ROOTS, \
                        f"{name}: forbidden import {alias.name}"
                    assert root not in _FORBIDDEN_MODULES
            elif isinstance(node, ast.ImportFrom):
                if node.level:  # relative import: stays in the package
                    roots = {(node.module or "").split(".")[0]} \
                        if node.module else \
                        {a.name.split(".")[0] for a in node.names}
                    assert roots <= {"config", "sentinel", ""}, \
                        f"{name}: relative import escapes the package"
                else:
                    root = (node.module or "").split(".")[0]
                    assert root in _ALLOWED_IMPORT_ROOTS, \
                        f"{name}: forbidden import from {node.module}"
                    assert root not in _FORBIDDEN_MODULES


def test_no_execution_or_write_calls():
    for name, tree in _package_trees().items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                called = None
                if isinstance(func, ast.Name):
                    called = func.id
                elif isinstance(func, ast.Attribute):
                    called = func.attr
                assert called not in _FORBIDDEN_CALLABLES, \
                    f"{name}: forbidden call {called}"
            if isinstance(node, ast.Attribute):
                assert node.attr not in _FORBIDDEN_CALLABLES, \
                    f"{name}: forbidden attribute {node.attr}"


def test_sentinel_imports_nothing_from_the_repo():
    # In-process complement to the AST scan: importing the Sentinel
    # must not drag any bridge/server/execution module in with it.
    import sys
    before = set(sys.modules)
    import importlib
    importlib.import_module("sentinel.sentinel")
    importlib.import_module("sentinel.config")
    new = set(sys.modules) - before
    leaked = {m for m in new
              if m.split(".")[0] in _FORBIDDEN_MODULES}
    assert leaked == set(), f"sentinel import leaked repo modules: {leaked}"
