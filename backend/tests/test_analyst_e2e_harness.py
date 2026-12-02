"""CONTROLLED TEST — isolated Analyst → Strategy B paper-bridge harness.

CONTROLLED TEST ONLY. This file is an isolated, reproducible harness
that runs in pytest ``tmp_path`` directories with synthetic candles.
It is NOT a deployed paper session, it produces NO deployed-session
evidence, and it must never be described as one: deployed paper
sessions remain 0/20. Nothing here touches a network, a live feed,
production state, or any database outside the per-test temp dirs.

Chain under test (Master Build Directive §8)::

    synthetic 1m candles (known two-sided range, known by construction)
      -> analyst_intelligence.analyze()          (Child A package)
      -> harness translation (this file)          (see mapping below)
      -> signal_pipeline.SignalPipeline           (canonical record)
      -> paper_bridge.PaperBridge                 (Strategy B gate)
      -> Stage 2 paper engine                     (SIMULATED fills)
      -> bridge SQLite journal                    (read back + asserted)

Event-translation mapping (Analyst output -> bridge event fields)
-----------------------------------------------------------------
The bridge does NOT consume Analyst output directly. Following the
existing pipeline/tests (``test_paper_bridge_acceptance.py``), the
harness first builds a Strategy B *pipeline event* and lets the real
pipeline produce the canonical record the bridge executes:

    analysis["range"]["high"]        -> event["range_high"]
    analysis["range"]["low"]         -> event["range_low"]
    candles (the same 1m bars)       -> event["bars_1m"]
    harness ``approved`` argument    -> event["approved"]
    fixed harness constants          -> event["event_kind"]="strategy_b",
                                        event["contract"]="MNQZ6",
                                        event["data_provider"]=
                                          "FIXTURE — synthetic bars, no live feed",
                                        event["data_source"]="test_fixture",
                                        event["risk_limit_dollars"]=500,
                                        event["candle_closed"]=True,
                                        event["exit_conditions"]=EXITS

``approved`` is the operator/founder approval of the proposal. It is
an explicit harness argument, defaulting to False: a proposal WITHOUT
approval is translated with ``approved=False``, Bot B then records it
as pending-parameters / not qualified, and the bridge rejects it with
``NOT_QUALIFIED`` — it cannot reach simulated execution even after a
resume (test (c)).

Direction / entry / stop / target are NOT translated by the harness:
they are derived by the real Bot B detector from the bars + supplied
range (record ``classification`` / ``risk.proposed_entry`` /
``risk.structural_stop``), and the bridge takes its target from the
record's own ``market_state.range_high`` / ``range_low`` — the
opposite 15-minute range boundary, per the founder-approved Strategy
B paper profile (1 MNQ, planned risk = stop ticks x $0.50 + $4.00
estimated fees + $1.00 estimated slippage <= $200.00, stop never
widened, 16:00 ET time exit).

WAIT / OBSERVE handling (test (g)): :func:`translate_to_bridge_event`
REFUSES any recommendation other than ``PROPOSE_FOR_REVIEW`` by
raising :class:`HarnessRefusal`. A WAIT/OBSERVE analysis therefore
produces no pipeline event, no canonical record, and no bridge event
at all in this harness flow.

Real-API notes (where the real bridge differs from a naive sketch)
------------------------------------------------------------------
* Resume is ``PaperBridge.set_automation_paused(False)`` — the same
  operator control a founder resume uses (mirrors
  POST /operator/control/resume). Automation is paused by default.
* There is no kill-switch setter on the bridge; the kill switch is
  operator state, set the way Stage 2's own tests set it:
  ``bridge.server._operator_state["kill_switch"] = True``. The bridge
  checks it before the paused gate and rejects with
  ``KILL_SWITCH_ACTIVE`` (``paper_bridge.R_KILL_SWITCH``).
* A paused rejection is ``AUTOMATION_PAUSED``
  (``paper_bridge.R_AUTOMATION_PAUSED``) and is state-dependent: the
  same record may be re-presented after resume and is re-evaluated,
  with both attempts kept in the journal.
* Executed outcomes carry ``order["fill_price_source"] == "SIMULATED"``
  and ``phase == "SIM_LOG_ONLY"``; ``risk_approval_status`` stays
  ``UNAPPROVED`` everywhere.
* Journal schema: ``journal_entries()`` returns the entry dicts only
  (the table's ``kind`` column is not included). Bridge-built entries
  carry ``action`` verbatim (REJECTED / HELD / DUPLICATE); execution
  entries are the engine's order entries, whose ``action`` is the
  order side (BUY / SELL) with the outcome in
  ``bridge.risk_decision.outcome``. ``_journal_actions`` reads the
  journal in this schema.
* If ``analyst_intelligence`` is not importable yet (it is built in
  parallel), the analyze()-driven tests skip with that reason instead
  of failing; the gate-semantics tests (kill switch, no-approval,
  WAIT refusal, restart) run against a recorded-shape analysis
  fixture built from the known acceptance range, so they stay
  meaningful independently. No Analyst rule is weakened anywhere in
  this file: if neither candidate fixture earns PROPOSE_FOR_REVIEW
  from the real ``analyze()``, the E2E test FAILS with the Analyst's
  own reasons dumped, and the fixture — not the Analyst — is what
  must be fixed.
"""

