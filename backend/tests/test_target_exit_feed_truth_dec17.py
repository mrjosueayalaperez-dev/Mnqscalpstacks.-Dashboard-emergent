"""Target-exit proof + live-feed truth (founder order Dec 17, 2026).

Journal truth on the live paper backend that morning: exactly 3
EXECUTION and 3 EXIT rows ever — TIME_EXIT (Dec 15, $0 stale tape),
STOP_LOSS (Dec 16, -$114), TIME_EXIT (Dec 17 04:00 ET, +$210; daily
+$96). TAKE_PROFIT had NEVER fired live; every entry's tp was 27333,
never reached. The long target route was asserted only as a reason
string in acceptance; short target, fill-at-tp, exact P&L, and the
journal row were unproven. Bracket rows also carried no trigger /
price_source_ts / age / stale evidence, status connectivity stated
LOCAL_ONLY in prose with no freshness fields, and the supplied-price
TIME_EXIT row (the Dec 17 04:00 exit) lacked the price_source_ts /
age / stale fields the scheduled route already journaled.

Pins, paper only (1 MNQ, $2/point, fill AT bracket price):
- LONG target: trigger above tp fills AT tp, exact P&L, flat,
  journal EXIT row carries bracket_exit evidence.
- SHORT target: same, mirrored.
- No exit one tick short of tp (either side).
- Status feed truth: no-price, fresh, and stale supplied tape are
  labeled in fields, live_feed always False.
- Supplied-price TIME_EXIT evidence carries price_source_ts / age /
  stale verdict and the current day+evening rule text.
"""
import importlib.util
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")

ET = ZoneInfo("America/New_York")


