"""Correction Round 1 regressions — Zelator's source review of the
final-tree candidate (Nov 28, 2026).

Two production error-handling defects, both of the same family: a
documented contract promised graceful failure, and an exception type
the contract did not name escaped instead.

DEFECT 1 — pipeline_ingest.ingest_pipeline_event promised "never
raises for malformed input — a malformed canonical event is an
INVALID outcome," but caught only SignalValidationError. The
pipeline's _parse_ts raises a RAW ValueError (datetime.fromisoformat)
for unparseable string timestamps — the controlled-testing P5-S4
probes E5 ('not-a-timestamp') and E8 ('garbage') pin that exact-type
behavior AT THE PIPELINE. The fix lives in the ADAPTER ONLY: it now
catches the raw ValueError alongside SignalValidationError and
returns INVALID. The pipeline's behavior is untouched, and the
distinction pin below proves it: fed directly to
SignalPipeline.process_event, the same inputs still raise exactly
ValueError — not SignalValidationError, not a subclass.

DEFECT 2 — controlled_testing.runner._validate_status_payload
returned (None, [], error) for every validator failure EXCEPT a
driver that exits 0 while emitting malformed output: json.loads and
the row extraction sat outside any guard, so a JSONDecodeError (or
IndexError/KeyError on a wrong-shaped result) escaped the runner
instead of becoming a recorded discrepancy. The parse is now guarded
and returns the function's own error convention.

Also pinned: the adapter's try stays scoped to process_event — a
genuine bridge failure on a qualified record still propagates and is
never masked as INVALID.

Supplement (Zelator's distinction, same evening): a RuntimeError pin
alone does not prove isolation, because the adapter's new catch
names ValueError. The masking pin is therefore parametrized over the
bridge's exception: a bridge-originated ValueError — the very type
the catch handles — must propagate as the identical object, proving
execute_record sits outside the try and the catch cannot swallow
bridge errors. A counting bridge also pins the symmetric negative:
malformed-timestamp inputs return INVALID before any bridge call.
"""

import importlib.util
import os
import sys
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")

import pipeline_ingest as pi
import signal_pipeline as sp
from controlled_testing import runner as ctr