import copy
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")  # never contacted

import paper_bridge as pb  # noqa: E402
import signal_pipeline as sp  # noqa: E402

try:  # Child A package, built in parallel with this harness.
    from analyst_intelligence import analyze as _analyze
    ANALYST_AVAILABLE = True
    ANALYST_SKIP_REASON = ""
except Exception as exc:  # noqa: BLE001 - availability is reported, not hidden
    _analyze = None
    ANALYST_AVAILABLE = False
    ANALYST_SKIP_REASON = f"analyst_intelligence not importable: {exc!r}"

T0 = (1_700_000_000 // 900) * 900
EXITS = "PAPER: exit on close back through the boundary"

requires_analyst = pytest.mark.skipif(
    not ANALYST_AVAILABLE, reason=ANALYST_SKIP_REASON or "analyst unavailable")


class HarnessRefusal(ValueError):
    """The harness itself refuses to translate this analysis."""


# ---------------------------------------------------------------------------
# Synthetic candles — known by construction
# ---------------------------------------------------------------------------

def _bar(t, o, h, l, c, v=100):
    return {"time": t, "open": o, "high": h, "low": l, "close": c, "volume": v}


def _acceptance_long_bars():
    """The acceptance suite's proven Strategy B LONG fixture: a fall
    into a 99-area base, a dip that prints the 85.0 structural low,
    then a rising, high-volume segment closing at the lower boundary
    of the supplied 85–130 range.

    NOTE (fix-loop item #1, Dec 2): as ANALYST input this fixture can
    never earn a proposal, by construction — it contains no
    confirmable swing pair. The 85.0 structural low prints on the
    FINAL 15m bar, where a pivot can never be confirmed (a pivot
    needs n bars after it), the preceding dip bar's low (91.7) is
    undercut by that final bar, and no 15m bar is a confirmed swing
    high. ``analyze()`` correctly returns OBSERVE / NO_SWING_PAIR for
    it. It was built for the Bot B detector with an externally
    supplied range, and it is kept unchanged for the gate-semantics
    tests below, which use it with the recorded-shape analysis."""
    bars = []
    i = 0

    def add(o, h, l, c, v):
        nonlocal i
        bars.append(_bar(T0 + i * 60, o, h, l, c, v))
        i += 1

    p = 118.0
    for _ in range(45):
        o = p; c = p - 18 / 45; add(o, o + 0.3, c - 0.3, c, 50); p = c
    for _k in range(45):
        o = 99.0; c = 99.0 + (0.2 if _k % 2 else -0.2)
        add(o, max(o, c) + 0.3, min(o, c) - 0.3, c, 200)
    p = 100.0
    for _ in range(15):
        o = p; c = p - 8 / 15; add(o, o + 0.3, c - 0.3, c, 300); p = c
    p = 91.0
    for k in range(15):
        o = p; c = p + 13 / 15
        add(o, c + 0.3, 85.0 if k == 0 else o - 0.3, c, 400); p = c
    return bars


def _emit_15m(add, o, h, l, c, v):
    """Emit the 15 1m bars of one 15m bar whose aggregated OHLC is
    exactly (o, h, l, c). The 1m path visits the bar's extremes at
    minutes 5 and 10 (low first for a rising bar, high first for a
    falling bar) and settles at the close; 1m wicks are +/-0.25,
    clamped so the aggregated extremes equal the specification."""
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
            max(min(oo, cc) - 0.25, l), cc, v)


