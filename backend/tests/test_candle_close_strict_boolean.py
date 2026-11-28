"""Protocol v1.3 — strict Boolean candle-close contract (founder-adopted
Nov 27, 2026; proposal Revision 3, SHA-256 312ed9e7…).

The final boundary matrix, rows 1–13 and 18–24 (rows 14–17 — genuine
Boolean True/False in both dialects — are pinned by the existing family:
the acceptance builders carry genuine Booleans and the pipeline suite
pins candle_closed=False rejection):

  rows 1–6    Strategy A: candle_closed absent / null / "false" /
              "true" / 1 / 0 in the ALERT (authoritative) -> journaled
              NO_TRADE rejection, INVALID_CANDLE_CLOSE_ASSERTION, no
              qualified record.
  rows 7–12   Strategy B: the same six in the EVENT (authoritative).
  row 13      Analyst boundary: the journaled rejection record cannot
              be qualified by the Analyst and is refused by the bridge
              — no execution, no position.
  rows 18–20  No rescue: a value in the non-authoritative location
              (Boolean or string) cannot save a missing authoritative
              assertion.
  rows 21–22  No override: a genuine authoritative True stands even
              when an irrelevant conflicting field elsewhere says False.
  row 23      Replay: the same invalid event delivered twice is
              rejected both times; no qualified record ever exists.
  row 24      Restart + replay: a new pipeline over the same store
              keeps the rejection; replaying after restart is rejected.

Offline, deterministic fixtures (the acceptance suite's builders).
"""

import importlib.util
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")  # never contacted

import paper_bridge as pb  # noqa: E402
import signal_pipeline as sp  # noqa: E402


