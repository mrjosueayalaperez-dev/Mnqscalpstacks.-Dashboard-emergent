"""Phantom P&L fix (Dec 19, 2026, paper only).

Live incident: Dec 18 manual close LONG 27,550 @ 27,625 (+$150)
flattened in memory but never reached the bridge journal, so the
execution row stayed OPEN. On the PR #75 deploy restart, recovery
resurrected it and booked a duplicate TIME_EXIT at tape 28,059
(+$1,018; daily_pnl 89.50 -> 1,107.50, above TP 27,847.25 yet
labeled TIME_EXIT). daily_trades also counted all-time executions.

Fixes pinned here: operator closes notify the bridge (EXIT
MANUAL_CLOSE / FLATTEN_ALL / KILL_SWITCH + execution CLOSED),
reset_session journals SESSION_RESET daily_pnl=0, rehydrate
flat-guard, recovery fills capped at the bracket with TP/SL
labels, session-date daily_trades. Fixture: entry 104, SL 85,
TP 130, session 2023-11-14 ET (acceptance harness).
"""

import asyncio
import importlib.util
import os
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")
os.environ.setdefault(
    "MQ_COMMAND_TREE",
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))))

import paper_bridge as pb  # noqa: E402

ET = ZoneInfo("America/New_York")


def _et(hour, minute, day=14):
    return datetime(2023, 11, day, hour, minute, tzinfo=ET)


