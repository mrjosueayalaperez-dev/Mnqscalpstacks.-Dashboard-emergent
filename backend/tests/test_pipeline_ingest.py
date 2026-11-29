"""Production pipeline ingest — the webhook wire (Nov 28, 2026).

The module under test is the production adapter the TradingView
webhook route calls when PIPELINE_INGEST_ENABLED is on and the alert
payload carries a canonical `pipeline` event. These tests drive the
module exactly as the route does — event in, outcome out — through
the real pipeline, the real Analyst gate, and the real paper bridge
(the acceptance Harness builds all three over tmp stores).

What is pinned here:
- the flag is OFF unless the environment turns it on;
- non-canonical payloads are NOT_APPLICABLE (never translated, never
  journaled — a thin legacy alert must not acquire invented gates);
- malformed canonical events are INVALID and persist nothing;
- a qualified Strategy B record reaches the bridge and meets the
  bridge's own gates: AUTOMATION_PAUSED at defaults, EXECUTED only
  after an operator unpause (test-side, here);
- duplicates stop at the pipeline; the bridge is not re-entered;
- future-dated data is rejected FUTURE_DATA at the wire, and a forged
  payload received_at cannot launder it (receipt-time authority);
- Strategy A is HELD at the bridge — attended only, never executed.
"""

import importlib.util
import os
import sys
from datetime import timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import paper_bridge as pb
import pipeline_ingest as pi
import signal_pipeline as sp


def _load(name, filename):
    path = os.path.join(os.path.dirname(__file__), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


acc = _load("pb_acceptance_for_ingest", "test_paper_bridge_acceptance.py")


def _pipe_at(store, dt):
    return sp.SignalPipeline(store, now_fn=lambda: dt)


# -- the flag ------------------------------------------------------------------

def test_flag_off_by_default(monkeypatch):
    monkeypatch.delenv("PIPELINE_INGEST_ENABLED", raising=False)
    assert pi.ingest_enabled() is False
    monkeypatch.setenv("PIPELINE_INGEST_ENABLED", "false")
    assert pi.ingest_enabled() is False
    monkeypatch.setenv("PIPELINE_INGEST_ENABLED", "true")
    assert pi.ingest_enabled() is True
    monkeypatch.setenv("PIPELINE_INGEST_ENABLED", "1")
    assert pi.ingest_enabled() is True


# -- applicability and validity -------------------------------------------------

def test_noncanonical_payloads_not_applicable(tmp_path):
    h = acc.Harness(tmp_path)
    try:
        pipe = _pipe_at(h.store, acc._last_dt(acc._long_fixture()))
        for payload in ({}, {"action": "BUY", "price": 26100.0},
                        {"event_kind": "heartbeat"}, "not-a-dict", None):
            out = pi.ingest_pipeline_event(payload, h.bridge, pipeline=pipe)
            assert out == {"status": "NOT_APPLICABLE"}
        assert h.store.count() == 0
    finally:
        h.close()


def test_malformed_canonical_event_invalid_and_persists_nothing(tmp_path):
    h = acc.Harness(tmp_path)
    try:
        bars = acc._long_fixture()
        pipe = _pipe_at(h.store, acc._last_dt(bars))
        ev = acc._b_event(bars, instrument="ES")
        out = pi.ingest_pipeline_event(ev, h.bridge, pipeline=pipe)
        assert out["status"] == "INVALID"
        assert h.store.count() == 0
    finally:
        h.close()


# -- the chain -------------------------------------------------------------------

def test_qualified_b_record_meets_paused_bridge(tmp_path):
    h = acc.Harness(tmp_path)
    try:
        bars = acc._long_fixture()
        pipe = _pipe_at(
            h.store, acc._last_dt(bars) + timedelta(seconds=30))
        out = pi.ingest_pipeline_event(
            acc._b_event(bars), h.bridge, pipeline=pipe)
        assert out["status"] == "RECORDED"
        assert out["bridge_status"] == "REJECTED"
        assert out["reason"] == pb.R_AUTOMATION_PAUSED
    finally:
        h.close()


def test_qualified_b_record_executes_only_after_operator_unpause(tmp_path):
    h = acc.Harness(tmp_path)
    try:
        bars = acc._long_fixture()
        pipe = _pipe_at(
            h.store, acc._last_dt(bars) + timedelta(seconds=30))
        h.bridge.set_automation_paused(False)
        out = pi.ingest_pipeline_event(
            acc._b_event(bars), h.bridge, pipeline=pipe)
        assert out["status"] == "RECORDED"
        assert out["bridge_status"] == "EXECUTED"
    finally:
        h.close()


def test_duplicate_stops_at_pipeline(tmp_path):
    h = acc.Harness(tmp_path)
    try:
        bars = acc._long_fixture()
        pipe = _pipe_at(
            h.store, acc._last_dt(bars) + timedelta(seconds=30))
        ev = acc._b_event(bars)
        first = pi.ingest_pipeline_event(ev, h.bridge, pipeline=pipe)
        assert first["status"] == "RECORDED"
        second = pi.ingest_pipeline_event(ev, h.bridge, pipeline=pipe)
        assert second["status"] == "DUPLICATE"
        assert "bridge_status" not in second
        assert h.store.count() == 1
    finally:
        h.close()


def test_strategy_a_held_never_executed(tmp_path):
    from datetime import datetime, timezone
    h = acc.Harness(tmp_path)
    try:
        now = datetime.fromtimestamp(acc.T0 + 3600, tz=timezone.utc) \
            + timedelta(seconds=30)
        pipe = _pipe_at(h.store, now)
        # Even with the bridge unpaused, Strategy A is attended only.
        h.bridge.set_automation_paused(False)
        out = pi.ingest_pipeline_event(
            acc._a_event(), h.bridge, pipeline=pipe)
        assert out["status"] == "RECORDED"
        assert out["bridge_status"] == "HELD"
        assert out["reason"] == pb.R_HELD_ATTENDED
    finally:
        h.close()


# -- freshness at the wire --------------------------------------------------------

def _shift_bars(bars, seconds):
    return [dict(b, time=b["time"] + seconds) for b in bars]


def test_future_event_rejected_at_wire(tmp_path):
    h = acc.Harness(tmp_path)
    try:
        bars = acc._long_fixture()
        pipe = _pipe_at(
            h.store, acc._last_dt(bars) + timedelta(seconds=30))
        future = _shift_bars(bars, 3600)
        out = pi.ingest_pipeline_event(
            acc._b_event(future), h.bridge, pipeline=pipe)
        assert out["status"] == "REJECTED"
        assert out["rejection_status"] == "FUTURE_DATA"
        assert "bridge_status" not in out
    finally:
        h.close()


def test_forged_payload_received_at_cannot_launder_at_wire(tmp_path):
    h = acc.Harness(tmp_path)
    try:
        bars = acc._long_fixture()
        pipe = _pipe_at(
            h.store, acc._last_dt(bars) + timedelta(seconds=30))
        future = _shift_bars(bars, 3600)
        ev = acc._b_event(future)
        ev["received_at"] = acc._last_dt(future).isoformat()
        out = pi.ingest_pipeline_event(ev, h.bridge, pipeline=pipe)
        assert out["status"] == "REJECTED"
        assert out["rejection_status"] == "FUTURE_DATA"
    finally:
        h.close()
