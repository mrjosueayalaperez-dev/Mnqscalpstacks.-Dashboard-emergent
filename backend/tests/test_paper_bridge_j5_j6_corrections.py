"""Paper bridge — J5/J6 CORRECTION ROUND (Nov 25, 2026).

Founder-authorized corrections of the two gaps the final review
round (Nov 21, 2026) characterized but did not fix:

    J5 — the bridge had NO holiday calendar: a CME full-day
         holiday (Thanksgiving, Thu Nov 26, 2026) was treated
         exactly like any other session day. The correction adds a
         data-driven CME full-day holiday calendar
         (``market_calendar``) and wires it into the session-day
         logic: a Strategy B record whose session date is a listed
         full-day closure is refused fail-closed with
         HOLIDAY_SESSION_CLOSED and journaled; the session-keyed
         time-exit routes (Mechanism 1's scheduler, the
         supplied-price evaluator) stand down for a position whose
         session date is a listed holiday. Early-close days are
         NOT in the table and no early-close behavior is invented.

    J6 — the exit-mirror crash variant was NOT detected by the
         Item D consistency check: the engine books an exit and the
         process dies before the bridge mirrors it, leaving the
         execution row OPEN and the position rehydrated from that
         stale row — row and position agree with each other, both
         stale together, so surfaces (a)–(c) see nothing. The
         correction adds surface (d): the engine journal's exit
         entries are compared against the bridge's open execution,
         at startup (the engine journal found at construction) and
         before new entries (this process's engine journal). A
         divergence is journaled ENGINE_BRIDGE_INCONSISTENCY and
         blocks entries — never silently repaired: the missing
         mirror entry is not fabricated and the stale row is not
         quietly closed.

The J6 "before" characterization (from the final review round,
Item D limits, and re-verified by a scratch reproduction run
before this correction was written): constructing the state below
— engine journal holding an EXIT_LONG the bridge journal never
mirrored, row OPEN — produced ZERO inconsistency entries and no
consistency block; the stale position simply rehydrated. The
tests here construct exactly that state and pin the corrected
behavior.

Everything runs on the acceptance suite's Harness — the real
pipeline, Analyst consumer, and Stage 2 engine; nothing is mocked.
Crash states are built with the final review round's conventions:
an engine exit booked directly through the engine (the crash lands
between that booking and ``_mirror_exit_locked``), and a restart
constructed WITHOUT closing the first bridge (a process death has
no close()).
"""

import copy
import importlib.util
import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")  # never contacted

import market_calendar as mc  # noqa: E402
import paper_bridge as pb  # noqa: E402

ET = ZoneInfo("America/New_York")
UTC = timezone.utc


