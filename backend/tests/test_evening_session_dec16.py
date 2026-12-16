"""Evening session (founder ruling Dec 16, 2026): keep 15:30 ET day
flatten; system may fire back up 18:00 ET, night session 18:00-04:00
ET, evening last entry 03:45 ET, evening flatten 04:00 ET.
1 MNQ / $369 per trade / $300 daily max unchanged. Paper only."""

import copy
import importlib.util
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")

import paper_bridge as pb  # noqa: E402

ET = ZoneInfo("America/New_York")
BASIS = "Founder approved paper-only"


def _et(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=ET)


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).with_name(filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


acc = _load("pb_acceptance_evening", "test_paper_bridge_acceptance.py")


@pytest.fixture()
def harness(tmp_path):
    h = acc.Harness(tmp_path)
    yield h
    h.close()


def test_evening_approval_granted_6pm_expires_4am_next_day():
    state = {}
    rec = pb.grant_risk_approval(state, actor="founder", basis=BASIS,
                                 now=_et(2026, 12, 16, 18, 0))
    # 04:00 ET Dec 17 == 09:00 UTC
    assert rec["expires_at"] == "2026-12-17T09:00:00+00:00"
    ok, check, _ = pb.evaluate_risk_approval(state, _et(2026, 12, 17, 3, 59))
    assert (ok, check) == (True, pb.APPROVAL_CHECK_OK)
    ok, check, _ = pb.evaluate_risk_approval(state, _et(2026, 12, 17, 4, 0))
    assert (ok, check) == (False, pb.APPROVAL_CHECK_EXPIRED)


def test_evening_approval_granted_after_midnight_expires_4am_same_day():
    state = {}
    rec = pb.grant_risk_approval(state, actor="founder", basis=BASIS,
                                 now=_et(2026, 12, 17, 1, 30))
    assert rec["expires_at"] == "2026-12-17T09:00:00+00:00"


def test_day_approval_unchanged_caps_1530():
    state = {}
    rec = pb.grant_risk_approval(state, actor="founder", basis=BASIS,
                                 now=_et(2026, 12, 16, 10, 0),
                                 expires_at=_et(2026, 12, 20, 10, 0))
    assert rec["expires_at"] == "2026-12-16T20:30:00+00:00"  # 15:30 ET


def test_no_session_between_1530_and_1800():
    with pytest.raises(ValueError):
        pb.grant_risk_approval({}, actor="founder", basis=BASIS,
                               now=_et(2026, 12, 16, 17, 30))


def test_evening_position_flattens_4am_not_1530(harness):
    # Evening approval in force; bridge clock at 19:00 ET Dec 16.
    harness.bridge._now_fn = lambda: _et(2026, 12, 16, 19, 0)
    state = harness.bridge.server._operator_state
    pb.grant_risk_approval(state, actor="founder", basis=BASIS,
                           now=_et(2026, 12, 16, 18, 5))
    out = harness.b_record()
    rec = copy.deepcopy(out["record"])
    rec["data_timestamp"] = _et(2026, 12, 16, 19, 0).isoformat()
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "EXECUTED", res
    assert res["risk_decision"]["session_window"] == "EVENING"
    # Still open through the night; no 15:30-style exit at 23:00 or 03:59.
    assert harness.bridge.tick_time_exit(_et(2026, 12, 16, 23, 0)) is None
    assert harness.bridge.on_price(
        110.0, ts=_et(2026, 12, 17, 3, 59)) is None
    assert harness.bridge.status()["paper"]["position"]["side"] == "LONG"
    # Flatten at 04:00 ET.
    exit_entry = harness.bridge.tick_time_exit(_et(2026, 12, 17, 4, 0))
    assert exit_entry["exit_reason"] == "TIME_EXIT"
    assert harness.bridge.status()["paper"]["position"]["side"] is None


def test_day_position_still_flattens_1530(harness):
    out = harness.b_record()  # fixture session date 2023-11-14
    harness.bridge.set_automation_paused(False)
    assert harness.bridge.execute_record(out["record"])["status"] == "EXECUTED"
    assert harness.bridge.on_price(
        110.0, ts=_et(2023, 11, 14, 15, 29)) is None
    exit_entry = harness.bridge.on_price(
        110.0, ts=_et(2023, 11, 14, 15, 30))
    assert exit_entry["exit_reason"] == "TIME_EXIT"