def _load(name, filename):
    path = os.path.join(os.path.dirname(__file__), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


acc = _load("pb_acceptance_for_v13", "test_paper_bridge_acceptance.py")

ABSENT = object()
INVALID_VALUES = [ABSENT, None, "false", "true", 1, 0]


def _a_pipe(tmp_path, name="signals.db"):
    store = sp.SignalStore(str(tmp_path / name))
    now = datetime.fromtimestamp(acc.T0 + 3600, tz=timezone.utc) \
        + timedelta(seconds=30)
    return sp.SignalPipeline(store, now_fn=lambda: now), store


def _b_pipe(tmp_path, bars, name="signals.db"):
    store = sp.SignalStore(str(tmp_path / name))
    now = acc._last_dt(bars) + timedelta(seconds=30)
    return sp.SignalPipeline(store, now_fn=lambda: now), store


def _a_event_with(value):
    ev = acc._a_event()
    if value is ABSENT:
        ev["alert"].pop("candle_closed", None)
    else:
        ev["alert"]["candle_closed"] = value
    return ev


def _b_event_with(bars, value):
    ev = acc._b_event(bars)
    if value is ABSENT:
        ev.pop("candle_closed", None)
    else:
        ev["candle_closed"] = value
    return ev


def _assert_invalid_rejection(out, store):
    assert out["status"] == "RECORDED"
    rec = out["record"]
    cls = rec["classification"]
    assert cls["qualification_status"] == "rejected"
    assert cls["classification"] == "NO_TRADE"
    assert cls["rejection_status"] == "INVALID_CANDLE_CLOSE_ASSERTION"
    # the record never stamps an unconfirmed assertion as closed
    assert rec["market_state"]["candle_closed"] is False
    # journaled: the same rejection is what the store holds
    stored = store.get_by_idempotency_key(rec["idempotency_key"])
    assert stored is not None
    assert stored["classification"]["qualification_status"] == "rejected"
    return rec


# -- rows 1–6: Strategy A invalid assertions --------------------------------

@pytest.mark.parametrize("value", INVALID_VALUES,
                         ids=["absent", "null", "str_false", "str_true",
                              "int_1", "int_0"])
def test_row01_06_strategy_a_invalid_assertions_rejected(tmp_path, value):
    pipe, store = _a_pipe(tmp_path)
    out = pipe.process_event(_a_event_with(value))
    _assert_invalid_rejection(out, store)


# -- rows 7–12: Strategy B invalid assertions -------------------------------

@pytest.mark.parametrize("value", INVALID_VALUES,
                         ids=["absent", "null", "str_false", "str_true",
                              "int_1", "int_0"])
def test_row07_12_strategy_b_invalid_assertions_rejected(tmp_path, value):
    bars = acc._long_fixture()
    pipe, store = _b_pipe(tmp_path, bars)
    out = pipe.process_event(_b_event_with(bars, value))
    _assert_invalid_rejection(out, store)


# -- row 13: the Analyst + bridge boundary -----------------------------------

def test_row13_rejected_record_refused_by_analyst_and_bridge(tmp_path):
    """Row 13 — the eligibility boundary (founder's Option A ruling,
    Nov 27, 2026).

    The Analyst's disposition is a CONSISTENCY judgment about a
    record's contents — a well-formed rejection record is internally
    consistent, so the Analyst returns CONSISTENT for it, and that is
    correct semantics: the Analyst has no execution authority and
    never reclassifies, and a disposition alone never made any record
    eligible. Eligibility lives at the bridge's qualification gate.
    This test pins BOTH facts: the Analyst's consistency semantics
    (unchanged, documented here per the ruling) and the operative
    boundary — handed to the bridge, the rejected record is refused
    as an eligible trade, with no execution and no position.
    """
    pipe, store = _a_pipe(tmp_path)
    rec = _assert_invalid_rejection(
        pipe.process_event(_a_event_with(ABSENT)), store)

    # The Analyst reviews the record and finds it internally
    # consistent — a consistency judgment, not an eligibility grant.
    analyst = pb.load_analyst_signals()
    review = analyst.review_signal(rec)
    assert review["disposition"] == "CONSISTENT"
    # …and the record it reviewed is, and remains, a rejection.
    assert rec["classification"]["qualification_status"] == "rejected"

    # The bridge refuses it as an eligible trade: no execution, no
    # position, even with automation explicitly unpaused.
    harness = acc.Harness(tmp_path)
    try:
        harness.bridge.set_automation_paused(False)
        res = harness.bridge.execute_record(rec)
        assert res["status"] == "REJECTED"
        assert res["reason"] == pb.R_NOT_QUALIFIED
        status = harness.bridge.status()
        assert status["paper"]["position"]["side"] is None
        executions = [e for e in harness.bridge.journal_entries()
                      if e.get("action") == "EXECUTION"]
        assert executions == []
    finally:
        harness.close()


# -- rows 18–20: no rescue from the non-authoritative location ---------------

def test_row18_a_event_level_true_cannot_rescue_missing_alert(tmp_path):
    pipe, store = _a_pipe(tmp_path)
    ev = _a_event_with(ABSENT)
    ev["candle_closed"] = True  # non-authoritative for Strategy A
    _assert_invalid_rejection(pipe.process_event(ev), store)


def test_row19_a_event_level_string_cannot_rescue_missing_alert(tmp_path):
    pipe, store = _a_pipe(tmp_path)
    ev = _a_event_with(ABSENT)
    ev["candle_closed"] = "true"  # non-authoritative AND not a Boolean
    _assert_invalid_rejection(pipe.process_event(ev), store)


def test_row20_b_alert_true_cannot_rescue_missing_event(tmp_path):
    bars = acc._long_fixture()
    pipe, store = _b_pipe(tmp_path, bars)
    ev = _b_event_with(bars, ABSENT)
    ev["alert"] = {"candle_closed": True}  # non-authoritative for B
    _assert_invalid_rejection(pipe.process_event(ev), store)


# -- rows 21–22: no override of a genuine authoritative True -----------------

def test_row21_a_authoritative_true_not_overridden(tmp_path):
    pipe, store = _a_pipe(tmp_path)
    ev = acc._a_event()  # alert candle_closed=True (authoritative)
    ev["candle_closed"] = False  # irrelevant conflicting field elsewhere
    out = pipe.process_event(ev)
    cls = out["record"]["classification"]
    assert cls["qualification_status"] == "qualified_alert_reported"
    assert out["record"]["market_state"]["candle_closed"] is True


def test_row22_b_authoritative_true_not_overridden(tmp_path):
    bars = acc._long_fixture()
    pipe, store = _b_pipe(tmp_path, bars)
    ev = acc._b_event(bars)  # event candle_closed=True (authoritative)
    ev["alert"] = {"candle_closed": False}  # irrelevant for Strategy B
    out = pipe.process_event(ev)
    cls = out["record"]["classification"]
    assert cls["qualification_status"] == "qualified"
    assert out["record"]["market_state"]["candle_closed"] is True


# -- rows 23–24: replay and restart ------------------------------------------

def test_row23_replay_of_invalid_event_stays_rejected(tmp_path):
    pipe, store = _a_pipe(tmp_path)
    ev = _a_event_with("false")
    first = pipe.process_event(ev)
    rec = _assert_invalid_rejection(first, store)
    second = pipe.process_event(ev)
    assert second["status"] == "DUPLICATE"
    stored = store.get_by_idempotency_key(rec["idempotency_key"])
    assert stored["classification"]["qualification_status"] == "rejected"


def test_row24_restart_and_replay_stays_rejected(tmp_path):
    pipe, store = _a_pipe(tmp_path)
    ev = _a_event_with(ABSENT)
    rec = _assert_invalid_rejection(pipe.process_event(ev), store)

    # Restart: a new pipeline instance over the SAME store.
    pipe2, store2 = _a_pipe(tmp_path)
    stored = store2.get_by_idempotency_key(rec["idempotency_key"])
    assert stored is not None
    assert stored["classification"]["qualification_status"] == "rejected"
    assert stored["classification"]["rejection_status"] == \
        "INVALID_CANDLE_CLOSE_ASSERTION"

    # Replay after restart: still a duplicate of the rejection.
    out = pipe2.process_event(ev)
    assert out["status"] == "DUPLICATE"
    stored = store2.get_by_idempotency_key(rec["idempotency_key"])
    assert stored["classification"]["qualification_status"] == "rejected"
