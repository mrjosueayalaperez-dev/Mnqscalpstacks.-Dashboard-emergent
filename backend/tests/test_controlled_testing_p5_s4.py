"""P5-S4 implementation round (Fixtures v1.3, adopted Nov 28, 2026):
parser extraction of the frozen Step-4 probes, the eight malformed
events against a scratch store, and the section 2.3 status
construction.

The frozen documents are read from ``~/workspace/your_files`` (the
parser-correction suite's convention for real-document tests):
v1.3 is the issued file (SHA-256 recorded in its adoption note);
v1.2 must still parse P5-S4 to zero operations — the freeze is
additive and the old baseline's behavior is unchanged.
"""

import copy
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")

from controlled_testing import fixtures as fx  # noqa: E402
from controlled_testing import runner as ctr  # noqa: E402
import paper_bridge as pb  # noqa: E402
import signal_contract as sc  # noqa: E402
import signal_pipeline as sp  # noqa: E402

FIXTURES_V13 = (Path(__file__).resolve().parents[5] / "your_files" /
                "CONTROLLED-PAPER-TESTING-FIXTURES-v1.3.md")
FIXTURES_V12 = (Path(__file__).resolve().parents[5] / "your_files" /
                "CONTROLLED-PAPER-TESTING-FIXTURES-v1.2.md")

EXPECTED_CLASSES = ["SignalValidationError", "SignalValidationError",
                    "SignalValidationError", "SignalValidationError",
                    "ValueError", "SignalValidationError",
                    "SignalValidationError", "ValueError"]


def _p5_s4(text):
    spec = fx.parse_fixtures(text)
    return [s for p in spec.packs.values() for s in p.steps
            if s.step_id == "P5-S4"][0]


