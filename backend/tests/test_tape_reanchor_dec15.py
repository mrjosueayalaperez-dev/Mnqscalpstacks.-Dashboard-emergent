"""Dec 15, 2026 tape wedge — deviation-guard re-anchor tests.

Live failure: last accepted tape price 26,469.50 (morning) stranded
in the durable bridge_price_tape; by 17:01 ET the market was ~26,054
— 1,660 ticks out — so every supplied price rejected
PRICE_DEVIATION_REJECTED, rejected prices never moved the reference,
and neither PR #53 route (pipeline price, Yahoo backstop, both via
bridge.on_price) could ever drive an exit evaluation again.

Repair pinned here: only when the reference is stale beyond the
Gate 2A 900 s threshold AND 3 consecutive supplied prices are
mutually within the 1,000-tick (250 pt) band does the third
re-anchor the tape (journaled TAPE_REANCHORED, recorded, evaluated
normally — a crossed stop fires). Lone/second prints, fresh
references, inconsistent candidates, and un-establishable tape age
all reject exactly as before. Paper only.

Offline: a placeholder MONGO_URL is set before importing server (the
motor client is lazy and is rebound by the bridge before any use).
"""

import importlib.util
import os
import sys
from datetime import timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")  # never contacted

import paper_bridge as pb  # noqa: E402

# The live stranded reference and its morning stamp.
REF_PRICE = 26469.50
REF_TS = "2026-12-15T08:39:00-05:00"
# Evening prints near the live ~26,054 market: >250 pts from the
# reference, mutually within a few points of each other.
STALE_PRINTS = [
    (26054.0, "2026-12-15T17:01:00-05:00"),
    (26060.0, "2026-12-15T17:02:00-05:00"),
    (26055.0, "2026-12-15T17:03:00-05:00"),
]