def _range_oscillation_bars():
    """A two-sided range known by construction, specified directly as
    sixteen 15m bars (O, H, L, C) and synthesized to 1m bars by
    :func:`_emit_15m`, so every aggregated 15m bar is exact:

    - Swing LOW 99.75 confirmed at bars 2 and 6; swing HIGH 110.25
      confirmed at bars 4 and 8 (strict pivots, n=2 — each is the
      unique extreme of its +/-2-bar window).
    - Touch walk from the LAST pivots, per the Analyst's preserved
      prototype rule (pivot bar = touch #1, later bars count only
      forward): the high side is touched again at bar 9 (H 109.75,
      within the 1.0 tolerance, close back inside) for 2 touches;
      the low side is touched again at bars 7, 12, 14 and 15. No bar
      closes beyond either boundary anywhere, so the range is ACTIVE
      (established, unbroken) — not merely drawn that way.
    - It ends with the Strategy B setup at the LOWER boundary:
      bar 14 is a small bearish bar sitting on the low (body
      101.0 -> 100.2, low 99.8); bar 15 is a bullish-engulfing 15m
      bar (open 100.0, low 99.5, close 104.0) on high volume, with
      the three-chart framework aligned — Bot B R1–R7 all pass on
      this data against the Analyst's own 99.75–110.25 range.

    This replaces the previous five-leg construction, which could
    NOT establish a range under the Analyst's rules (fix-loop
    item #1, category A — fixture defect): its 30-minute legs made
    every top a two-bar plateau at the same extreme, so which bar
    became the "swing high" was decided by floating-point
    accumulation noise; only one swing low was ever confirmable;
    and the series ended at the low immediately after the final
    top, so after the last swing high (bar 8) price never returned
    to the high side — the high side had exactly one touch (the
    pivot itself) and the range correctly stayed DEVELOPING. The
    Analyst's counting was verified identical to the prototype
    kernel it preserves; the fixture was wrong, not the rule."""
    specs = [
        (106.0, 106.25, 103.0, 103.5),   # bar 0:  mid-range drift
        (103.5, 104.0, 100.5, 101.0),    # bar 1:  fall toward the low
        (101.0, 101.5, 99.75, 100.5),    # bar 2:  LOW visit 1 (swing low)
        (100.5, 106.0, 100.25, 105.5),   # bar 3:  rise
        (105.5, 110.25, 105.0, 109.5),   # bar 4:  HIGH visit 1 (swing high)
        (109.5, 109.5, 102.0, 102.5),    # bar 5:  fall
        (102.5, 103.0, 99.75, 100.5),    # bar 6:  LOW visit 2 (last swing low)
        (100.5, 106.0, 100.5, 105.5),    # bar 7:  rise (low touch)
        (105.5, 110.25, 105.0, 109.5),   # bar 8:  HIGH visit 2 (last swing high)
        (109.5, 109.75, 103.0, 103.5),   # bar 9:  fall (high touch #2)
        (103.5, 107.0, 101.0, 106.5),    # bar 10: mid-range rise
        (106.5, 108.0, 101.5, 101.5),    # bar 11: fall toward the low
        (101.5, 106.0, 100.75, 105.5),   # bar 12: mid-range rise (low touch)
        (105.5, 107.5, 102.0, 102.5),    # bar 13: drift down
        (101.0, 101.25, 99.8, 100.2),    # bar 14: penultimate, bearish at low
        (100.0, 104.25, 99.5, 104.0),    # bar 15: bullish engulfing at low
    ]
    bars = []
    i = 0

    def add(o, h, l, c, v):
        nonlocal i
        bars.append(_bar(T0 + i * 60, o, h, l, c, v))
        i += 1

    for k, (o, h, l, c) in enumerate(specs):
        _emit_15m(add, o, h, l, c, 1000 if k == len(specs) - 1 else 50)
    return bars


