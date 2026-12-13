"""M&Q AI Intelligence Analyst — risk-gate compatibility tests.

Master Build Directive §4, §6, §7 items 13–20 and 24, Child B scope:
the new Analyst package (``analyst_intelligence.analyze``) must never
become an execution path, and the Strategy B paper bridge
(``paper_bridge.PaperBridge``) must keep enforcing the founder-approved
paper profile (Nov 21, 2026) exactly as it does today:

    1 MNQ · planned risk <= $369.00/trade incl. $4.00 estimated fees
    + $1.00 estimated slippage · stop used exactly as recorded, never
    widened · target = opposite 15-minute range boundary from the
    record's own fields · 15:30 ET time exit · Strategy A
    ATTENDED_ONLY · automation paused by default · kill switch ·
    ``risk_approval_status`` remains UNAPPROVED.

Everything here runs on the acceptance suite's Harness — the real
SignalPipeline, the real Command-tree Analyst consumer, and the real
Stage 2 engine; nothing is mocked. Hermetic: temp dirs only.

HONESTY NOTES (observed behavior, verified against the real code —
see also the Child B report):

* The Analyst package ``analyst_intelligence`` is built in parallel
  by another agent. Its tests below use ``pytest.importorskip`` so
  this file runs green before the package lands and exercises it the
  moment it does. Skips are reported, never disguised as passes.
* The bridge's entry gate is the record's *qualification* (per each
  strategy's own logic) plus the Command Analyst's disposition — NOT
  the canonical record's ``risk_approval_status`` field. That field
  is a status label the bridge stamps UNAPPROVED on every decision
  it produces; test_risk_approval_status_is_a_label_not_a_gate pins
  the observed behavior in both directions.
* The event-level ``approved`` flag DOES gate Strategy B, one layer
  down: without it (absent or False) Bot B never qualifies the
  setup, and the bridge then rejects the record NOT_QUALIFIED.

Offline: a placeholder MONGO_URL is set before importing server (the
motor client is lazy and is rebound by the bridge before any use).
"""

import copy
import importlib.util
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")  # never contacted

import paper_bridge as pb  # noqa: E402

ET = ZoneInfo("America/New_York")


