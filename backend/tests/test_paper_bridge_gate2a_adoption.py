"""Paper bridge — Gate 2A adoption (founder decision, Nov 25, 2026).

Gate 2A is the pair of Amendment A1 §A1.5 parameters: P-A1-1, the
price-staleness threshold, and P-A1-2, the recovery window width. The
founder adopted BOTH at 15 minutes (900 s), as an evidence standard
only — the adoption authorizes no deployment, migration, provider
connection, or activation, and every other gate stays closed.

Where the adoption lives: the values are recorded once, as
``GATE2A_STALENESS_THRESHOLD_SECONDS`` / ``GATE2A_RECOVERY_WINDOW_SECONDS``
in ``paper_bridge``, and applied at the single product construction
seam — ``paper_bridge_api.get_bridge``, the singleton the server
runs. The constructor's UNSET (``None``) defaults are deliberately
preserved: they are the seam the test suites and the
controlled-testing harness construct against, and protocol v1.2
pins that state (its runner asserts both parameters UNSET on the
bridges IT constructs). The pre-existing NOT_SET pins in
``test_paper_bridge_time_exit.py`` and
``test_paper_bridge_final_review.py`` therefore stand untouched —
they pin the uninjected seam, which this adoption does not move;
the supersession table in the implementation report
(``GATE-2A-IMPLEMENTATION-REPORT-2026-11-25.md``) records each one
and its disposition.

This file pins the founder's five conditions at the adopted values:

    1. The 15:30 ET exit is NEVER blocked by staleness — it fires
       at the most recent supplied price, stale or not.
    2. The price age is journaled as computed, with a stale /
       not-stale verdict against the adopted threshold (a negative
       age stays negative, flagged, never clamped).
    3. A recovered TIME_EXIT requires a verifiable price whose
       source timestamp falls inside the adopted window
       [deadline − 900 s, deadline] — the window alone never
       certifies a price.
    4. Recovery whose only price evidence falls outside the window
       books LATE_EXIT_EXCEPTION, never TIME_EXIT.
    5. The journal preserves the audit fields: original deadline,
       recovered price's source timestamp, price, classification.

Everything runs on the acceptance suite's Harness — the real
pipeline, Analyst consumer, and Stage 2 engine; nothing is mocked.
The fixture record's session date is 2023-11-14 (ET); its brackets
are 85.0 (stop) / 130.0 (target) and its entry is 104.0.
"""

import importlib.util
import inspect
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")  # never contacted

import paper_bridge as pb  # noqa: E402
import paper_bridge_api  # noqa: E402

ET = ZoneInfo("America/New_York")
SESSION = (2023, 11, 14)  # the acceptance fixture's session date (ET)


def _et(hour, minute, day=SESSION[2], month=SESSION[1], year=SESSION[0]):
    return datetime(year, month, day, hour, minute, tzinfo=ET)