def _last_dt(bars):
    return datetime.fromtimestamp(bars[-1]["time"], tz=timezone.utc)


# ---------------------------------------------------------------------------
# Translation — Analyst output -> pipeline event (mapping in docstring)
# ---------------------------------------------------------------------------

def translate_to_bridge_event(analysis, candles, *, approved=False):
    """Translate one Analyst proposal into the pipeline's canonical
    Strategy B event shape. Refuses (raises HarnessRefusal) anything
    that is not a PROPOSE_FOR_REVIEW with a valid range — WAIT and
    OBSERVE therefore never become bridge events in this harness."""
    if not isinstance(analysis, dict):
        raise HarnessRefusal(f"analysis is not an object: {analysis!r}")
    rec = analysis.get("recommendation")
    if rec != "PROPOSE_FOR_REVIEW":
        raise HarnessRefusal(
            f"recommendation is {rec!r}, not 'PROPOSE_FOR_REVIEW'; "
            "WAIT/OBSERVE analyses are intelligence only and are never "
            "translated into a bridge event by this harness")
    rng = analysis.get("range") or {}
    high, low = rng.get("high"), rng.get("low")
    if not isinstance(high, (int, float)) or not isinstance(low, (int, float)) \
            or high <= low:
        raise HarnessRefusal(
            f"proposal carries no valid range (high={high!r}, low={low!r}); "
            "the harness never invents a range")
    return dict(
        event_kind="strategy_b", contract="MNQZ6",
        data_provider="FIXTURE — synthetic bars, no live feed",
        data_source="test_fixture", bars_1m=candles,
        range_high=high, range_low=low, risk_limit_dollars=500,
        candle_closed=True, exit_conditions=EXITS,
        approved=bool(approved),
    )


def _recorded_shape_analysis():
    """An analysis-shaped fixture built from the acceptance fixture's
    known-by-construction range (85–130, LONG at the lower boundary).
    Used ONLY by the gate-semantics tests so they can run before /
    independently of the parallel Analyst package; the analyze()-
    driven E2E test below uses the real package and never this."""
    return {
        "timestamp": _last_dt(_acceptance_long_bars()).isoformat(),
        "instrument": "MNQ",
        "data_quality": {"status": "OK"},
        "market_structure": "RANGE",
        "swing_highs": [], "swing_lows": [],
        "range": {"state": "VALID", "high": 130.0, "low": 85.0,
                  "touches_high": 1, "touches_low": 1, "evidence": []},
        "vwap_context": {"relationship": "price below VWAP"},
        "tf_assessments": {"15m": "LONG", "5m": "LONG", "1m": "LONG"},
        "directional_context": "LONG",
        "confidence": {"score": None, "calculation": "fixture"},
        "reasons_for": ["fixture: known acceptance range"],
        "reasons_against": [],
        "invalidating_conditions": [],
        "analyst_status": "FIXTURE",
        "recommendation": "PROPOSE_FOR_REVIEW",
    }