def _load_module(name, filename):
    path = Path(__file__).with_name(filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


acc = _load_module("pb_acceptance_for_phantom",
                   "test_paper_bridge_acceptance.py")
Harness = acc.Harness


@pytest.fixture()
def harness(tmp_path):
    h = Harness(tmp_path)
    yield h
    h.close()


def _restart(h, **bridge_kw):
    db_path = h.bridge.db_path
    store_path = str(h.dir / "signals.db")
    h.bridge.close()
    bridge_kw.setdefault("test_execution_authorization", True)
    h.bridge = pb.PaperBridge(db_path=db_path,
                              signal_store_path=store_path,
                              **bridge_kw)
    return h.bridge


def _execute_b(h):
    out = h.b_record()
    h.bridge.set_automation_paused(False)
    res = h.bridge.execute_record(out["record"])
    assert res["status"] == "EXECUTED", res
    return out["record"]


def _manual_close(h, price=112.0):
    srv = h.bridge.server
    h.reset_cooldown()
    return asyncio.run(srv._execute_order(srv.OperatorOrder(
        action="CLOSE_LONG", symbol="MNQ", qty=1,
        order_type="LIMIT", limit_price=price)))


def _exits(bridge):
    return [e for e in bridge.journal_entries()
            if str(e.get("action") or "").startswith("EXIT_")]


def test_manual_close_then_restart_flat_pnl_unchanged(harness):
    rec = _execute_b(harness)
    srv = harness.bridge.server
    srv._operator_state["daily_pnl"] = -60.5  # earlier exits that day
    assert harness.bridge.on_price(112.0, ts=_et(15, 29)) is None
    _manual_close(harness, 112.0)  # +$16 -> daily -44.50
    assert srv._operator_state["daily_pnl"] == -44.5
    assert srv._operator_state["position"]["side"] is None
    row = harness.bridge._get_execution(rec["signal_id"])
    assert row["status"] == "CLOSED"
    assert row["exit_entry"]["exit_reason"] == "MANUAL_CLOSE"
    assert row["exit_entry"]["fill_price"] == 112.0
    assert row["exit_entry"]["exit_pnl"] == 16.0

    # Restart past the deadline with a recovery window: the phantom
    # route. Nothing may re-exit; P&L must not move.
    b2 = _restart(harness, recovery_window_seconds=900,
                  now_fn=lambda: _et(15, 50))
    status = b2.status()
    assert status["paper"]["position"]["side"] is None
    assert status["risk"]["daily_pnl"] == -44.5
    assert status["risk"]["daily_trades"] == 1  # this session only
    assert b2._get_execution(rec["signal_id"])["status"] == "CLOSED"
    assert [e["exit_reason"] for e in _exits(b2)] == ["MANUAL_CLOSE"]


def test_genuine_past_deadline_position_still_recovers(harness):
    rec = _execute_b(harness)
    assert harness.bridge.on_price(112.0, ts=_et(15, 29)) is None
    b2 = _restart(harness, recovery_window_seconds=900,
                  now_fn=lambda: _et(15, 50))
    status = b2.status()
    assert status["paper"]["position"]["side"] is None
    assert status["risk"]["daily_pnl"] == 16.0
    exit_entry = b2._get_execution(rec["signal_id"])["exit_entry"]
    assert exit_entry["exit_reason"] == "TIME_EXIT"
    assert exit_entry["fill_price"] == 112.0
    assert exit_entry["time_exit"]["mechanism"] == "RESTART_RECOVERY"


@pytest.mark.parametrize("tape,reason,fill,pnl", [
    (140.0, "TAKE_PROFIT", 130.0, 52.0),   # beyond TP 130
    (80.0, "STOP_LOSS", 85.0, -38.0),      # beyond SL 85
])
def test_recovery_fill_capped_at_bracket(harness, tape, reason,
                                         fill, pnl):
    rec = _execute_b(harness)
    # A gap print recorded on the tape inside the deadline window
    # (supplied while the process was down / position unmonitored):
    # recovery must cap at the bracket that would have exited
    # first, never book the tape price beyond it as TIME_EXIT.
    harness.bridge._record_tape(tape, _et(15, 29))
    b2 = _restart(harness, recovery_window_seconds=900,
                  now_fn=lambda: _et(15, 50))
    assert b2.status()["paper"]["position"]["side"] is None
    assert b2.status()["risk"]["daily_pnl"] == pnl
    exit_entry = b2._get_execution(rec["signal_id"])["exit_entry"]
    assert exit_entry["exit_reason"] == reason
    assert exit_entry["fill_price"] == fill
    assert exit_entry["exit_pnl"] == pnl
    cap = exit_entry["time_exit"]["bracket_cap"]
    assert cap["tape_price"] == tape
    assert cap["capped_fill_price"] == fill
    assert cap["uncapped_reason"] == "TIME_EXIT"


def test_reset_session_then_restart_zero(harness):
    rec = _execute_b(harness)
    srv = harness.bridge.server
    srv._operator_state["daily_pnl"] = 1107.5  # phantom-inflated day
    _manual_close(harness, 112.0)
    asyncio.run(srv.operator_control("reset_session"))
    assert srv._operator_state["daily_pnl"] == 0.0
    assert srv._operator_state["daily_trades"] == 0
    resets = [e for e in harness.bridge.journal_entries()
              if e.get("action") == "SESSION_RESET"]
    assert len(resets) == 1 and resets[0]["daily_pnl"] == 0.0

    b2 = _restart(harness, recovery_window_seconds=900,
                  now_fn=lambda: _et(15, 50))
    status = b2.status()
    assert status["paper"]["position"]["side"] is None
    assert status["risk"]["daily_pnl"] == 0.0
    assert status["risk"]["daily_trades"] == 0
    assert b2._get_execution(rec["signal_id"])["status"] == "CLOSED"


@pytest.mark.parametrize("action,reason", [
    ("flatten", "FLATTEN_ALL"),
    ("kill", "KILL_SWITCH"),
])
def test_flatten_and_kill_notify_bridge(harness, action, reason):
    rec = _execute_b(harness)
    srv = harness.bridge.server
    srv._operator_state["daily_pnl"] = 89.5
    asyncio.run(srv.operator_control(action))
    row = harness.bridge._get_execution(rec["signal_id"])
    assert row["status"] == "CLOSED"
    assert row["exit_entry"]["exit_reason"] == reason
    assert row["exit_entry"]["fill_price"] is None  # no fill invented
    assert row["exit_entry"]["exit_pnl"] == 0.0

    b2 = _restart(harness, recovery_window_seconds=900,
                  now_fn=lambda: _et(15, 50))
    assert b2.status()["paper"]["position"]["side"] is None
    assert b2.status()["risk"]["daily_pnl"] == 89.5
    assert [e["exit_reason"] for e in _exits(b2)] == [reason]


def test_rehydrate_flat_guard_legacy_witness(harness):
    """EXIT journaled but execution row never marked CLOSED (the
    mirror interrupted between the two writes): rehydrate must
    not resurrect, even with a beyond-TP tape price waiting."""
    rec = _execute_b(harness)
    bridge = harness.bridge
    bridge.server._operator_state["daily_pnl"] = 89.5
    bridge.server._operator_state["position"] = \
        bridge.server._flat_position()
    bridge._journal("EXIT", {
        "ts": "2023-11-14T20:00:00+00:00",
        "action": "EXIT_LONG", "exit_reason": "MANUAL_CLOSE",
        "fill_price": 112.0, "exit_pnl": 16.0,
        "resulting_position": bridge.server._flat_position(),
        "daily_pnl": 89.5,
        "bridge": {"signal_id": rec["signal_id"]},
    })
    bridge._record_tape(140.0, _et(15, 29))
    assert bridge.open_execution()["status"] == "OPEN"  # stale row

    b2 = _restart(harness, recovery_window_seconds=900,
                  now_fn=lambda: _et(15, 50))
    assert b2.status()["paper"]["position"]["side"] is None
    assert b2.status()["risk"]["daily_pnl"] == 89.5
    assert b2._get_execution(rec["signal_id"])["status"] == "CLOSED"
    actions = [e.get("action") for e in b2.journal_entries()]
    assert "REHYDRATE_FLAT_GUARD" in actions
    assert [e["exit_reason"] for e in _exits(b2)] == ["MANUAL_CLOSE"]


def test_daily_trades_counts_session_date_only(harness):
    _execute_b(harness)
    bridge = harness.bridge
    for i in range(3):  # prior-session executions, all-time bait
        bridge._save_execution({
            "signal_id": f"old-{i}", "status": "CLOSED",
            "strategy_id": "STRATEGY_B",
            "record": {"data_timestamp": "2023-11-13T15:00:00+00:00"},
            "review": None, "risk_decision": None,
            "order_entry": None, "exit_entry": None, "reason": None,
            "created_ts": "2023-11-13T15:00:00+00:00",
        })
    b2 = _restart(harness, now_fn=lambda: _et(10, 0))
    assert b2.status()["paper"]["position"]["side"] == "LONG"
    assert b2.status()["risk"]["daily_trades"] == 1


def test_evening_session_date_crosses_midnight():
    # 01:00 ET belongs to the evening session started the day before.
    assert pb.PaperBridge._session_date_for_et(
        _et(1, 0, day=15)) == date(2023, 11, 14)
    assert pb.PaperBridge._session_date_for_et(
        _et(19, 0, day=14)) == date(2023, 11, 14)
    assert pb.PaperBridge._session_date_for_et(
        _et(10, 0, day=14)) == date(2023, 11, 14)