def _load_module(name, filename):
    path = Path(__file__).with_name(filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


acc = _load_module("pb_acceptance_for_j5_j6",
                   "test_paper_bridge_acceptance.py")
Harness = acc.Harness


@pytest.fixture()
def harness(tmp_path):
    h = Harness(tmp_path)
    yield h
    h.close()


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


def _execute_b_on(h, data_timestamp_iso):
    """Execute the fixture record with its data_timestamp overridden
    so the bridge derives a different session date (deterministic
    test data; the record is otherwise the pipeline's own output).
    The fixture record's brackets are 85.0 (stop) / 130.0 (target),
    entry 104.0."""
    out = h.b_record()
    rec = copy.deepcopy(out["record"])
    rec["data_timestamp"] = data_timestamp_iso
    h.bridge.set_automation_paused(False)
    res = h.bridge.execute_record(rec)
    assert res["status"] == "EXECUTED", res
    return rec


def _inconsistencies(bridge):
    return [e for e in bridge.journal_entries()
            if e.get("action") == "ENGINE_BRIDGE_INCONSISTENCY"]


def _book_engine_exit_unmirrored(h):
    """Book a bracket exit through the ENGINE only — the state the
    exit-mirror crash variant leaves behind: the engine journal
    holds the exit and the engine is flat, but the bridge mirror
    (``_mirror_exit_locked``) never ran, so the bridge journal has
    no EXIT entry and the execution row is still OPEN."""
    srv = h.bridge.server
    exit_entry = pb._run(srv._check_bracket_exits(130.0))
    assert exit_entry is not None
    assert exit_entry["exit_reason"] == "TAKE_PROFIT"
    return exit_entry


# ---------------------------------------------------------------------------
# J5 — the calendar itself
# ---------------------------------------------------------------------------

def test_j5_calendar_recognizes_2026_full_day_closures():
    expected = {
        date(2026, 1, 1): "New Year's Day",
        date(2026, 1, 19): "Martin Luther King Jr. Day",
        date(2026, 2, 16): "Presidents Day",
        date(2026, 4, 3): "Good Friday",
        date(2026, 5, 25): "Memorial Day",
        date(2026, 6, 19): "Juneteenth",
        date(2026, 7, 3): "Independence Day (observed)",
        date(2026, 9, 7): "Labor Day",
        date(2026, 11, 26): "Thanksgiving Day",
        date(2026, 12, 25): "Christmas Day",
    }
    for d, name in expected.items():
        assert mc.is_cme_full_day_holiday(d), d
        assert mc.cme_holiday_name(d) == name, d


def test_j5_calendar_ordinary_days_are_not_holidays():
    # A normal trading Thursday and Wednesday in the same week as
    # Thanksgiving, the Friday after (an early-close day on CME's
    # published schedule — NOT a full-day closure, and no
    # early-close behavior is invented for it), and two ordinary
    # days adjacent to other listed closures.
    for d in (date(2026, 11, 19), date(2026, 11, 25),
              date(2026, 11, 27), date(2026, 7, 2),
              date(2026, 12, 24)):
        assert not mc.is_cme_full_day_holiday(d), d
        assert mc.cme_holiday_name(d) is None, d


# ---------------------------------------------------------------------------
# J5 — the entry gate and the time-exit routes
# ---------------------------------------------------------------------------

def test_j5_thanksgiving_entry_refused_fail_closed_and_journaled(harness):
    out = harness.b_record()
    rec = copy.deepcopy(out["record"])
    rec["data_timestamp"] = "2026-11-26T15:00:00+00:00"  # 10:00 EST
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "REJECTED"
    assert res["reason"] == pb.R_HOLIDAY_SESSION_CLOSED
    # Journaled, with the holiday named in the evidence.
    rejections = [e for e in harness.bridge.journal_entries()
                  if e.get("action") == "REJECTED"
                  and (e.get("bridge") or {}).get("reason")
                  == pb.R_HOLIDAY_SESSION_CLOSED]
    assert len(rejections) == 1
    detail = rejections[0]["bridge"]["risk_decision"]["detail"]
    assert "2026-11-26" in detail and "Thanksgiving" in detail
    # Fail-closed: no position, no open execution; the execution
    # row records the refusal.
    assert harness.bridge.open_execution() is None
    assert harness.bridge.status()["paper"]["position"]["side"] is None
    row = harness.bridge._get_execution(rec["signal_id"])
    assert row["status"] == "REJECTED"
    assert row["reason"] == pb.R_HOLIDAY_SESSION_CLOSED
    # The reason is deterministic for the record (its session date
    # never changes): a re-presentation returns the existing
    # rejection as a duplicate rather than re-evaluating.
    res2 = harness.bridge.execute_record(rec)
    assert res2["status"] == "DUPLICATE"
    assert harness.bridge.open_execution() is None


def test_j5_normal_thursday_executes_and_scheduler_fires(harness):
    # Thursday Nov 19, 2026 — an ordinary session day in the same
    # week as Thanksgiving — is unaffected by the calendar: the
    # entry executes and Mechanism 1 fires at 16:00 ET.
    _execute_b_on(harness, "2026-11-19T15:00:00+00:00")  # 10:00 EST
    assert harness.bridge.on_price(
        110.0, ts=datetime(2026, 11, 19, 15, 30, tzinfo=ET)) is None
    exit_entry = harness.bridge.tick_time_exit(
        datetime(2026, 11, 19, 16, 0, tzinfo=ET))
    assert exit_entry["exit_reason"] == "TIME_EXIT"
    assert exit_entry["time_exit"]["mechanism"] == "SCHEDULED"
    assert exit_entry["time_exit"]["session_date"] == "2026-11-19"


def test_j5_time_exit_routes_stand_down_on_holiday_session_date(harness):
    # A position whose STORED session date is a holiday — a legacy
    # state the entry gate can no longer create (e.g. opened before
    # the calendar existed). Built by executing on Wednesday
    # Nov 25, 2026 and then rewriting the stored record's
    # data_timestamp at the storage seam (fault injection, the
    # acceptance suite's own pattern for lost-tape state).
    rec = _execute_b_on(harness, "2026-11-25T15:00:00+00:00")
    bridge = harness.bridge
    row = bridge._get_execution(rec["signal_id"])
    stored = copy.deepcopy(row["record"])
    stored["data_timestamp"] = "2026-11-26T15:00:00+00:00"
    bridge._db.execute(
        "UPDATE bridge_executions SET record = ? WHERE signal_id = ?",
        (json.dumps(stored), rec["signal_id"]))
    bridge._db.commit()
    # Mechanism 1 (scheduler) does not treat the holiday as a
    # session day: a 16:00 ET tick on Nov 26 fires nothing. (Before
    # the J5 correction this tick closed the position — the
    # behavior the original Item B pin recorded.)
    assert bridge.tick_time_exit(
        datetime(2026, 11, 26, 16, 0, tzinfo=ET)) is None
    # The supplied-price evaluator stands down on the same ground.
    assert bridge.on_price(
        110.0, ts=datetime(2026, 11, 26, 16, 5, tzinfo=ET)) is None
    # The position remains open and visible — not closed, not
    # erased; restart recovery owns a past-deadline position.
    assert bridge.status()["paper"]["position"]["side"] == "LONG"
    assert bridge.open_execution()["status"] == "OPEN"


# ---------------------------------------------------------------------------
# J6 — the exit-mirror reconciliation
# ---------------------------------------------------------------------------

def test_j6_exit_mirror_variant_detected_at_startup(harness):
    out = harness.b_record()
    rec = out["record"]
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "EXECUTED", res
    _book_engine_exit_unmirrored(harness)
    # The "before" state, exactly as characterized: the engine
    # journal holds the exit (the helper reads one), the bridge
    # journal holds no mirrored EXIT, and the row is still OPEN.
    # Under the pre-correction surfaces (a)–(c) this state produced
    # no detection at all (scratch reproduction, J5/J6 fix report).
    assert len(harness.bridge._engine_journal_exit_entries(
        harness.bridge.server.db)) == 1
    assert harness.bridge.open_execution()["status"] == "OPEN"

    # Process death: NO close(). A new bridge over the same DB.
    b2 = pb.PaperBridge(db_path=harness.bridge.db_path,
                        signal_store_path=str(harness.dir / "signals.db"),
                        test_execution_authorization=True)
    harness.bridge2 = b2
    try:
        entries = _inconsistencies(b2)
        assert len(entries) == 1
        divergences = entries[0]["bridge"]["divergences"]
        assert {d["type"] for d in divergences} == {
            "ENGINE_EXIT_NOT_MIRRORED_IN_BRIDGE_JOURNAL"}
        divergence = divergences[0]
        assert divergence["signal_id"] == rec["signal_id"]
        assert divergence["engine_exit"]["exit_reason"] == "TAKE_PROFIT"
        assert divergence["engine_exit"]["fill_price"] == 130.0
        # Blocked: the consistency block is up (the recovery block
        # is also up for this past-deadline fixture position and is
        # the reason a fresh entry reports first — both blocks are
        # recorded; neither is hidden).
        status = b2.status()
        assert status["risk"]["consistency_block"] is not None
        b2.set_automation_paused(False)
        harness.reset_cooldown()
        fresh = copy.deepcopy(rec)
        fresh["signal_id"] = "fresh-during-j6-startup-block"
        res2 = b2.execute_record(fresh)
        assert res2["status"] == "REJECTED"
        assert res2["reason"] in (pb.R_RECOVERY_BLOCK,
                                  pb.R_CONSISTENCY_BLOCK)
        # NOT silently repaired: the stale row is still OPEN, no
        # exit was fabricated into it, and the position still shows
        # — the divergence is recorded, not absorbed.
        row = b2._get_execution(rec["signal_id"])
        assert row["status"] == "OPEN"
        assert row["exit_entry"] is None
        assert status["paper"]["position"]["side"] == "LONG"
    finally:
        # bridge2.close() restores ITS snapshot; bridge1.close()
        # then restores the pristine pre-execution state (the
        # final review round's crash-test cleanup order).
        if getattr(harness, "bridge2", None) is not None:
            harness.bridge2.close()
            harness.bridge2 = None
        harness.bridge.close()


def test_j6_exit_mirror_detected_before_new_entries_mid_session(harness):
    out = harness.b_record()
    rec = out["record"]
    harness.bridge.set_automation_paused(False)
    res = harness.bridge.execute_record(rec)
    assert res["status"] == "EXECUTED", res
    _book_engine_exit_unmirrored(harness)
    bridge = harness.bridge
    # Nothing has run a reconciliation seam yet in this process:
    # no block, no journal trace — detection is owed to the seams,
    # and the pre-entry seam is the one that fires next.
    assert bridge._consistency_block is None
    assert _inconsistencies(bridge) == []

    harness.reset_cooldown()
    fresh = copy.deepcopy(rec)
    fresh["signal_id"] = "fresh-during-j6-mid-session"
    res2 = bridge.execute_record(fresh)
    assert res2["status"] == "REJECTED"
    assert res2["reason"] == pb.R_CONSISTENCY_BLOCK
    entries = _inconsistencies(bridge)
    assert len(entries) == 1
    assert {d["type"] for d in entries[0]["bridge"]["divergences"]} == {
        "ENGINE_EXIT_NOT_MIRRORED_IN_BRIDGE_JOURNAL"}
    assert "pre-entry" in entries[0]["bridge"]["note"]
    assert bridge.status()["risk"]["automated_entries"] == \
        "BLOCKED — INCONSISTENCY UNRESOLVED"
    # Still not repaired: the stale row is OPEN with no exit entry.
    row = bridge._get_execution(rec["signal_id"])
    assert row["status"] == "OPEN"
    assert row["exit_entry"] is None


def test_j6_healthy_states_pass_reconciliation_without_false_positive(
        harness):
    bridge = harness.bridge
    out = harness.b_record()
    rec = out["record"]
    bridge.set_automation_paused(False)
    res = bridge.execute_record(rec)
    assert res["status"] == "EXECUTED", res
    # Mid-session, position open, no engine exit exists: the live
    # engine journal yields no exit entries, and a second record is
    # refused for the ordinary reason — POSITION_ALREADY_OPEN, not
    # an inconsistency.
    assert bridge._engine_journal_exit_entries(bridge.server.db) == []
    harness.reset_cooldown()
    second = copy.deepcopy(rec)
    second["signal_id"] = "second-while-healthy-open"
    res2 = bridge.execute_record(second)
    assert res2["status"] == "REJECTED"
    assert res2["reason"] == pb.R_POSITION_OPEN
    assert _inconsistencies(bridge) == []
    assert bridge._consistency_block is None

    # Close the position through the normal mirrored route, then
    # open a new one. The engine journal now DOES hold an exit —
    # the first position's, mirrored and closed in its time — and
    # the reconciliation must not mistake it for the new position's
    # unmirrored exit (the timestamp ordering is the discriminator).
    exit_entry = bridge.on_price(130.0)
    assert exit_entry["exit_reason"] == "TAKE_PROFIT"
    assert bridge._get_execution(rec["signal_id"])["status"] == "CLOSED"
    harness.reset_cooldown()
    third = copy.deepcopy(rec)
    third["signal_id"] = "third-after-mirrored-exit"
    res3 = bridge.execute_record(third)
    assert res3["status"] == "EXECUTED", res3
    harness.reset_cooldown()
    fourth = copy.deepcopy(rec)
    fourth["signal_id"] = "fourth-while-second-position-open"
    res4 = bridge.execute_record(fourth)
    assert res4["status"] == "REJECTED"
    assert res4["reason"] == pb.R_POSITION_OPEN
    assert _inconsistencies(bridge) == []

    # A normal restart over the same journal (the established
    # close-and-reconstruct pattern) with the position still open:
    # no inconsistency, no consistency block. (The engine journal of
    # the previous process is not readable in this arrangement —
    # the surface renders no verdict — and the fixture position's
    # recovery block is the only block, correctly attributed.)
    b2 = _restart(harness)
    assert _inconsistencies(b2) == []
    status = b2.status()
    assert status["risk"]["consistency_block"] is None
    assert status["risk"]["automated_entries"] == \
        "BLOCKED — RECOVERY PENDING"
    assert status["paper"]["position"]["side"] == "LONG"


def test_j6_unreadable_engine_journal_renders_no_verdict(harness):
    bridge = harness.bridge
    out = harness.b_record()
    rec = out["record"]
    bridge.set_automation_paused(False)
    res = bridge.execute_record(rec)
    assert res["status"] == "EXECUTED", res
    # No handle at all, and a handle of an unexpected shape: both
    # are unreadable journals, and an unreadable journal renders NO
    # verdict — the surface returns no divergences rather than
    # inventing one in either direction.
    assert bridge._engine_journal_exit_entries(None) is None
    assert bridge._engine_journal_exit_entries(object()) is None
    open_exec = bridge.open_execution()
    assert open_exec is not None
    assert bridge._exit_mirror_divergences(open_exec, None) == []
    assert bridge._exit_mirror_divergences(open_exec, object()) == []