def _load_acceptance():
    path = os.path.join(os.path.dirname(__file__),
                        "test_paper_bridge_acceptance.py")
    spec = importlib.util.spec_from_file_location(
        "acc_for_reanchor", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _bridge(tmp_path):
    return pb.PaperBridge(
        db_path=str(tmp_path / "bridge.db"),
        signal_store_path=str(tmp_path / "signals.db"),
        test_execution_authorization=True)


def _seed_reference(bridge):
    bridge.on_price(REF_PRICE, ts=REF_TS)
    assert bridge._last_tape()["price"] == REF_PRICE


def _entries(bridge, action):
    return [e for e in bridge.journal_entries()
            if e.get("action") == action]


def test_stale_tape_three_consistent_prints_reanchor_on_third(tmp_path):
    bridge = _bridge(tmp_path)
    _seed_reference(bridge)
    assert bridge.on_price(*STALE_PRINTS[0]) is None
    assert bridge.on_price(*STALE_PRINTS[1]) is None
    assert bridge._last_tape()["price"] == REF_PRICE  # unmoved so far
    assert bridge.on_price(*STALE_PRINTS[2]) is None  # no position
    assert bridge._last_tape()["price"] == STALE_PRINTS[2][0]
    reanchored = _entries(bridge, "TAPE_REANCHORED")
    assert len(reanchored) == 1
    entry = reanchored[0]
    assert entry["phase"] == "SIM_LOG_ONLY"
    assert entry["origin"] == "PAPER_BRIDGE"
    detail = entry["bridge"]
    assert detail["old_reference_price"] == REF_PRICE
    assert detail["new_reference_price"] == STALE_PRINTS[2][0]
    assert detail["candidate_prices"] == [p for p, _ in STALE_PRINTS]
    # 08:39 -> 17:03 ET = 8h24m = 30,240 s, beyond Gate 2A's 900 s.
    assert detail["tape_age_seconds"] == 30240.0
    assert detail["staleness_threshold_seconds"] == 900.0
    assert detail["age_basis"] == "source_ts"
    assert detail["risk_approval_status"] == "UNAPPROVED"
    # The first two prints rejected visibly, exactly as before.
    assert len(_entries(bridge, "PRICE_DEVIATION_REJECTED")) == 2
    # And the tape is live again: the next in-band print is accepted.
    bridge.on_price(26058.0, ts="2026-12-15T17:04:00-05:00")
    assert bridge._last_tape()["price"] == 26058.0


def test_single_and_two_stale_prints_still_rejected(tmp_path):
    bridge = _bridge(tmp_path)
    _seed_reference(bridge)
    assert bridge.on_price(*STALE_PRINTS[0]) is None
    assert bridge._last_tape()["price"] == REF_PRICE
    assert bridge.on_price(*STALE_PRINTS[1]) is None
    assert bridge._last_tape()["price"] == REF_PRICE
    assert _entries(bridge, "TAPE_REANCHORED") == []
    assert len(_entries(bridge, "PRICE_DEVIATION_REJECTED")) == 2


def test_inconsistent_candidates_do_not_reanchor(tmp_path):
    bridge = _bridge(tmp_path)
    _seed_reference(bridge)
    # 26054 then 25700 span 354 pts > the 250 pt band: the run
    # resets (restarting at 25700), so 26055 is only candidate two.
    assert bridge.on_price(26054.0, ts=STALE_PRINTS[0][1]) is None
    assert bridge.on_price(25700.0, ts=STALE_PRINTS[1][1]) is None
    assert bridge.on_price(26055.0, ts=STALE_PRINTS[2][1]) is None
    assert bridge._last_tape()["price"] == REF_PRICE
    assert _entries(bridge, "TAPE_REANCHORED") == []
    # A genuinely consistent run of three still re-anchors.
    assert bridge.on_price(26060.0, ts="2026-12-15T17:04:00-05:00") is None
    assert bridge._last_tape()["price"] == REF_PRICE
    bridge.on_price(26058.0, ts="2026-12-15T17:05:00-05:00")
    assert bridge._last_tape()["price"] == 26058.0
    assert len(_entries(bridge, "TAPE_REANCHORED")) == 1


def test_fresh_tape_out_of_band_prints_still_rejected(tmp_path):
    bridge = _bridge(tmp_path)
    _seed_reference(bridge)
    # Same prices, but minutes after the reference stamp: age is
    # within the Gate 2A threshold, so no re-anchor, ever.
    for price, ts in [(26054.0, "2026-12-15T08:40:00-05:00"),
                      (26060.0, "2026-12-15T08:41:00-05:00"),
                      (26055.0, "2026-12-15T08:42:00-05:00"),
                      (26058.0, "2026-12-15T08:43:00-05:00")]:
        assert bridge.on_price(price, ts=ts) is None
        assert bridge._last_tape()["price"] == REF_PRICE
    assert _entries(bridge, "TAPE_REANCHORED") == []
    assert len(_entries(bridge, "PRICE_DEVIATION_REJECTED")) == 4


def test_exactly_at_staleness_threshold_is_not_stale(tmp_path):
    bridge = _bridge(tmp_path)
    _seed_reference(bridge)
    # Age exactly 900 s is not beyond the threshold (Gate 2A stale
    # is age > threshold): rejected, and it does not count as a
    # candidate — three more consistent prints are needed.
    assert bridge.on_price(26054.0, ts="2026-12-15T08:54:00-05:00") is None
    assert bridge.on_price(26060.0, ts="2026-12-15T08:54:01-05:00") is None
    assert bridge.on_price(26055.0, ts="2026-12-15T08:54:02-05:00") is None
    assert bridge._last_tape()["price"] == REF_PRICE
    bridge.on_price(26058.0, ts="2026-12-15T08:54:03-05:00")
    assert bridge._last_tape()["price"] == 26058.0
    assert len(_entries(bridge, "TAPE_REANCHORED")) == 1


def test_within_band_behavior_unchanged_and_clears_candidates(tmp_path):
    bridge = _bridge(tmp_path)
    _seed_reference(bridge)
    # Two stale candidates, then a within-band print against the
    # (stale) reference: accepted immediately, no re-anchor entry,
    # and the candidate run is cleared.
    assert bridge.on_price(*STALE_PRINTS[0]) is None
    assert bridge.on_price(*STALE_PRINTS[1]) is None
    bridge.on_price(26300.0, ts="2026-12-15T17:03:00-05:00")
    assert bridge._last_tape()["price"] == 26300.0
    assert _entries(bridge, "TAPE_REANCHORED") == []
    # Out-of-band against the new reference, stale again: the old
    # candidates do not carry over — two prints still reject.
    assert bridge.on_price(25900.0, ts="2026-12-15T17:30:00-05:00") is None
    assert bridge.on_price(25905.0, ts="2026-12-15T17:31:00-05:00") is None
    assert bridge._last_tape()["price"] == 26300.0
    bridge.on_price(25902.0, ts="2026-12-15T17:32:00-05:00")
    assert bridge._last_tape()["price"] == 25902.0
    assert len(_entries(bridge, "TAPE_REANCHORED")) == 1


def test_unestablishable_tape_age_never_reanchors(tmp_path):
    bridge = _bridge(tmp_path)
    # A tape row with no source stamp and an unparseable recorded
    # stamp: age cannot be established, so the guard stays shut.
    bridge._db.execute(
        "INSERT INTO bridge_price_tape"
        " (price, source_epoch, source_ts, recorded_ts)"
        " VALUES (?, NULL, NULL, 'not-a-time')", (REF_PRICE,))
    bridge._db.commit()
    for price, ts in STALE_PRINTS:
        assert bridge.on_price(price, ts=ts) is None
        assert bridge._last_tape()["price"] == REF_PRICE
    assert _entries(bridge, "TAPE_REANCHORED") == []
    assert len(_entries(bridge, "PRICE_DEVIATION_REJECTED")) == 3


def test_restart_resets_candidates(tmp_path):
    bridge = _bridge(tmp_path)
    _seed_reference(bridge)
    assert bridge.on_price(*STALE_PRINTS[0]) is None
    assert bridge.on_price(*STALE_PRINTS[1]) is None
    # Candidate state is in-memory only: a fresh bridge on the same
    # durable tape starts counting from zero.
    bridge2 = _bridge(tmp_path)
    assert bridge2.on_price(*STALE_PRINTS[2]) is None
    assert bridge2._last_tape()["price"] == REF_PRICE
    assert bridge2.on_price(26058.0, ts="2026-12-15T17:04:00-05:00") is None
    bridge2.on_price(26057.0, ts="2026-12-15T17:05:00-05:00")
    assert bridge2._last_tape()["price"] == 26057.0
    assert len(_entries(bridge2, "TAPE_REANCHORED")) == 1


def test_reanchor_print_fires_crossed_stop(tmp_path):
    acc = _load_acceptance()
    harness = acc.Harness(tmp_path)
    try:
        out = harness.b_record()
        harness.bridge.set_automation_paused(False)
        res = harness.bridge.execute_record(out["record"])
        assert res["status"] == "EXECUTED"  # LONG 1 @ 104, SL 85
        pos = harness.bridge.server._operator_state["position"]
        assert pos["side"] == "LONG" and pos["sl_price"] == 85.0
        # Strand the tape reference far above the market, stamped at
        # the record's own time (the Dec 15 shape: reference frozen
        # while the market moved through the stop).
        record_et = pb._to_et(out["record"]["data_timestamp"])
        harness.bridge._record_tape(500.0, record_et)
        # Market prints below the stop, an hour later: out of band
        # against the stranded 500, so the first two reject and the
        # position stays open...
        base = record_et + timedelta(seconds=3600)
        assert harness.bridge.on_price(
            80.0, ts=base.isoformat()) is None
        assert harness.bridge.on_price(
            79.0, ts=(base + timedelta(seconds=60)).isoformat()) is None
        assert harness.bridge.server._operator_state["position"][
            "side"] == "LONG"
        # ...and the third consistent print re-anchors AND runs exit
        # evaluation: the crossed stop fires on that print.
        exit_entry = harness.bridge.on_price(
            80.5, ts=(base + timedelta(seconds=120)).isoformat())
        assert exit_entry is not None
        assert exit_entry["exit_reason"] == "STOP_LOSS"
        assert exit_entry["fill_price"] == 85.0
        assert harness.bridge.server._operator_state["position"][
            "side"] is None
        assert harness.bridge._last_tape()["price"] == 80.5
        assert len(_entries(harness.bridge, "TAPE_REANCHORED")) == 1
    finally:
        harness.close()