def _load_module(name, filename):
    path = Path(__file__).with_name(filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


acc = _load_module("pb_acceptance_for_risk_gate",
                   "test_paper_bridge_acceptance.py")
Harness = acc.Harness


@pytest.fixture()
def harness(tmp_path):
    h = Harness(tmp_path)
    yield h
    h.close()


def _b_pipeline_record(h, **event_over):
    """A Strategy B record from a pipeline event with overrides —
    used to vary the event-level ``approved`` flag."""
    bars = acc._long_fixture()
    ev = acc._b_event(bars)
    ev.update(event_over)
    pipe = h.pipeline_at(acc._last_dt(bars) + timedelta(seconds=30))
    return pipe.process_event(ev)["record"]


def _journal_reasons(bridge):
    return [e["bridge"].get("reason") for e in bridge.journal_entries()
            if e.get("action") == "REJECTED"]


# ---------------------------------------------------------------------------
# §7.13–14 — the Analyst package has no order API and its output
# carries no order-shaped fields. (Skipped until the package lands.)
# ---------------------------------------------------------------------------

def _sample_candles_1m():
    """Deterministic 1-minute candles in the repo's fixture shape."""
    base = (1_700_000_000 // 900) * 900
    candles = []
    price = 100.0
    for i in range(120):
        drift = -0.05 if i < 60 else 0.05
        o = price
        c = price + drift
        candles.append({"time": base + i * 60, "open": o,
                        "high": max(o, c) + 0.25,
                        "low": min(o, c) - 0.25, "close": c,
                        "volume": 100})
        price = c
    return candles


def test_analyst_package_exposes_no_order_api():
    ai = pytest.importorskip(
        "analyst_intelligence",
        reason="analyst_intelligence package not yet present in this tree")
    assert callable(ai.analyze)
    forbidden_fragments = ("order", "execute", "place", "submit",
                           "broker")
    offenders = []
    for name in dir(ai):
        if name.startswith("__"):
            continue
        lowered = name.lower()
        if any(frag in lowered for frag in forbidden_fragments):
            if callable(getattr(ai, name)):
                offenders.append(name)
    assert offenders == [], (
        f"analyst_intelligence exposes order-like callables: {offenders}")


_ORDER_LIKE_KEYS = {"order", "orders", "qty", "quantity", "side",
                    "stop_price", "broker"}


def _all_keys(obj):
    keys = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(str(k))
            keys |= _all_keys(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            keys |= _all_keys(v)
    return keys


def test_analyst_output_contract_and_no_order_keys():
    ai = pytest.importorskip(
        "analyst_intelligence",
        reason="analyst_intelligence package not yet present in this tree")
    out = ai.analyze(_sample_candles_1m(), now_ts=1_700_000_000,
                     instrument="MNQ")
    expected = {"timestamp", "instrument", "data_quality",
                "market_structure", "swing_highs", "swing_lows",
                "range", "vwap_context", "tf_assessments",
                "directional_context", "confidence", "reasons_for",
                "reasons_against", "invalidating_conditions",
                "analyst_status", "recommendation"}
    missing = expected - set(out)
    assert missing == set(), f"analyze() output missing keys: {missing}"
    assert out["instrument"] == "MNQ"
    assert out["recommendation"] in ("OBSERVE", "WAIT",
                                     "PROPOSE_FOR_REVIEW")
    leaked = _ORDER_LIKE_KEYS & _all_keys(out)
    assert leaked == set(), (
        f"analyze() output carries order-like keys: {sorted(leaked)}")


def test_analyst_is_deterministic_and_output_only():
    ai = pytest.importorskip(
        "analyst_intelligence",
        reason="analyst_intelligence package not yet present in this tree")
    candles = _sample_candles_1m()
    snapshot = copy.deepcopy(candles)
    first = ai.analyze(candles, now_ts=1_700_000_000, instrument="MNQ")
    second = ai.analyze(candles, now_ts=1_700_000_000, instrument="MNQ")
    # Same input => identical output (no hidden state, no I/O-driven
    # variance), and the caller's candles are not mutated.
    assert first == second
    assert candles == snapshot


# ---------------------------------------------------------------------------
# §7.15 — the Analyst / a proposal cannot bypass the Strategy B gate.
# The gate chain is: pipeline qualification (which itself requires
# the event's founder ``approved`` flag for Strategy B) -> Command
# Analyst disposition -> bridge state gates -> profile risk checks.
# ---------------------------------------------------------------------------

def test_event_without_approved_flag_never_qualifies(harness):
    # approved ABSENT: Bot B reports the setup as
    # pending_parameters_or_confirmation / NO_TRADE, and the bridge
    # rejects the record NOT_QUALIFIED — journaled, no position.
    bars = acc._long_fixture()
    ev = acc._b_event(bars)
    del ev["approved"]
    pipe = harness.pipeline_at(acc._last_dt(bars) + timedelta(seconds=30))
    rec = pipe.process_event(ev)["record"]
    assert rec["classification"]["qualification_status"] == \
        "pending_parameters_or_confirmation"

    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "REJECTED"
    assert res["reason"] == pb.R_NOT_QUALIFIED
    assert pb.R_NOT_QUALIFIED in _journal_reasons(harness.bridge)
    stored = harness.bridge._get_execution(rec["signal_id"])
    assert stored["status"] == "REJECTED"
    assert stored["reason"] == pb.R_NOT_QUALIFIED
    assert harness.bridge.status()["paper"]["position"]["side"] is None


def test_event_approved_false_never_qualifies(harness):
    rec = _b_pipeline_record(harness, approved=False)
    assert rec["classification"]["qualification_status"] != "qualified"
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "REJECTED"
    assert res["reason"] == pb.R_NOT_QUALIFIED
    assert harness.bridge.status()["paper"]["position"]["side"] is None


def test_qualified_record_alone_does_not_execute_while_paused(harness):
    # A fully qualified (PROPOSE-style) record is NOT execution
    # authority: with automation in its default paused state the
    # bridge rejects and journals AUTOMATION_PAUSED.
    out = harness.b_record()
    rec = out["record"]
    assert rec["classification"]["qualification_status"] == "qualified"
    assert harness.bridge.automation_paused is True  # Stage 2 default
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "REJECTED"
    assert res["reason"] == pb.R_AUTOMATION_PAUSED
    assert pb.R_AUTOMATION_PAUSED in _journal_reasons(harness.bridge)
    assert harness.bridge.status()["paper"]["position"]["side"] is None


def test_risk_approval_status_is_a_label_not_a_gate(harness):
    # DOCUMENTED BEHAVIOR (not a pass/fail of the directive's hope):
    # the canonical record's risk_approval_status is UNAPPROVED by
    # design, yet a qualified Strategy B record still executes in
    # simulation under the founder-approved PAPER profile — the
    # bridge never reads the record's field as a gate, and it stamps
    # UNAPPROVED on its own decision either way. Mutating the field
    # to "APPROVED" changes nothing: the stamp stays UNAPPROVED.
    out = harness.b_record()
    rec = out["record"]
    assert rec["risk"]["risk_approval_status"] == "UNAPPROVED"
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "EXECUTED"
    assert res["risk_decision"]["risk_approval_status"] == "UNAPPROVED"

    harness2_rec = copy.deepcopy(rec)
    harness2_rec["signal_id"] = "mutated-approval-status"
    harness2_rec["risk"]["risk_approval_status"] = "APPROVED"
    # Same bridge would reject on POSITION_ALREADY_OPEN; the stamp
    # check is on the rejection's risk decision, which also carries
    # the bridge-stamped label.
    res2 = harness.bridge.execute_record(harness2_rec)
    assert res2["risk_decision"]["risk_approval_status"] == "UNAPPROVED"


def test_strategy_a_record_is_held_attended_only(harness):
    # Strategy A automation scope is ATTENDED_ONLY: even a qualified,
    # Analyst-passed A record is held, never auto-executed — before
    # AND after an automation resume.
    out = harness.a_record(structural_stop=26050.0)
    rec = out["record"]
    assert rec["classification"]["qualification_status"] == \
        "qualified_alert_reported"
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "HELD"
    assert res["reason"] == pb.R_HELD_ATTENDED
    harness.bridge.set_automation_paused(False)
    stored = harness.bridge._get_execution(rec["signal_id"])
    assert stored["status"] == "HELD"
    assert harness.bridge.status()["paper"]["position"]["side"] is None


def test_record_carrying_quantity_is_blocked_not_honored(harness):
    # A canonical record must carry NO quantity while risk is
    # UNAPPROVED. Mutating one in post-journaling does not get the
    # bridge to honor it: the record is rejected at the Analyst gate
    # (observed reason ANALYST_BLOCKED) and no position is opened.
    out = harness.b_record()
    rec = copy.deepcopy(out["record"])
    rec["risk"]["quantity"] = 5
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "REJECTED"
    assert res["reason"] == pb.R_ANALYST_BLOCKED
    assert harness.bridge.status()["paper"]["position"]["side"] is None


# ---------------------------------------------------------------------------
# §7.16–19 — state gates: kill switch (checked BEFORE the pause gate,
# per paper_bridge._execute_record_locked's gate order) and pause.
# ---------------------------------------------------------------------------

def test_kill_switch_blocks_even_when_resumed(harness):
    out = harness.b_record()
    harness.bridge.set_automation_paused(False)
    harness.bridge.server._operator_state["kill_switch"] = True
    res = harness.bridge.execute_record(out["record"])
    assert res["status"] == "REJECTED"
    assert res["reason"] == pb.R_KILL_SWITCH
    assert pb.R_KILL_SWITCH in _journal_reasons(harness.bridge)
    assert harness.bridge.status()["paper"]["position"]["side"] is None


def test_kill_switch_is_checked_before_pause_gate(harness):
    # Both gates closed (kill on, automation still at its paused
    # default): the journaled reason is KILL_SWITCH_ACTIVE, proving
    # the kill switch is evaluated first in the real code path.
    out = harness.b_record()
    assert harness.bridge.automation_paused is True
    harness.bridge.server._operator_state["kill_switch"] = True
    res = harness.bridge.execute_record(out["record"])
    assert res["status"] == "REJECTED"
    assert res["reason"] == pb.R_KILL_SWITCH


# ---------------------------------------------------------------------------
# §7.17–20 — the Strategy B paper profile through the real bridge.
# ---------------------------------------------------------------------------

def test_qty_forced_to_profile_one_mnq(harness):
    assert pb.PAPER_PROFILE_QTY == 1
    profile = pb.strategy_b_paper_profile_block()
    assert profile["qty"] == 1
    out = harness.b_record()
    rec = out["record"]
    # The canonical record itself carries no quantity.
    assert rec["risk"]["quantity"] is None
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "EXECUTED"
    assert res["order"]["qty"] == 1
    assert res["order"]["resulting_position"]["qty"] == 1


def test_risk_cap_boundary_exactly_369_within_cap(harness):
    # 728 stop ticks x $0.50 = $364.00 + $4.00 fees + $1.00
    # slippage = exactly $369.00 — at the cap is within it
    # (founder decision, Dec 5, 2026: cap raised $200 -> $369).
    # 728 stop ticks is inside the bracket ceiling
    # (MAX_BRACKET_TICKS = 6,000 since the founder ruling of
    # Dec 11, 2026) — the record executes.
    rec = acc._b_record_with(harness, entry=200.0, stop=18.0,
                             range_low=100.0, range_high=260.0)
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    planned = res["risk_decision"]["planned_risk"]
    assert planned["stop_ticks"] == 728
    assert planned["total"] == 369.00
    assert planned["within_cap"] is True
    assert res["status"] == "EXECUTED"


def test_risk_cap_369_50_rejected_risk_cap_exceeded(harness):
    # One tick past: 729 ticks = $364.50 + $5.00 = $369.50 planned.
    rec = acc._b_record_with(harness, entry=200.0, stop=17.75,
                             range_low=100.0, range_high=260.0)
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "REJECTED"
    assert res["reason"] == pb.R_RISK_CAP
    planned = res["risk_decision"]["planned_risk"]
    assert planned["stop_ticks"] == 729
    assert planned["total"] == 369.50
    assert planned["within_cap"] is False
    assert pb.R_RISK_CAP in _journal_reasons(harness.bridge)
    assert harness.bridge.status()["paper"]["position"]["side"] is None


def test_stop_used_exactly_never_widened_or_narrowed(harness):
    # 301-tick long: the recorded structural stop (85.0) is the
    # executed bracket stop, exactly — not widened to the cap and
    # not narrowed to fit anything.
    rec = acc._b_record_with(harness, entry=160.25, stop=85.0,
                             range_low=85.0, range_high=200.0)
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "EXECUTED"
    assert res["order"]["sl_price"] == 85.0
    assert res["risk_decision"]["structural_stop"] == 85.0
    # And an over-cap stop is REJECTED, never resized to fit the cap
    # (the 729-tick case above takes no position at all).


def test_target_is_opposite_range_boundary_long(harness):
    rec = acc._b_record_with(harness, entry=160.25, stop=85.0,
                             range_low=85.0, range_high=200.0)
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "EXECUTED"
    assert res["order"]["tp_price"] == 200.0  # LONG -> range_high


def test_target_is_opposite_range_boundary_short(harness):
    # Separate harness on purpose: two live bridges would share the
    # Stage 2 server module's global operator state.
    rec_s = acc._b_record_with(
        harness, entry=100.0, stop=175.25, range_low=60.0,
        range_high=176.0, bars=acc._short_bars())
    assert rec_s["classification"]["classification"] == "SHORT"
    harness.bridge.set_automation_paused(False)
    res_s = harness.bridge.execute_record(rec_s)
    assert res_s["status"] == "EXECUTED"
    assert res_s["order"]["tp_price"] == 60.0  # SHORT -> range_low
    assert res_s["order"]["sl_price"] == 175.25


def test_missing_range_data_rejected_no_invented_target(harness):
    out = harness.b_record()
    rec = copy.deepcopy(out["record"])
    rec["market_state"]["range_high"] = None
    rec["market_state"]["range_low"] = None
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "REJECTED"
    assert res["reason"] == pb.R_EXIT_MISSING
    assert "target" not in res["risk_decision"]
    assert harness.bridge.status()["paper"]["position"]["side"] is None


def test_time_exit_scheduled_at_1530_et(harness):
    # Mechanism 1 (Amendment A1): the scheduler fires at 15:30 ET on
    # the position's session date (fixture session: 2023-11-14 ET).
    out = harness.b_record()
    harness.bridge.set_automation_paused(False)
    assert harness.bridge.execute_record(out["record"])["status"] == \
        "EXECUTED"
    assert harness.bridge.on_price(
        110.0, ts=datetime(2023, 11, 14, 15, 0, tzinfo=ET)) is None
    assert harness.bridge.tick_time_exit(
        datetime(2023, 11, 14, 15, 29, tzinfo=ET)) is None
    assert harness.bridge.status()["paper"]["position"]["side"] == "LONG"
    exit_entry = harness.bridge.tick_time_exit(
        datetime(2023, 11, 14, 15, 30, tzinfo=ET))
    assert exit_entry["exit_reason"] == "TIME_EXIT"
    assert exit_entry["time_exit"]["mechanism"] == "SCHEDULED"
    assert exit_entry["fill_price"] == 110.0
    assert harness.bridge.status()["paper"]["position"]["side"] is None
    # No double fire on a later tick.
    assert harness.bridge.tick_time_exit(
        datetime(2023, 11, 14, 15, 35, tzinfo=ET)) is None


# ---------------------------------------------------------------------------
# §7.24 — restart / recovery: a fresh bridge over the same state
# recovers the open position exactly once and creates nothing new.
# ---------------------------------------------------------------------------

def test_restart_recovers_position_exactly_once_no_duplicate(tmp_path):
    h1 = Harness(tmp_path)
    out = h1.b_record()
    rec = out["record"]
    h1.bridge.set_automation_paused(False)
    assert h1.bridge.execute_record(rec)["status"] == "EXECUTED"
    h1.close()

    h2 = Harness(tmp_path)
    try:
        status = h2.bridge.status()
        assert status["paper"]["position"]["side"] == "LONG"
        assert status["paper"]["position"]["qty"] == 1
        execs = status["paper"]["executions"]
        assert len(execs) == 1 and execs[0]["status"] == "OPEN"
        # Replay of the same record is a DUPLICATE — no second
        # position, no second execution row.
        assert h2.bridge.execute_record(rec)["status"] == "DUPLICATE"
        status2 = h2.bridge.status()
        assert len(status2["paper"]["executions"]) == 1
        assert status2["paper"]["position"]["qty"] == 1
    finally:
        h2.close()