def _load_module(name, filename):
    path = Path(__file__).with_name(filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


acc = _load_module("pb_acceptance_for_gate2a",
                   "test_paper_bridge_acceptance.py")
Harness = acc.Harness

ADOPTED = dict(
    staleness_threshold_seconds=pb.GATE2A_STALENESS_THRESHOLD_SECONDS,
    recovery_window_seconds=pb.GATE2A_RECOVERY_WINDOW_SECONDS)


def _restart(h, **bridge_kw):
    """Close the harness's bridge and construct a new one over the
    SAME journal DBs — the established restart pattern."""
    db_path = h.bridge.db_path
    store_path = str(h.dir / "signals.db")
    h.bridge.close()
    bridge_kw.setdefault("test_execution_authorization", True)
    h.bridge = pb.PaperBridge(db_path=db_path,
                              signal_store_path=store_path,
                              **bridge_kw)
    return h.bridge


def _replace_bridge(h, **bridge_kw):
    """Swap the harness's (fresh) bridge for a parameterized one over
    the same empty DBs, before any record is executed."""
    return _restart(h, **bridge_kw)


def _execute_b(h):
    out = h.b_record()
    h.bridge.set_automation_paused(False)
    res = h.bridge.execute_record(out["record"])
    assert res["status"] == "EXECUTED"
    return out["record"]


def _recovery_events(bridge):
    return [e["bridge"]["recovery_block"]["event"]
            for e in bridge.journal_entries()
            if e.get("action") == "RECOVERY_BLOCK"]


@pytest.fixture()
def harness(tmp_path):
    h = Harness(tmp_path)
    yield h
    h.close()


# ---------------------------------------------------------------------------
# The adoption itself: values, and the seam they live at
# ---------------------------------------------------------------------------

def test_adopted_constants_are_fifteen_minutes_each():
    assert pb.GATE2A_STALENESS_THRESHOLD_SECONDS == 900.0
    assert pb.GATE2A_RECOVERY_WINDOW_SECONDS == 900.0


def test_uninjected_constructor_defaults_remain_unset():
    # The preserved seam: adoption did NOT move the constructor
    # defaults — the controlled-testing harness (protocol v1.2)
    # constructs uninjected bridges and asserts exactly this state.
    params = inspect.signature(pb.PaperBridge.__init__).parameters
    assert params["staleness_threshold_seconds"].default is None
    assert params["recovery_window_seconds"].default is None


def test_product_singleton_carries_the_adopted_values(tmp_path,
                                                       monkeypatch):
    # The product construction seam: paper_bridge_api.get_bridge is
    # the singleton the server runs (its scheduler loop and PRICE
    # delegation read it), so the adopted values must be on THAT
    # bridge. Paths are redirected to the tmp dir; the singleton is
    # reset before and after so no other test sees this instance.
    monkeypatch.setattr(pb, "default_bridge_db_path",
                        lambda: str(tmp_path / "bridge.db"))
    monkeypatch.setattr(paper_bridge_api, "default_store_path",
                        lambda: str(tmp_path / "signals.db"))
    monkeypatch.setattr(paper_bridge_api, "_bridge", None)
    bridge = paper_bridge_api.get_bridge()
    try:
        assert bridge._staleness_threshold_seconds == 900.0
        assert bridge._staleness_threshold_seconds == \
            pb.GATE2A_STALENESS_THRESHOLD_SECONDS
        assert bridge._recovery_window_seconds == 900.0
        assert bridge._recovery_window_seconds == \
            pb.GATE2A_RECOVERY_WINDOW_SECONDS
    finally:
        bridge.close()
        paper_bridge_api._bridge = None


# ---------------------------------------------------------------------------
# Conditions 1 + 2 — Mechanism 1 at the adopted threshold: the exit
# always fires; the age is journaled as computed, with a verdict.
# ---------------------------------------------------------------------------

def test_condition1_stale_price_labeled_and_exit_not_blocked(harness):
    _replace_bridge(harness, **ADOPTED)
    _execute_b(harness)
    # Last supplied price stamped 15:40 ET — 1,200 s old at the
    # 16:00 deadline, beyond the adopted 900 s threshold.
    assert harness.bridge.on_price(110.0, ts=_et(15, 10)) is None
    exit_entry = harness.bridge.tick_time_exit(_et(15, 30))
    # Condition 1: the exit fires anyway, at that price.
    assert exit_entry["exit_reason"] == "TIME_EXIT"
    assert exit_entry["fill_price"] == 110.0
    evidence = exit_entry["time_exit"]
    assert evidence["mechanism"] == "SCHEDULED"
    # Condition 2: the actual age, and the verdict against the
    # adopted threshold — no NOT_SET marker remains.
    assert evidence["price_age_seconds"] == 1200.0
    assert evidence["staleness_threshold_seconds"] == 900.0
    assert evidence["stale"] is True
    assert "staleness_threshold" not in evidence


def test_condition2_fresh_price_labeled_not_stale(harness):
    _replace_bridge(harness, **ADOPTED)
    _execute_b(harness)
    # Stamped 15:50 ET — 600 s old at the deadline, inside the
    # adopted threshold.
    assert harness.bridge.on_price(110.0, ts=_et(15, 20)) is None
    exit_entry = harness.bridge.tick_time_exit(_et(15, 30))
    assert exit_entry["exit_reason"] == "TIME_EXIT"
    evidence = exit_entry["time_exit"]
    assert evidence["price_age_seconds"] == 600.0
    assert evidence["staleness_threshold_seconds"] == 900.0
    assert evidence["stale"] is False


def test_condition2_negative_age_journaled_as_computed(harness):
    # No price is supplied after execution: the only tape entry is
    # the position's own fill, whose source timestamp is the
    # fixture record's data_timestamp (18:59 ET — AFTER the
    # deadline), so the computed age is negative. Under adoption it
    # is still journaled as computed — never clamped — and flagged;
    # a negative age is not greater than the threshold, so the
    # verdict is not-stale and the flag carries the warning.
    _replace_bridge(harness, **ADOPTED)
    rec = _execute_b(harness)
    exit_entry = harness.bridge.tick_time_exit(_et(15, 30))
    assert exit_entry["exit_reason"] == "TIME_EXIT"
    evidence = exit_entry["time_exit"]
    expected_age = round(
        _et(15, 30).timestamp()
        - pb._to_et(rec["data_timestamp"]).timestamp(), 3)
    assert expected_age < 0
    assert evidence["price_age_seconds"] == expected_age
    assert evidence["price_stamped_after_deadline"] is True
    assert evidence["staleness_threshold_seconds"] == 900.0
    assert evidence["stale"] is False


# ---------------------------------------------------------------------------
# Conditions 3 + 5 — Mechanism 2 at the adopted window: a verifiable
# in-window price earns a recovered TIME_EXIT, fully audited.
# ---------------------------------------------------------------------------

def test_condition3_recovery_within_window_books_time_exit(harness):
    _execute_b(harness)
    # A price stamped 15:50 ET — inside the adopted window
    # [15:45, 16:00] — is on the recorded tape before the restart.
    assert harness.bridge.on_price(112.0, ts=_et(15, 20)) is None
    # Restart completing at 16:20 ET, the bridge carrying the
    # adopted Gate 2A values (as the product bridge now does).
    b2 = _restart(harness, now_fn=lambda: _et(15, 50), **ADOPTED)
    assert _recovery_events(b2) == ["RAISED", "LIFTED"]
    status = b2.status()
    assert status["paper"]["position"]["side"] is None
    exit_entry = status["paper"]["executions"][0]["exit"]
    assert exit_entry["exit_reason"] == "TIME_EXIT"
    assert exit_entry["fill_price"] == 112.0
    assert "late_exit_exception" not in exit_entry
    evidence = exit_entry["time_exit"]
    assert evidence["mechanism"] == "RESTART_RECOVERY"
    assert evidence["recovered"] is True
    # Condition 5 — the audit fields: original deadline, the
    # recovered price and ITS source timestamp, the window applied.
    assert evidence["deadline_et"] == _et(15, 30).isoformat()
    assert evidence["price_source_ts"] == _et(15, 20).isoformat()
    assert evidence["price"] == 112.0
    assert evidence["recovery_window_seconds"] == 900.0


# ---------------------------------------------------------------------------
# Condition 4 — price evidence outside the window never earns the
# TIME_EXIT label: LATE_EXIT_EXCEPTION, with the discrepancy kept.
# ---------------------------------------------------------------------------

def test_condition4_price_stamped_after_deadline_never_qualifies(
        harness):
    _execute_b(harness)
    # Storage-seam fault injection (the suite's established pattern):
    # restamp the tape so the ONLY price evidence is stamped 16:20
    # ET — 20 minutes AFTER the deadline, outside the adopted
    # window [15:45, 16:00]. (A live 16:20 update would have closed
    # the position through the supplied-price evaluator; this state
    # is what a crash between the deadline and the mirror leaves
    # for the recovery pass to judge.)
    stamp = _et(15, 50)
    harness.bridge._db.execute(
        "UPDATE bridge_price_tape SET source_epoch = ?, source_ts = ?",
        (stamp.timestamp(), stamp.isoformat()))
    harness.bridge._db.commit()
    # Restart at 16:25 ET with the adopted values: the startup pass
    # finds no qualifying price — the position stays open, blocked.
    b2 = _restart(harness, now_fn=lambda: _et(15, 55), **ADOPTED)
    assert _recovery_events(b2) == ["RAISED"]
    assert b2.status()["paper"]["position"]["side"] == "LONG"
    assert b2.status()["paper"]["executions"][0]["status"] == "OPEN"
    # The first post-restart price resolves it — as
    # LATE_EXIT_EXCEPTION, never TIME_EXIT, with the adopted window
    # on the record (not NOT_SET) and the full discrepancy kept.
    exit_entry = b2.on_price(108.0, ts=_et(16, 0))
    assert exit_entry["exit_reason"] == pb.EXIT_LATE_EXCEPTION
    assert exit_entry["exit_reason"] != "TIME_EXIT"
    assert "time_exit" not in exit_entry
    evidence = exit_entry["late_exit_exception"]
    assert evidence["mechanism"] == "RESTART_RECOVERY"
    assert evidence["recovered"] is False
    assert evidence["deadline_et"] == _et(15, 30).isoformat()
    assert evidence["actual_exit_ts_et"] == _et(16, 0).isoformat()
    assert evidence["recovery_failure_reason"] == "NO_VERIFIABLE_PRICE"
    assert evidence["recovery_window"] == 900.0
    assert _recovery_events(b2) == ["RAISED", "LIFTED"]


def test_condition5_timestamp_less_price_never_qualifies(harness):
    _execute_b(harness)
    # A price supplied with NO timestamp lands on the tape with no
    # source epoch: it is a price, but it is not VERIFIABLE — it can
    # never be placed inside the window, so it can never earn a
    # recovered TIME_EXIT.
    assert harness.bridge.on_price(111.0) is None
    # Restart the next morning with the adopted values: the startup
    # pass raises the block and the position stays open — neither
    # the timestamp-less price nor the position's own fill (stamped
    # 18:59 ET, after the deadline) qualifies.
    b2 = _restart(harness, now_fn=lambda: _et(10, 0, day=15), **ADOPTED)
    assert _recovery_events(b2) == ["RAISED"]
    assert b2.status()["paper"]["position"]["side"] == "LONG"
    assert b2.status()["paper"]["executions"][0]["status"] == "OPEN"
    # A timestamp-less post-restart price resolves the position —
    # as LATE_EXIT_EXCEPTION, with no source timestamp claimed.
    exit_entry = b2.on_price(109.0)
    assert exit_entry["exit_reason"] == pb.EXIT_LATE_EXCEPTION
    assert "time_exit" not in exit_entry
    evidence = exit_entry["late_exit_exception"]
    assert evidence["recovery_failure_reason"] == "NO_VERIFIABLE_PRICE"
    assert evidence["recovery_window"] == 900.0
    assert evidence["price_source_ts"] is None
    # And nowhere in the journal did any TIME_EXIT get booked.
    assert not any(e.get("exit_reason") == "TIME_EXIT"
                    for e in b2.journal_entries())
