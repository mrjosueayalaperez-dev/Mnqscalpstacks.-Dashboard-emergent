"""§2 candidate-correction tests (Dec 2, 2026) — LOCAL analyst branch.

Two corrections are proven here, each with the negative case first:

§2A — operational risk-approval gate (paper_bridge step 4c).
Before the correction, a qualified Strategy B record executed
(simulated) whenever automation was resumed, while
``risk_approval_status`` remained UNAPPROVED — the status was only
stamped into journal entries, never consulted. These tests prove:
  (i)  a fresh DEFAULT bridge (production-like construction: no
       test-scoped authorization) rejects a qualified record with
       RISK_NOT_APPROVED even after an operator resume;
  (ii) test-scoped authorization is instance-bound: it does not
       persist in the journal DB and does not transfer to a fresh
       default bridge over the same DB;
  (iii) a harness resume cannot change the ambient (production)
       pause state: close() restores the pre-construction snapshot
       and every newly constructed bridge starts paused;
  (iv) the gate is consulted immediately before simulated execution
       and after the kill switch: kill-switch ON still rejects with
       KILL_SWITCH_ACTIVE, and setting the operator state's
       risk_approval_status to APPROVED (the field the gate reads —
       no production mechanism sets it) lets the SAME record
       re-evaluate and execute, journaled as
       OPERATIONAL_RISK_APPROVAL;
  (v)  journal entries preserve the three-way distinction: a
       test-scoped fill is journaled with
       execution_authorization_basis="TEST_SCOPED" while
       risk_approval_status stays UNAPPROVED and the fill stays
       SIMULATED / SIM_LOG_ONLY.

§2B — candle-completion contract (analyst_intelligence.core).
A trailing 15m bucket built from fewer than 15 1-minute candles is
still forming. These tests feed data whose final candle is
incomplete and prove it cannot break a range, cannot confirm a
swing, and cannot complete a touch — and that the SAME prices,
supplied as a completed bucket, do break the range (the exclusion
is about completeness, not about the prices).

Offline, temp-dir state only — the §8 harness pattern.
"""

import importlib.util
import os
import sys
from datetime import timedelta

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")  # never contacted

import paper_bridge as pb  # noqa: E402
from analyst_intelligence.core import analyze  # noqa: E402