@pytest.fixture(scope="module")
def v13_step():
    assert FIXTURES_V13.exists(), f"fixtures v1.3 not found: {FIXTURES_V13}"
    return _p5_s4(FIXTURES_V13.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Parser extraction
# ---------------------------------------------------------------------------

def test_v13_p5_s4_parses_to_probe_ops(v13_step):
    assert [op.kind for op in v13_step.ops] == [
        "PIPELINE_EVENTS", "PIPELINE_STATUS"]
    probe = v13_step.pipeline_probe
    assert probe is not None
    assert [e.event_id for e in probe.events] == [
        f"E{i}" for i in range(1, 9)]
    assert [e.expected_class for e in probe.events] == EXPECTED_CLASSES
    assert probe.error_present is True
    assert probe.null_fields == ["records_journaled",
                                 "rejections_journaled",
                                 "latest_signal_id"]
    assert probe.validator_fresh is True


def test_v13_p5_s4_assembled_events(v13_step):
    ev = {e.event_id: e.event for e in v13_step.pipeline_probe.events}
    assert ev["E1"] == []
    assert "data_provider" not in ev["E2"]
    assert ev["E2"]["alert"]["price"] == 26100.0
    assert ev["E3"]["instrument"] == "ES"
    assert ev["E4"]["alert"]["price"] is None
    assert ev["E5"]["alert"]["bar_time"] == "not-a-timestamp"
    assert ev["E5"]["alert"]["price"] == 26100.0
    assert ev["E6"]["instrument"] == "ES"
    assert ev["E6"]["bars_1m"][0]["close"] == 104.25
    assert ev["E7"]["bars_1m"][0]["close"] == "104"  # the string
    assert ev["E8"]["bars_1m"] == []
    assert ev["E8"]["data_timestamp"] == "garbage"


def test_v12_p5_s4_still_parses_to_zero_ops():
    assert FIXTURES_V12.exists(), f"fixtures v1.2 not found: {FIXTURES_V12}"
    step = _p5_s4(FIXTURES_V12.read_text(encoding="utf-8"))
    assert step.ops == []
    assert step.pipeline_probe is None


def test_consistency_journal_flag_scoped_to_p5_s1():
    """The ENGINE_BRIDGE_INCONSISTENCY expectation belongs to
    P5-S1's bolded expectation sentence. Fixtures v1.3 section 2.3
    mentions the same journaling in explanatory prose inside the
    P5-S4 block; the flag must NOT be set there (the first v1.3
    campaign failed every Pack 5 session on exactly this)."""
    for path in (FIXTURES_V13, FIXTURES_V12):
        spec = fx.parse_fixtures(path.read_text(encoding="utf-8"))
        steps = {s.step_id: s for p in spec.packs.values()
                 for s in p.steps}
        assert steps["P5-S1"].consistency_journal_expected is True
        assert steps["P5-S4"].consistency_journal_expected is False


def test_probe_parser_fails_loud_on_missing_event():
    text = FIXTURES_V13.read_text(encoding="utf-8")
    broken = "\n".join(
        line for line in text.split("\n")
        if not line.startswith("- **E8 —"))
    with pytest.raises(fx.FixtureParseError):
        fx.parse_fixtures(broken)


def test_probe_parser_fails_loud_on_unstated_event():
    text = FIXTURES_V13.read_text(encoding="utf-8")
    broken = text.replace("The event is the JSON array `[]`",
                          "The event is a JSON array `[]`")
    assert broken != text
    with pytest.raises(fx.FixtureParseError):
        fx.parse_fixtures(broken)


def test_probe_parser_fails_loud_on_missing_section():
    text = FIXTURES_V13.read_text(encoding="utf-8")
    broken = text.replace("**2.2 The eight malformed events.**",
                          "**2.2 The malformed events.**")
    assert broken != text
    with pytest.raises(fx.FixtureParseError):
        fx.parse_fixtures(broken)


# ---------------------------------------------------------------------------
# The eight probes against a scratch store (the frozen table, section 2.4)
# ---------------------------------------------------------------------------

def test_probes_reproduce_frozen_table(v13_step, tmp_path):
    store = sp.SignalStore(str(tmp_path / "signals.db"))
    pipe = sp.SignalPipeline(store)
    try:
        for evspec in v13_step.pipeline_probe.events:
            with pytest.raises(Exception) as caught:
                pipe.process_event(copy.deepcopy(evspec.event))
            exc_type = type(caught.value)
            if evspec.expected_class == "SignalValidationError":
                assert exc_type is sc.SignalValidationError, (
                    evspec.event_id, exc_type)
            else:
                # The raw parser ValueError — exact type, since
                # SignalValidationError subclasses ValueError and
                # an isinstance assertion could not tell them apart.
                assert exc_type is ValueError, (evspec.event_id,
                                                exc_type)
                assert not isinstance(caught.value,
                                      sc.SignalValidationError)
            assert store.count() == 0, evspec.event_id
            assert store.rejection_count() == 0, evspec.event_id
        assert store.count() == 0
        assert store.rejection_count() == 0
    finally:
        store.close()


# ---------------------------------------------------------------------------
# The status construction (section 2.3)
# ---------------------------------------------------------------------------

def _segment_bridge(tmp_path):
    seg = tmp_path / "segment-b"
    seg.mkdir()
    bridge = pb.PaperBridge(
        db_path=str(seg / "bridge.db"),
        signal_store_path=str(seg / "signals.db"))
    return seg, bridge


def test_status_construction_payload_and_invariance(tmp_path):
    seg, bridge = _segment_bridge(tmp_path)
    try:
        before_journal = len(bridge.journal_entries())
        before_rows = len(bridge.status()["paper"]["executions"])
        before_state = copy.deepcopy(bridge.server._operator_state)
        original_path = bridge._signal_store_path
        try:
            bridge._signal_store_path = str(seg)
            payload = bridge.status()
        finally:
            bridge._signal_store_path = original_path
        info = payload["pipeline"]
        assert info["error"]  # present and non-empty
        assert isinstance(info["error"], str)
        assert info["records_journaled"] is None
        assert info["rejections_journaled"] is None
        assert info["latest_signal_id"] is None
        assert len(bridge.journal_entries()) == before_journal
        assert len(bridge.status()["paper"]["executions"]) == \
            before_rows
        assert bridge.server._operator_state == before_state
    finally:
        bridge.close()


def test_status_construction_validator_fresh(tmp_path):
    seg, bridge = _segment_bridge(tmp_path)
    try:
        original_path = bridge._signal_store_path
        try:
            bridge._signal_store_path = str(seg)
            payload = bridge.status()
        finally:
            bridge._signal_store_path = original_path
    finally:
        bridge.close()
    runner = ctr.SessionRunner(ctr.RunnerConfig(
        protocol_path="unused", fixtures_path="unused",
        protocol_sha256="", fixtures_sha256="",
        output_root=str(tmp_path)))
    classification, rules, err = runner._validate_status_payload(
        payload)
    assert err is None, err
    assert classification == "fresh"
    assert rules == []


def test_runner_probe_ops_produce_no_discrepancies(v13_step, tmp_path):
    """Drive both runner ops end to end over a real segment state:
    the frozen probes must evaluate clean (zero discrepancies)."""
    seg, bridge = _segment_bridge(tmp_path)
    store = sp.SignalStore(str(seg / "signals.db"))
    session_dir = tmp_path / "session"
    session_dir.mkdir()
    ev = ctr.EvidenceAssembler(session_dir)
    runner = ctr.SessionRunner(ctr.RunnerConfig(
        protocol_path="unused", fixtures_path="unused",
        protocol_sha256="", fixtures_sha256="",
        output_root=str(tmp_path)))
    runner.pb, runner.SignalStore, runner.SignalPipeline, \
        runner.SignalValidationError = ctr._load_backend()
    runner.clock = ctr.SessionClock("2026-11-23")
    st = {"label": "B", "dir": seg, "db_path": str(seg / "bridge.db"),
          "bridge": bridge, "store": store, "crash_stack": [],
          "snapshots": [], "cumulative": 0.0, "tape_prices": [],
          "open_record": None, "presented": [], "paused": True}
    try:
        for idx, kind in enumerate(("PIPELINE_EVENTS",
                                    "PIPELINE_STATUS")):
            obs = ctr.OpObservation(step_id="P5-S4", op_index=idx,
                                    kind=kind)
            if kind == "PIPELINE_EVENTS":
                runner._exec_pipeline_events(ev, v13_step, st, obs)
            else:
                runner._exec_pipeline_status(ev, v13_step, st, obs)
            assert obs.detail  # every probe leaves an evidence line
        assert runner.discrepancies == []
    finally:
        bridge.close()
        store.close()