def _et(h, mi=0, d=14):
    return datetime(2023, 11, d, h, mi, tzinfo=ET)


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).with_name(filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


acc = _load("pb_acceptance_target_exit", "test_paper_bridge_acceptance.py")


@pytest.fixture()
def harness(tmp_path):
    h = acc.Harness(tmp_path)
    yield h
    h.close()


def _open_long(harness):
    out = harness.b_record()
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(out["record"])
    assert res["status"] == "EXECUTED", res
    return res["order"]


def _open_short(harness):
    rec = acc._b_record_with(
        harness, entry=100.0, stop=175.25, range_low=60.0,
        range_high=176.0, bars=acc._short_bars())
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "EXECUTED", res
    return res["order"]


def test_long_target_exit_fills_at_tp_exact_pnl_and_journals(harness):
    order = _open_long(harness)
    entry, tp = order["fill_price"], order["tp_price"]
    assert tp == 130.0 and order["qty"] == 1
    # One tick short of the target: still open, no exit.
    assert harness.bridge.on_price(tp - 0.25, ts=_et(10, 0)) is None
    assert harness.bridge.status()["paper"]["position"]["side"] == "LONG"
    # Trigger ABOVE tp fills AT tp (stated model), not at trigger.
    harness.bridge._now_fn = lambda: _et(10, 2)
    exit_entry = harness.bridge.on_price(tp + 1.0, ts=_et(10, 0))
    assert exit_entry["exit_reason"] == "TAKE_PROFIT"
    assert exit_entry["action"] == "EXIT_LONG"
    assert exit_entry["fill_price"] == tp
    assert exit_entry["exit_pnl"] == round((tp - entry) * 1 * 2, 2)
    assert exit_entry["exit_pnl"] > 0
    assert harness.bridge.status()["paper"]["position"]["side"] is None
    assert harness.bridge.status()["risk"]["daily_pnl"] == \
        exit_entry["exit_pnl"]
    ev = exit_entry["bracket_exit"]
    assert ev["trigger_price"] == tp + 1.0
    assert ev["bracket_price"] == tp and ev["tp_price"] == tp
    assert ev["sl_price"] == order["sl_price"]
    assert ev["avg_entry"] == entry
    assert ev["price_basis"] == "SUPPLIED_TAPE"
    assert ev["price_source_ts"] == _et(10, 0).isoformat()
    assert ev["price_age_seconds"] == 120.0
    assert ev["stale"] is None  # uninjected bridge: no verdict invented
    assert ev["staleness_threshold"] == "NOT_SET"
    # The durable journal EXIT row carries the same evidence.
    exits = [e for e in harness.bridge.journal_entries()
             if e.get("exit_reason") == "TAKE_PROFIT"]
    assert len(exits) == 1
    assert exits[0]["bracket_exit"]["trigger_price"] == tp + 1.0
    assert exits[0]["fill_price_source"] == "SIMULATED"


def test_short_target_exit_fills_at_tp_exact_pnl_and_journals(harness):
    order = _open_short(harness)
    assert order["resulting_position"]["side"] == "SHORT"
    assert order["fill_price"] == 100.0 and order["tp_price"] == 60.0
    assert harness.bridge.on_price(60.25, ts=_et(10, 0)) is None
    assert harness.bridge.status()["paper"]["position"]["side"] == "SHORT"
    harness.bridge._now_fn = lambda: _et(10, 2)
    exit_entry = harness.bridge.on_price(59.0, ts=_et(10, 0))
    assert exit_entry["exit_reason"] == "TAKE_PROFIT"
    assert exit_entry["action"] == "EXIT_SHORT"
    assert exit_entry["fill_price"] == 60.0  # at tp, not trigger 59
    assert exit_entry["exit_pnl"] == 80.0    # (100-60) x 1 x $2
    assert harness.bridge.status()["paper"]["position"]["side"] is None
    ev = exit_entry["bracket_exit"]
    assert ev["trigger_price"] == 59.0 and ev["tp_price"] == 60.0
    assert ev["sl_price"] == 175.25 and ev["avg_entry"] == 100.0
    assert ev["price_age_seconds"] == 120.0
    exits = [e for e in harness.bridge.journal_entries()
             if e.get("exit_reason") == "TAKE_PROFIT"]
    assert len(exits) == 1 and exits[0]["exit_pnl"] == 80.0


def test_status_feed_truth_no_price_fresh_and_stale(harness):
    bridge = harness.bridge
    bridge._staleness_threshold_seconds = 900.0  # Gate 2A adopted value
    bridge._now_fn = lambda: _et(10, 0)
    feed = bridge.status()["connectivity"]["feed"]
    assert feed["live_feed"] is False
    assert feed["price_basis"] == "SUPPLIED_TAPE"
    assert feed["last_price"] is None and feed["stale"] is None
    assert feed["label"].startswith("NO_PRICE_SUPPLIED")
    # Fresh supplied print (60 s old): labeled not stale, with fields.
    bridge.on_price(100.0, ts=_et(9, 59))
    feed = bridge.status()["connectivity"]["feed"]
    assert feed["last_price"] == 100.0
    assert feed["price_source_ts"] == _et(9, 59).isoformat()
    assert feed["price_age_seconds"] == 60.0
    assert feed["staleness_threshold_seconds"] == 900.0
    assert feed["stale"] is False and "not stale" in feed["label"]
    # An hour-old source stamp (delayed tape) reads STALE, never fresh.
    bridge.on_price(101.0, ts=_et(9, 0))
    feed = bridge.status()["connectivity"]["feed"]
    assert feed["price_age_seconds"] == 3600.0
    assert feed["stale"] is True and "STALE" in feed["label"]
    assert bridge.status()["connectivity"]["provider"] == "NOT_CONNECTED"


def test_supplied_price_time_exit_carries_feed_evidence(harness):
    _open_long(harness)
    harness.bridge._staleness_threshold_seconds = 900.0
    harness.bridge._now_fn = lambda: _et(15, 32)
    exit_entry = harness.bridge.on_price(110.0, ts=_et(15, 30))
    assert exit_entry["exit_reason"] == "TIME_EXIT"
    ev = exit_entry["time_exit"]
    assert ev["mechanism"] == "SUPPLIED_PRICE"
    assert ev["price"] == 110.0
    assert ev["price_source_ts"] == _et(15, 30).isoformat()
    assert ev["price_age_seconds"] == 120.0
    assert ev["stale"] is False
    assert "04:00 ET" in ev["rule"] and "15:30 ET" in ev["rule"]
