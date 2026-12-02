"""PRICE input validation (Nov 27, 2026) — Zelator ingestion gap #3.

A PRICE tape update drives the paper bridge's exit engine. Before this
correction the only validation on that path was "numeric": a price of
zero or a negative number — never a real MNQ print — would have been
recorded on the durable tape and run through bracket/time-exit
evaluation, and a time exit would have filled at that absurd price.

The correction is plain input validation, at both mouths:
- the HTTP route (server.py signals_tradingview) rejects a PRICE that
  is not a finite positive number with 422 before anything is touched;
- PaperBridge.on_price (this file's subject) returns None for a price
  that is not finite and positive before the tape or any exit
  evaluation — defense in depth for non-HTTP callers.

NaN and infinity are covered explicitly (founder-directed verification
follow-up, Nov 27, 2026): NaN compares False against everything, so a
bare ``<= 0`` guard would wave it through both mouths, and +infinity
passes any positivity check. Both guards therefore test
``math.isfinite`` first.

A deviation band (how far a print may sit from the last price) is a
design parameter, deliberately NOT invented here; it belongs to the
D1 parser-hardening decision package.

Offline: a placeholder MONGO_URL is set before importing server (the
motor client is lazy and is rebound by the bridge before any use).
"""

import importlib.util
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")  # never contacted

import paper_bridge as pb  # noqa: E402


def _load_acceptance():
    path = os.path.join(os.path.dirname(__file__),
                        "test_paper_bridge_acceptance.py")
    spec = importlib.util.spec_from_file_location("acc_for_price", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _bridge(tmp_path):
    return pb.PaperBridge(
        db_path=str(tmp_path / "bridge.db"),
        signal_store_path=str(tmp_path / "signals.db"),
        test_execution_authorization=True)


def test_on_price_zero_never_reaches_tape(tmp_path):
    bridge = _bridge(tmp_path)
    assert bridge.on_price(0) is None
    assert bridge.on_price(0.0, ts="2026-11-27T16:05:00Z") is None
    assert bridge._last_tape() is None


def test_on_price_negative_never_reaches_tape(tmp_path):
    bridge = _bridge(tmp_path)
    assert bridge.on_price(-250.5) is None
    assert bridge._last_tape() is None


def test_on_price_valid_still_records(tmp_path):
    bridge = _bridge(tmp_path)
    bridge.on_price(26500.0)
    last = bridge._last_tape()
    assert last is not None and last["price"] == 26500.0


def test_on_price_nan_never_reaches_tape(tmp_path):
    bridge = _bridge(tmp_path)
    assert bridge.on_price(float("nan")) is None
    assert bridge.on_price(float("nan"), ts="2026-11-27T16:05:00Z") is None
    assert bridge._last_tape() is None


def test_on_price_infinity_never_reaches_tape(tmp_path):
    bridge = _bridge(tmp_path)
    assert bridge.on_price(float("inf")) is None
    assert bridge.on_price(float("-inf")) is None
    assert bridge._last_tape() is None


# ---------------------------------------------------------------------------
# Deviation band (G1 completion, Nov 27, 2026): a finite, positive price
# can still be an implausible print. Rule: deviation from the last
# ACCEPTED tape price must not EXCEED MAX_PRICE_DEVIATION_POINTS
# (1,000 ticks = 250.00 points; derivation in paper_bridge.py). The
# first price has no reference and becomes it.
# ---------------------------------------------------------------------------

def _deviation_entries(bridge):
    return [e for e in bridge.journal_entries()
            if e.get("action") == "PRICE_DEVIATION_REJECTED"]


def test_band_first_price_becomes_reference(tmp_path):
    bridge = _bridge(tmp_path)
    bridge.on_price(26500.0)
    assert bridge._last_tape()["price"] == 26500.0
    assert _deviation_entries(bridge) == []


def test_band_normal_step_accepted(tmp_path):
    bridge = _bridge(tmp_path)
    bridge.on_price(26500.0)
    bridge.on_price(26510.0)
    assert bridge._last_tape()["price"] == 26510.0
    assert _deviation_entries(bridge) == []


def test_band_exactly_at_limit_accepted(tmp_path):
    bridge = _bridge(tmp_path)
    bridge.on_price(26500.0)
    bridge.on_price(26750.0)  # exactly +250.00 points = 1,000 ticks
    assert bridge._last_tape()["price"] == 26750.0
    assert _deviation_entries(bridge) == []


def test_band_one_tick_beyond_rejected_and_journaled(tmp_path):
    bridge = _bridge(tmp_path)
    bridge.on_price(26500.0)
    assert bridge.on_price(26750.25) is None  # 1,001 ticks away
    assert bridge._last_tape()["price"] == 26500.0  # tape unmoved
    entries = _deviation_entries(bridge)
    assert len(entries) == 1
    detail = entries[0]["bridge"]
    assert detail["rejected_price"] == 26750.25
    assert detail["reference_price"] == 26500.0
    assert detail["deviation_ticks"] == 1001
    assert detail["limit_ticks"] == 1000


def test_band_ten_x_print_rejected(tmp_path):
    bridge = _bridge(tmp_path)
    bridge.on_price(26500.0)
    assert bridge.on_price(265000.0) is None
    assert bridge._last_tape()["price"] == 26500.0
    assert len(_deviation_entries(bridge)) == 1


def test_band_downward_spike_rejected(tmp_path):
    bridge = _bridge(tmp_path)
    bridge.on_price(26500.0)
    assert bridge.on_price(26100.0) is None  # -400 points
    assert bridge._last_tape()["price"] == 26500.0
    assert len(_deviation_entries(bridge)) == 1


def test_band_rejected_price_cannot_exit_open_position(tmp_path):
    acc = _load_acceptance()
    harness = acc.Harness(tmp_path)
    try:
        out = harness.b_record()
        harness.bridge.set_automation_paused(False)
        res = harness.bridge.execute_record(out["record"])
        assert res["status"] == "EXECUTED"  # LONG 1 @ 104.0, TP 130.0
        # A spike far beyond the target but out of band: if it were
        # evaluated it would close the position at the target. It is
        # rejected at the door instead.
        assert harness.bridge.on_price(500.0) is None
        assert len(_deviation_entries(harness.bridge)) == 1
        status = harness.bridge.status()
        assert status["paper"]["position"]["side"] == "LONG"
        exits = [e for e in harness.bridge.journal_entries()
                 if e.get("action") == "EXIT"]
        assert exits == []
        # And the tape still ends at the last accepted price, so the
        # next in-band print evaluates normally.
        assert harness.bridge.on_price(110.0) is None
        assert harness.bridge._last_tape()["price"] == 110.0
    finally:
        harness.close()