# ---------------------------------------------------------------------------
# Harness (temp-dir state only — the acceptance suite's pattern)
# ---------------------------------------------------------------------------

class Harness:
    def __init__(self, tmp_path):
        self.dir = tmp_path
        self.store = sp.SignalStore(str(tmp_path / "signals.db"))
        self.bridge = pb.PaperBridge(
            db_path=str(tmp_path / "bridge.db"),
            signal_store_path=str(tmp_path / "signals.db"),
            # §2A: explicit test-scoped execution authorization, bound
            # to this harness's temp DB/state. It is NOT an operational
            # risk approval: risk_approval_status stays UNAPPROVED in
            # every journal entry, and executions are journaled with
            # execution_authorization_basis="TEST_SCOPED".
            test_execution_authorization=True)

    def pipeline_at(self, dt):
        return sp.SignalPipeline(self.store, now_fn=lambda: dt)

    def record_from_event(self, event, bars):
        pipe = self.pipeline_at(_last_dt(bars) + timedelta(seconds=30))
        return pipe.process_event(event)

    def qualified_record(self, analysis, bars, *, approved=True):
        event = translate_to_bridge_event(analysis, bars, approved=approved)
        out = self.record_from_event(event, bars)
        return out["record"]

    def close(self):
        self.bridge.close()
        self.store.close()


@pytest.fixture()
def harness(tmp_path):
    h = Harness(tmp_path)
    yield h
    h.close()


def _journal_reasons(bridge):
    return [(e.get("bridge") or {}).get("reason")
            for e in bridge.journal_entries()]


def _journal_actions(bridge):
    """Journal actions in order, read in the journal's own schema.

    Entries the bridge builds itself carry ``action`` verbatim
    (REJECTED / HELD / DUPLICATE / ...). EXECUTION entries are the
    Stage 2 engine's order entries: their ``action`` is the order
    side (BUY / SELL) and the execution outcome lives in
    ``bridge.risk_decision.outcome``. (The journal table's ``kind``
    column is not part of the dicts ``journal_entries()`` returns.)
    Classify those order entries as "EXECUTION" here. The side check
    is required, not decorative: a DUPLICATE entry re-embeds the
    original execution's risk_decision (outcome EXECUTED) under its
    own action DUPLICATE_SIGNAL, so the outcome alone would count a
    replay as a second execution. Fix-loop item #1: the previous
    reading filtered on ``action == "EXECUTION"``, a value that
    never occurs in this schema, so it reported zero executions even
    though the execution WAS journaled — the harness's reading was
    wrong, not the journal."""
    actions = []
    for e in bridge.journal_entries():
        outcome = (e.get("bridge") or {}).get(
            "risk_decision", {}).get("outcome", "")
        if e.get("action") in ("BUY", "SELL") and isinstance(
                outcome, str) and outcome.startswith("EXECUTED"):
            actions.append("EXECUTION")
        else:
            actions.append(e.get("action"))
    return actions


# ---------------------------------------------------------------------------
# Analyst stage: a known range earns a proposal from the REAL analyze()
# ---------------------------------------------------------------------------

@requires_analyst
def test_analyst_proposes_on_known_range():
    diagnostics = []
    for name, bars in (("acceptance_long", _acceptance_long_bars()),
                       ("range_oscillation", _range_oscillation_bars())):
        analysis = _analyze(bars, now_ts=bars[-1]["time"] + 30,
                            instrument="MNQ")
        # Contract shape, asserted on every candidate.
        for key in ("timestamp", "instrument", "data_quality",
                    "market_structure", "range", "vwap_context",
                    "tf_assessments", "directional_context", "confidence",
                    "reasons_for", "reasons_against",
                    "invalidating_conditions", "analyst_status",
                    "recommendation"):
            assert key in analysis, (name, key)
        assert set(analysis["tf_assessments"]) == {"15m", "5m", "1m"}
        diagnostics.append(
            (name, analysis["recommendation"], analysis["range"],
             analysis["reasons_against"]))
        if analysis["recommendation"] == "PROPOSE_FOR_REVIEW":
            rng = analysis["range"]
            assert rng["state"] not in (None, "INVALID")
            assert isinstance(rng["high"], (int, float))
            assert isinstance(rng["low"], (int, float))
            assert rng["high"] > rng["low"]
            return
    pytest.fail(
        "no candidate fixture earned PROPOSE_FOR_REVIEW from the real "
        "analyze(); fix the FIXTURE, never the Analyst's rules. "
        f"Diagnostics (name, recommendation, range, reasons_against): "
        f"{diagnostics!r}")