def _load(name, filename):
    path = os.path.join(os.path.dirname(__file__), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


acc = _load("pb_acceptance_for_cr1", "test_paper_bridge_acceptance.py")


def _pipe_at(store, dt):
    return sp.SignalPipeline(store, now_fn=lambda: dt)


# The two frozen P5-S4 probe shapes, plus the crossed variants. E5 is
# a Strategy A alert whose bar_time is an unparseable string; E8 is a
# Strategy B event with no bars whose data_timestamp is unparseable.
# Both reach _parse_ts inside process_event.
def _bad_ts_events():
    return {
        "E5-shape strategy_a bar_time='not-a-timestamp'":
            acc._a_event(bar_time="not-a-timestamp"),
        "strategy_a bar_time='garbage'":
            acc._a_event(bar_time="garbage"),
        "E8-shape strategy_b data_timestamp='garbage'":
            acc._b_event([], data_timestamp="garbage"),
        "strategy_b data_timestamp='not-a-timestamp'":
            acc._b_event([], data_timestamp="not-a-timestamp"),
    }


# -- Defect 1: the adapter honors its INVALID contract -------------------------

@pytest.mark.parametrize("label", list(_bad_ts_events()))
def test_adapter_bad_timestamp_returns_invalid_persists_nothing(
        tmp_path, label):
    h = acc.Harness(tmp_path)
    try:
        bars = acc._long_fixture()
        pipe = _pipe_at(h.store, acc._last_dt(bars))
        out = pi.ingest_pipeline_event(
            _bad_ts_events()[label], h.bridge, pipeline=pipe)
        assert out["status"] == "INVALID"
        assert out["detail"]
        # Validation failures persist nothing — no record, no
        # journaled rejection (the pipeline's own contract).
        assert h.store.count() == 0
        assert h.store.rejection_count() == 0
    finally:
        h.close()


@pytest.mark.parametrize("label", list(_bad_ts_events()))
def test_pipeline_still_raises_raw_valueerror_exact_type(
        tmp_path, label):
    """The distinction pin: the fix did NOT move the pipeline. Fed
    directly to process_event, the same malformed inputs raise
    exactly ValueError — the type the P5-S4 frozen evidence records
    for E5/E8 — never SignalValidationError."""
    h = acc.Harness(tmp_path)
    try:
        bars = acc._long_fixture()
        pipe = _pipe_at(h.store, acc._last_dt(bars))
        with pytest.raises(ValueError) as excinfo:
            pipe.process_event(_bad_ts_events()[label])
        assert type(excinfo.value) is ValueError
        assert h.store.count() == 0
        assert h.store.rejection_count() == 0
    finally:
        h.close()


class _ExplodingBridge:
    """A bridge whose execute_record fails operationally with a
    caller-supplied exception. The adapter must let that failure
    propagate — masking it as INVALID would hide a genuine
    execution-layer fault behind a validation outcome."""

    def __init__(self, exc):
        self._exc = exc

    def execute_record(self, rec):
        raise self._exc


@pytest.mark.parametrize("exc", [
    RuntimeError("bridge exploded"),
    ValueError("bridge-originated failure"),
], ids=["runtime_error", "value_error"])
def test_adapter_does_not_mask_genuine_bridge_failure(tmp_path, exc):
    """Isolation, proven for the dangerous type: the adapter's catch
    names ValueError, so only a bridge-originated ValueError can
    prove the catch cannot swallow bridge errors. The bridge's own
    exception object must come out identical — not converted to an
    INVALID outcome dict, not re-wrapped. (Had execute_record sat
    inside the try, the ValueError case would return INVALID and
    this test would fail on the missing raise.)"""
    h = acc.Harness(tmp_path)
    try:
        bars = acc._long_fixture()
        pipe = _pipe_at(
            h.store, acc._last_dt(bars) + timedelta(seconds=30))
        with pytest.raises(type(exc)) as excinfo:
            pi.ingest_pipeline_event(
                acc._b_event(bars), _ExplodingBridge(exc), pipeline=pipe)
        assert excinfo.value is exc
        assert type(excinfo.value) is type(exc)
    finally:
        h.close()


class _CountingBridge:
    """Records whether execute_record was ever reached."""

    def __init__(self):
        self.calls = 0

    def execute_record(self, rec):
        self.calls += 1
        return {"status": "EXECUTED", "reason": None}


@pytest.mark.parametrize("label", list(_bad_ts_events()))
def test_adapter_invalid_returns_before_any_bridge_call(tmp_path, label):
    """The symmetric negative: malformed-timestamp inputs are
    rejected at the pipeline and return INVALID — the bridge is
    never invoked for them at all."""
    h = acc.Harness(tmp_path)
    try:
        bars = acc._long_fixture()
        pipe = _pipe_at(h.store, acc._last_dt(bars))
        bridge = _CountingBridge()
        out = pi.ingest_pipeline_event(
            _bad_ts_events()[label], bridge, pipeline=pipe)
        assert out["status"] == "INVALID"
        assert bridge.calls == 0
    finally:
        h.close()


# -- Defect 2: the runner's validator parse is guarded --------------------------

def _runner(tmp_path):
    return ctr.SessionRunner(ctr.RunnerConfig(
        protocol_path="unused", fixtures_path="unused",
        protocol_sha256="", fixtures_sha256="",
        output_root=str(tmp_path)))


def _fake_driver(monkeypatch, stdout):
    def fake_run(*args, **kwargs):
        return SimpleNamespace(
            returncode=0, stdout=stdout, stderr="")
    monkeypatch.setattr(ctr.subprocess, "run", fake_run)


@pytest.mark.parametrize("stdout", [
    "not json",          # JSONDecodeError
    "",                  # empty output — JSONDecodeError
    "[]",                # valid JSON, no rows — IndexError
    '{"rows": true}',    # valid JSON, wrong shape — KeyError/TypeError
])
def test_validate_status_payload_unparsable_output_returns_error(
        tmp_path, monkeypatch, stdout):
    runner = _runner(tmp_path)
    _fake_driver(monkeypatch, stdout)
    classification, rules, err = runner._validate_status_payload(
        {"paper": {"status": "probe"}})
    assert classification is None
    assert rules == []
    assert err is not None and "unparsable" in err