def _load(name, filename):
    path = os.path.join(os.path.dirname(__file__), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


e2e = _load("e2e_harness_for_section2", "test_analyst_e2e_harness.py")


def _qualified_record(harness):
    bars = e2e._acceptance_long_bars()
    rec = harness.qualified_record(
        e2e._recorded_shape_analysis(), bars, approved=True)
    assert rec["classification"]["qualification_status"] == "qualified"
    return rec


def _journal_reasons(bridge):
    return [(e.get("bridge") or {}).get("reason")
            for e in bridge.journal_entries()]


# ---------------------------------------------------------------------------
# §2A — the risk-approval gate
# ---------------------------------------------------------------------------

def test_default_bridge_rejects_qualified_record_while_unapproved(tmp_path):
    """(i) + (iv): production-like bridge — resume is NOT enough."""
    h = e2e.Harness(tmp_path)
    rec = _qualified_record(h)
    h.close()

    # Fresh DEFAULT bridge over the same temp DBs: the construction
    # paper_bridge_api.get_bridge performs (no test authorization).
    b = pb.PaperBridge(db_path=str(tmp_path / "bridge.db"),
                       signal_store_path=str(tmp_path / "signals.db"))
    try:
        assert b.automation_paused is True
        assert b.status()["risk"]["execution_authorization_basis"] is None
        b.set_automation_paused(False)  # the operator resume
        res = b.execute_record(rec)
        assert res["status"] == "REJECTED"
        assert res["reason"] == pb.R_RISK_NOT_APPROVED == "RISK_NOT_APPROVED"
        assert res["risk_decision"]["risk_approval_status"] == "UNAPPROVED"
        assert b.status()["paper"]["position"]["side"] is None
        assert pb.R_RISK_NOT_APPROVED in _journal_reasons(b)

        # (iv) gate ORDER: the kill switch is checked before the
        # approval gate, and the rejection is state-dependent — the
        # same record re-evaluates when the state changes.
        b.server._operator_state["kill_switch"] = True
        res2 = b.execute_record(rec)
        assert res2["status"] == "REJECTED"
        assert res2["reason"] == pb.R_KILL_SWITCH
        b.server._operator_state["kill_switch"] = False

        # (iv) the gate consults the operator state's approval field
        # (the intended mechanism — the same field the Analyst risk
        # gate reads). NO production mechanism sets this field; a
        # test sets it here only to prove the consultation happens
        # immediately before execution.
        b.server._operator_state["risk_approval_status"] = "APPROVED"
        res3 = b.execute_record(rec)
        assert res3["status"] == "EXECUTED"
        exec_entries = [e for e in b.journal_entries()
                        if (e.get("bridge") or {}).get(
                            "execution_authorization_basis")
                        == "OPERATIONAL_RISK_APPROVAL"]
        assert len(exec_entries) == 1
        # The record-level stamp is unchanged by design.
        assert exec_entries[0]["bridge"]["risk_approval_status"] \
            == "UNAPPROVED"
    finally:
        b.close()


def test_test_scoped_fill_journals_the_distinction(tmp_path):
    """(v): test authorization != operational approval != execution."""
    h = e2e.Harness(tmp_path)
    try:
        rec = _qualified_record(h)
        h.bridge.set_automation_paused(False)
        res = h.bridge.execute_record(rec)
        assert res["status"] == "EXECUTED"
        order = res["order"]
        assert order["fill_price_source"] == "SIMULATED"
        assert order["phase"] == "SIM_LOG_ONLY"
        bridge_block = order["bridge"]
        assert bridge_block["execution_authorization_basis"] == "TEST_SCOPED"
        assert bridge_block["risk_approval_status"] == "UNAPPROVED"
        assert res["risk_decision"]["execution_authorization_basis"] \
            == "TEST_SCOPED"
        status = h.bridge.status()
        assert status["risk"]["execution_authorization_basis"] \
            == "TEST_SCOPED"
        assert status["risk"]["risk_approval_status"] == "UNAPPROVED"
        assert status["risk"]["operational_risk_approval"] == "UNAPPROVED"
    finally:
        h.close()


def test_test_authorization_does_not_leak_across_instances_or_db(tmp_path):
    """(ii): authorization lives in the instance, nowhere else."""
    h = e2e.Harness(tmp_path)
    rec = _qualified_record(h)
    h.bridge.set_automation_paused(False)
    assert h.bridge.execute_record(rec)["status"] == "EXECUTED"
    h.close()

    b = pb.PaperBridge(db_path=str(tmp_path / "bridge.db"),
                       signal_store_path=str(tmp_path / "signals.db"))
    try:
        assert b._test_execution_authorization is False
        assert b.status()["risk"]["execution_authorization_basis"] is None
        # Re-presenting the executed record is a DUPLICATE — never a
        # second execution riding on the earlier test authorization.
        assert b.execute_record(rec)["status"] == "DUPLICATE"
        assert e2e._journal_actions(b).count("EXECUTION") == 1
    finally:
        b.close()


def test_harness_resume_cannot_change_ambient_pause_state(tmp_path):
    """(iii): resume is instance-scoped; construction starts paused;
    close() restores the exact pre-construction operator state."""
    import copy
    srv = pb._load_server()
    ambient = copy.deepcopy(srv._operator_state)

    b1 = pb.PaperBridge(db_path=str(tmp_path / "a.db"),
                        signal_store_path=str(tmp_path / "a.db"),
                        test_execution_authorization=True)
    assert b1.automation_paused is True  # construction resets to paused
    b1.set_automation_paused(False)
    assert b1.automation_paused is False
    b1.close()
    assert srv._operator_state == ambient  # restored exactly

    b2 = pb.PaperBridge(db_path=str(tmp_path / "b.db"),
                        signal_store_path=str(tmp_path / "b.db"))
    try:
        assert b2.automation_paused is True
    finally:
        b2.close()
    assert srv._operator_state == ambient


# ---------------------------------------------------------------------------
# §2B — candle completion (core.analyze)
# ---------------------------------------------------------------------------

T0 = (1_700_000_000 // 900) * 900

RANGE_SPECS = [
    (106.0, 106.25, 103.0, 103.5), (103.5, 104.0, 100.5, 101.0),
    (101.0, 101.5, 99.75, 100.5), (100.5, 106.0, 100.25, 105.5),
    (105.5, 110.25, 105.0, 109.5), (109.5, 109.5, 102.0, 102.5),
    (102.5, 103.0, 99.75, 100.5), (100.5, 106.0, 100.5, 105.5),
    (105.5, 110.25, 105.0, 109.5), (109.5, 109.75, 103.0, 103.5),
    (103.5, 107.0, 101.0, 106.5), (106.5, 108.0, 101.5, 101.5),
    (101.5, 106.0, 100.75, 105.5), (105.5, 107.5, 102.0, 102.5),
    (101.0, 101.25, 99.8, 100.2), (100.0, 104.25, 99.5, 104.0),
]


def _emit_15m(add, o, h, l, c):
    """Emit the 15 1m candles of one 15m bar with exact aggregated
    OHLC (the harness waypoint construction)."""
    if c >= o:
        wps = [(0, o), (5, l + 0.25), (10, h - 0.25), (15, c)]
    else:
        wps = [(0, o), (5, h - 0.25), (10, l + 0.25), (15, c)]
    pts = []
    for (m0, p0), (m1, p1) in zip(wps, wps[1:]):
        for i in range(m0, m1):
            pts.append(round(p0 + (p1 - p0) * (i - m0) / (m1 - m0), 4))
    pts.append(round(c, 4))
    for i in range(15):
        oo, cc = pts[i], pts[i + 1]
        add(oo, min(max(oo, cc) + 0.25, h),
            max(min(oo, cc) - 0.25, l), cc)


def _candles(specs, partial_last=None):
    bars = []
    i = 0

    def add(o, h, l, c):
        nonlocal i
        bars.append({"time": T0 + i * 60, "open": o, "high": h,
                     "low": l, "close": c})
        i += 1

    for (o, h, l, c) in specs:
        _emit_15m(add, o, h, l, c)
    if partial_last is not None:
        # A still-forming final 15m bar: only the first N 1m candles
        # of its slot exist so far.
        o, h, l, c, n = partial_last
        full = []

        def collect(oo, hh, ll, cc):
            full.append({"open": oo, "high": hh, "low": ll, "close": cc})

        _emit_15m(collect, o, h, l, c)
        for k in range(n):
            add(full[k]["open"], full[k]["high"], full[k]["low"],
                full[k]["close"])
    return bars


def _analyze(bars):
    return analyze(bars, now_ts=bars[-1]["time"] + 30, instrument="MNQ")


def test_incomplete_trailing_bar_cannot_break_range():
    full = _candles(RANGE_SPECS)
    base = _analyze(full)
    assert base["range"]["state"] == "ACTIVE"
    assert base["data_quality"]["incomplete_trailing_bars_excluded"] == 0

    # The still-forming bar closes at 115 — beyond the 110.25 high.
    partial = _candles(RANGE_SPECS,
                       partial_last=(112.0, 115.5, 111.5, 115.0, 5))
    res = _analyze(partial)
    assert res["data_quality"]["incomplete_trailing_bars_excluded"] == 1
    assert res["range"]["state"] == "ACTIVE"  # NOT broken by a forming bar
    assert res["range"]["high"] == 110.25 and res["range"]["low"] == 99.75

    # The SAME bar, completed (all 15 candles), DOES break the range:
    # the exclusion is about completeness, not the prices.
    completed = _candles(RANGE_SPECS + [(112.0, 115.5, 111.5, 115.0)])
    res2 = _analyze(completed)
    assert res2["range"]["state"] in ("BROKEN", "INVALIDATED")
    assert res2["recommendation"] != "PROPOSE_FOR_REVIEW"


def test_incomplete_trailing_bar_cannot_confirm_swing():
    specs = [
        (100.0, 101.0, 99.0, 100.0), (100.0, 102.0, 99.0, 101.0),
        (101.0, 103.0, 100.0, 102.0), (102.0, 104.0, 101.0, 103.0),
        (103.0, 105.0, 102.0, 104.0), (104.0, 120.0, 103.0, 110.0),
        (105.0, 106.0, 100.0, 101.0),
    ]
    # Bar 5 (high 120) has only ONE completed bar after it; the
    # trailing partial bar would be its second confirming bar.
    bars = _candles(specs, partial_last=(102.0, 105.0, 101.0, 102.0, 5))
    res = _analyze(bars)
    assert res["data_quality"]["incomplete_trailing_bars_excluded"] == 1
    assert all(s["price"] != 120.0 for s in res["swing_highs"])
    assert all(s["bar_index"] != 5 for s in res["swing_highs"])

    # Completed, the same bar confirms the pivot (control case).
    bars_full = _candles(specs + [(102.0, 105.0, 101.0, 102.0)])
    res2 = _analyze(bars_full)
    assert any(s["price"] == 120.0 and s["bar_index"] == 5
               for s in res2["swing_highs"])


def test_incomplete_trailing_bar_cannot_complete_touch():
    specs = [
        (103.0, 104.0, 102.0, 103.0), (103.0, 106.0, 103.0, 105.0),
        (105.0, 110.0, 104.0, 107.0),   # swing HIGH 110 (touch #1)
        (107.0, 107.0, 101.0, 102.0),
        (102.0, 105.0, 100.0, 101.0),   # swing LOW 100 (touch #1)
        (104.0, 108.0, 103.0, 108.0),   # no high touch (108 < 109)
        (108.0, 108.5, 100.5, 102.0),   # low touch #2
        (105.0, 108.0, 104.0, 106.0),   # no high touch
    ]
    # The forming bar reaches 109.75 — within tolerance of the 110
    # high — which WOULD be high touch #2 if it were completed.
    bars = _candles(specs, partial_last=(106.0, 109.75, 105.0, 107.0, 5))
    res = _analyze(bars)
    assert res["data_quality"]["incomplete_trailing_bars_excluded"] == 1
    assert res["range"]["touches_high"] == 1
    assert res["range"]["state"] == "DEVELOPING"
    assert res["recommendation"] != "PROPOSE_FOR_REVIEW"

    # Completed, the same bar completes the touch and the range is
    # ACTIVE (control case).
    bars_full = _candles(specs + [(106.0, 109.75, 105.0, 107.0)])
    res2 = _analyze(bars_full)
    assert res2["range"]["touches_high"] == 2
    assert res2["range"]["state"] == "ACTIVE"