@requires_analyst
def test_full_chain_paused_then_resumed_simulated_fill(harness):
    """(a) + (b): paused-by-default rejection, then — in this harness
    ONLY, via the bridge's real operator resume — a SIMULATED fill."""
    chosen = None
    diagnostics = []
    for bars in (_acceptance_long_bars(), _range_oscillation_bars()):
        analysis = _analyze(bars, now_ts=bars[-1]["time"] + 30,
                            instrument="MNQ")
        diagnostics.append(analysis["recommendation"])
        if analysis["recommendation"] != "PROPOSE_FOR_REVIEW":
            continue
        rec = harness.qualified_record(analysis, bars, approved=True)
        if rec["classification"]["qualification_status"] == "qualified":
            chosen = (analysis, rec)
            break
    if chosen is None:
        pytest.fail(
            "no fixture both earned PROPOSE_FOR_REVIEW and qualified "
            f"through the real pipeline (recommendations: {diagnostics!r}); "
            "fix the fixture, never the rules")
    analysis, rec = chosen
    range_high = analysis["range"]["high"]

    # (a) Automation paused (the standing default): journaled
    # rejection, NO position opens.
    assert harness.bridge.automation_paused is True
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "REJECTED"
    assert res["reason"] == pb.R_AUTOMATION_PAUSED == "AUTOMATION_PAUSED"
    assert harness.bridge.status()["paper"]["position"]["side"] is None
    assert pb.R_AUTOMATION_PAUSED in _journal_reasons(harness.bridge)

    # (b) Explicit operator resume — the same control a founder resume
    # uses — then the same (state-dependently rejected) record is
    # re-presented and executes as a SIMULATED fill.
    harness.bridge.set_automation_paused(False)
    res2 = harness.bridge.execute_record(rec)
    assert res2["status"] == "EXECUTED"
    order = res2["order"]
    assert order["fill_price_source"] == "SIMULATED"
    assert order["phase"] == "SIM_LOG_ONLY"
    assert order["qty"] == pb.PAPER_PROFILE_QTY == 1
    # Target is the opposite range boundary, from the record itself.
    assert order["tp_price"] == pytest.approx(range_high)
    assert res2["risk_decision"]["target"] == pytest.approx(range_high)
    # Planned risk: stop ticks x $0.50 + $4.00 fees + $1.00 slippage.
    planned = res2["risk_decision"]["planned_risk"]
    assert planned["total"] <= 200.00
    assert planned["within_cap"] is True
    assert planned["est_fees"] == 4.00 and planned["est_slippage"] == 1.00
    # Stop used exactly as recorded — never widened to fit the cap.
    assert order["sl_price"] == pytest.approx(
        rec["risk"]["structural_stop"])
    status = harness.bridge.status()
    assert status["paper"]["position"]["qty"] == 1
    assert status["paper"]["fills_source"] == "SIMULATED"
    assert status["risk"]["risk_approval_status"] == "UNAPPROVED"
    # (e) The journal accurately reflects BOTH outcomes, in order.
    actions = _journal_actions(harness.bridge)
    assert "REJECTED" in actions and "EXECUTION" in actions
    assert actions.index("REJECTED") < actions.index("EXECUTION")


# ---------------------------------------------------------------------------
# Gate semantics (recorded-shape analysis fixture; real pipeline + bridge)
# ---------------------------------------------------------------------------

def test_unapproved_proposal_cannot_execute_even_when_resumed(harness):
    """(c) approved=False: Bot B never qualifies the record, so the
    bridge rejects NOT_QUALIFIED even with automation resumed."""
    bars = _acceptance_long_bars()
    rec = harness.qualified_record(
        _recorded_shape_analysis(), bars, approved=False)
    assert rec["classification"]["qualification_status"] != "qualified"
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "REJECTED"
    assert res["reason"] == pb.R_NOT_QUALIFIED == "NOT_QUALIFIED"
    assert harness.bridge.status()["paper"]["position"]["side"] is None
    assert pb.R_NOT_QUALIFIED in _journal_reasons(harness.bridge)


def test_kill_switch_blocks_everything(harness):
    """(d) Kill switch on (operator state, set as Stage 2's own tests
    set it) blocks a fully qualified, approved record even resumed."""
    bars = _acceptance_long_bars()
    rec = harness.qualified_record(
        _recorded_shape_analysis(), bars, approved=True)
    assert rec["classification"]["qualification_status"] == "qualified"
    harness.bridge.set_automation_paused(False)
    harness.bridge.server._operator_state["kill_switch"] = True
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "REJECTED"
    assert res["reason"] == pb.R_KILL_SWITCH == "KILL_SWITCH_ACTIVE"
    assert harness.bridge.status()["paper"]["position"]["side"] is None
    assert harness.bridge.status()["risk"]["kill_switch"] is True
    assert pb.R_KILL_SWITCH in _journal_reasons(harness.bridge)


def test_wait_and_observe_never_become_bridge_events(harness):
    """(g) The harness itself refuses to translate WAIT/OBSERVE."""
    bars = _acceptance_long_bars()
    for recommendation in ("WAIT", "OBSERVE"):
        analysis = dict(_recorded_shape_analysis(),
                        recommendation=recommendation)
        with pytest.raises(HarnessRefusal):
            translate_to_bridge_event(analysis, bars, approved=True)
    # Nothing reached the pipeline store or the bridge journal.
    assert harness.store.count() == 0
    assert harness.bridge.journal_entries() == []
    assert harness.bridge.status()["paper"]["executions"] == []


def test_restart_recovery_no_duplicate_position_or_execution(tmp_path):
    """(f) Rebuild the bridge on the same temp state mid-position:
    the position rehydrates once, replaying the record is a
    DUPLICATE, and no second execution is journaled."""
    h1 = Harness(tmp_path)
    bars = _acceptance_long_bars()
    rec = h1.qualified_record(_recorded_shape_analysis(), bars,
                              approved=True)
    h1.bridge.set_automation_paused(False)
    assert h1.bridge.execute_record(rec)["status"] == "EXECUTED"
    executions_before = len(h1.bridge.status()["paper"]["executions"])
    assert executions_before == 1
    h1.close()

    h2 = Harness(tmp_path)
    try:
        status = h2.bridge.status()
        assert status["paper"]["position"]["side"] == "LONG"
        assert status["paper"]["position"]["qty"] == 1
        assert len(status["paper"]["executions"]) == 1
        assert status["paper"]["executions"][0]["status"] == "OPEN"
        # Replay of the same record creates nothing new.
        assert h2.bridge.execute_record(rec)["status"] == "DUPLICATE"
        status2 = h2.bridge.status()
        assert len(status2["paper"]["executions"]) == 1
        assert status2["paper"]["position"]["qty"] == 1
        # Exactly one execution was journaled, and it survived the
        # restart (read in the journal's own schema — see
        # _journal_actions).
        assert _journal_actions(h2.bridge).count("EXECUTION") == 1
    finally:
        h2.close()
