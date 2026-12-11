"""Stage 1 host agent — local tests (Dec 4, 2026).

The re-check is the second implementation of the founder's limits
(design §3.4): every refusal case is proven here, plus the watchdog's
local time exits, the engine-loss flatten, the OIF emergency file,
the Sim101 start guard, and the outcome bookkeeping. The engine and
the AddOn are faked at their seams (HTTP client object, folders) —
nothing here touches a network or a platform.
"""

import importlib.util
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

_HERE = Path(os.path.dirname(__file__))
_spec = importlib.util.spec_from_file_location(
    "host_agent", _HERE / "host_agent.py")
ha = importlib.util.module_from_spec(_spec)
sys.modules["host_agent"] = ha  # dataclasses resolve the module by name
_spec.loader.exec_module(ha)

ET = ha.ET_ZONE


def _intent(**over):
    now = datetime(2026, 12, 4, 10, 0, tzinfo=ET)
    intent = {
        "intent_id": "intent-1", "signal_id": "sig-1",
        "target_account": "Sim101", "strategy_id": "STRATEGY_B",
        "symbol": "MNQ", "qty": 1, "direction": "LONG",
        "entry_reference": 100.0, "structural_stop": 90.0,
        "target": 130.0, "planned_risk": {"total": 25.0},
        "issued_at": now.isoformat(),
        "expires_at": (now + timedelta(seconds=30)).isoformat(),
    }
    intent.update(over)
    return intent


def _limits():
    return ha.Limits()


def _state(**over):
    state = ha.DayState(date="2026-12-04")
    for k, v in over.items():
        setattr(state, k, v)
    return state


def _at(hh, mm):
    return datetime(2026, 12, 4, hh, mm, tzinfo=ET)


# ---------------------------------------------------------------------------
# The re-check — pass case and every refusal case
# ---------------------------------------------------------------------------

def test_valid_intent_passes():
    ok, reason = ha.validate_intent(_intent(), _limits(), _state(),
                                    _at(10, 0))
    assert ok and reason is None


@pytest.mark.parametrize("over,expected", [
    ({"target_account": "PA-APEX-674735-01"}, "NON_SIMULATOR_ACCOUNT"),
    ({"target_account": "LiveAccount"}, "NON_SIMULATOR_ACCOUNT"),
    ({"strategy_id": "STRATEGY_A"}, "STRATEGY_OUT_OF_SCOPE"),
    ({"symbol": "ES"}, "WRONG_SYMBOL"),
    ({"qty": 2}, "WRONG_QTY"),
    ({"planned_risk": {"total": 369.01}}, "RISK_CAP_EXCEEDED"),
    ({"planned_risk": None}, "PLANNED_RISK_MISSING"),
    ({"structural_stop": None}, "EXIT_FRAMEWORK_MISSING"),
    ({"target": None}, "EXIT_FRAMEWORK_MISSING"),
    ({"structural_stop": 110.0}, "BRACKET_GEOMETRY_INVALID"),
    ({"direction": "SIDEWAYS"}, "DIRECTION_INVALID"),
])
def test_recheck_refusals(over, expected):
    ok, reason = ha.validate_intent(_intent(**over), _limits(), _state(),
                                    _at(10, 0))
    assert not ok and reason == expected


def test_recheck_short_geometry():
    intent = _intent(direction="SHORT", structural_stop=110.0,
                     target=70.0)
    ok, _ = ha.validate_intent(intent, _limits(), _state(), _at(10, 0))
    assert ok
    bad = _intent(direction="SHORT", structural_stop=90.0, target=70.0)
    ok, reason = ha.validate_intent(bad, _limits(), _state(), _at(10, 0))
    assert not ok and reason == "BRACKET_GEOMETRY_INVALID"


def _fresh_intent(at, **over):
    """An intent issued at ``at`` (so its 30 s life is live then)."""
    base = {"issued_at": at.isoformat(),
            "expires_at": (at + timedelta(seconds=30)).isoformat()}
    base.update(over)
    return _intent(**base)


def test_recheck_expired_and_entries_closed():
    expired = _intent(expires_at=_at(9, 59).isoformat())
    ok, reason = ha.validate_intent(expired, _limits(), _state(),
                                    _at(10, 0))
    assert not ok and reason == "INTENT_EXPIRED"
    ok, reason = ha.validate_intent(_fresh_intent(_at(15, 15)),
                                    _limits(), _state(), _at(15, 15))
    assert not ok and reason == "ENTRIES_CLOSED"
    ok, _ = ha.validate_intent(_fresh_intent(_at(15, 14)), _limits(),
                               _state(), _at(15, 14))
    assert ok


def test_recheck_stateful_limits():
    ok, reason = ha.validate_intent(
        _intent(), _limits(), _state(seen_intent_ids=["intent-1"]),
        _at(10, 0))
    assert not ok and reason == "DUPLICATE_INTENT"
    ok, reason = ha.validate_intent(
        _intent(intent_id="i2"), _limits(),
        _state(open_position={"signal_id": "sig-0"}), _at(10, 0))
    assert not ok and reason == "POSITION_ALREADY_OPEN"
    ok, reason = ha.validate_intent(
        _intent(intent_id="i2"), _limits(), _state(trades_today=6),
        _at(10, 0))
    assert not ok and reason == "MAX_TRADES_REACHED"
    ok, reason = ha.validate_intent(
        _intent(intent_id="i2"), _limits(), _state(realized_pnl=-300.0),
        _at(10, 0))
    assert not ok and reason == "DAILY_LOSS_LIMIT_REACHED"
    # $200 exactly is within the cap; -$299.99 has not reached the halt.
    ok, _ = ha.validate_intent(
        _intent(intent_id="i2", planned_risk={"total": 200.0}),
        _limits(), _state(realized_pnl=-299.99), _at(10, 0))
    assert ok


# ---------------------------------------------------------------------------
# Start guard + limits sync guard
# ---------------------------------------------------------------------------

def test_agent_refuses_non_sim_account(tmp_path):
    with pytest.raises(ValueError):
        ha.HostAgent(
            engine=None, limits=_limits(),
            channel=ha.AddonChannel(tmp_path / "in", tmp_path / "out"),
            oif=ha.OifChannel(None), state_path=tmp_path / "s.json",
            log=ha.AppendOnlyLog(tmp_path / "log.jsonl"),
            host_id="h", account="LiveAccount")


def test_main_refuses_non_sim_account(tmp_path):
    rc = ha.main(["--account", "PA-APEX-674735-01",
                  "--addon-inbox", str(tmp_path / "in"),
                  "--addon-outbox", str(tmp_path / "out")])
    assert rc == 2


def test_limits_from_engine_rejects_non_sim():
    payload = {"limits": {
        "target_account": "LiveAccount", "symbol": "MNQ", "qty": 1,
        "planned_risk_cap_dollars": 369.0,
        "daily_loss_limit_dollars": 300.0, "max_trades_per_day": 6,
        "entries_close_et": "15:15", "flatten_deadline_et": "15:30",
        "host_hard_flatten_et": "15:40"}}
    with pytest.raises(ValueError):
        ha.Limits.from_engine(payload)


# ---------------------------------------------------------------------------
# Watchdog — local time exits + engine-loss flatten + OIF
# ---------------------------------------------------------------------------

class _FakeEngine:
    def __init__(self, intents=(), fail=False):
        self._intents = list(intents)
        self.fail = fail
        self.consumed = []
        self.reports = []

    def pending_intents(self):
        if self.fail:
            raise ConnectionError("engine down")
        return list(self._intents)

    def consume(self, intent_id, host_id):
        self.consumed.append(intent_id)
        # The real engine stops serving a consumed intent as pending.
        self._intents = [i for i in self._intents
                         if i["intent_id"] != intent_id]
        return {"status": "CONSUMED"}

    def report(self, report):
        self.reports.append(report)
        return {"status": "RECORDED"}


def _agent(tmp_path, engine, clock):
    agent = ha.HostAgent(
        engine=engine, limits=_limits(),
        channel=ha.AddonChannel(tmp_path / "inbox", tmp_path / "outbox"),
        oif=ha.OifChannel(tmp_path / "ati"),
        state_path=tmp_path / "state.json",
        log=ha.AppendOnlyLog(tmp_path / "log.jsonl"),
        host_id="test-host", account="Sim101",
        now_fn=lambda: clock["now"])
    # A live AddOn keeps its heartbeat file fresh.
    (tmp_path / "outbox" / "addon_heartbeat.txt").write_text("alive")
    return agent


def test_tick_blocks_forwarding_when_addon_not_live(tmp_path):
    clock = {"now": _at(10, 0)}
    engine = _FakeEngine(intents=[_intent()])
    agent = _agent(tmp_path, engine, clock)
    (tmp_path / "outbox" / "addon_heartbeat.txt").unlink()
    result = agent.tick()
    assert result["forwarded"] == 0
    assert engine.consumed == []  # the intent was never consumed


def test_watchdog_dead_addon_flattens_via_oif(tmp_path):
    import time as _time
    clock = {"now": _at(10, 0)}
    agent = _agent(tmp_path, _FakeEngine(), clock)
    agent.state.open_position = {"signal_id": "sig-1",
                                 "intent_id": "intent-1"}
    hb = tmp_path / "outbox" / "addon_heartbeat.txt"
    old = _time.time() - 120  # heartbeat two minutes stale
    os.utime(hb, (old, old))
    actions = agent.watchdog(_at(10, 1), engine_ok=True)
    assert actions == ["flatten_addon_dead"]
    assert list((tmp_path / "ati").glob("oif-*.txt"))


def test_watchdog_flattens_at_1530_and_hard_flattens_1540(tmp_path):
    clock = {"now": _at(15, 29)}
    agent = _agent(tmp_path, _FakeEngine(), clock)
    agent.state.open_position = {"signal_id": "sig-1",
                                 "intent_id": "intent-1"}
    assert agent.watchdog(_at(15, 29), engine_ok=True) == []
    actions = agent.watchdog(_at(15, 30), engine_ok=True)
    assert actions == ["flatten_1530"]
    # Once only per position.
    assert agent.watchdog(_at(15, 31), engine_ok=True) == []
    actions = agent.watchdog(_at(15, 40), engine_ok=True)
    assert actions == ["hard_flatten_1540"]
    oif_files = list((tmp_path / "ati").glob("oif-*.txt"))
    assert len(oif_files) == 1
    assert "FLATTENEVERYTHING" in oif_files[0].read_text()


def test_watchdog_engine_loss_flattens_open_position(tmp_path):
    clock = {"now": _at(10, 0)}
    agent = _agent(tmp_path, _FakeEngine(), clock)
    agent.state.open_position = {"signal_id": "sig-1",
                                 "intent_id": "intent-1"}
    agent._engine_last_ok = ha.time.monotonic() - 60  # down 60 s
    actions = agent.watchdog(_at(10, 1), engine_ok=False)
    assert actions == ["flatten_engine_lost"]
    assert list((tmp_path / "ati").glob("oif-*.txt"))  # OIF dropped too
    # No repeat while still down.
    assert agent.watchdog(_at(10, 2), engine_ok=False) == []


def test_watchdog_no_position_no_flatten(tmp_path):
    clock = {"now": _at(15, 45)}
    agent = _agent(tmp_path, _FakeEngine(), clock)
    assert agent.watchdog(_at(15, 45), engine_ok=True) == []
    assert not list((tmp_path / "ati").glob("oif-*.txt"))


# ---------------------------------------------------------------------------
# Tick flow — forward, refuse, outcomes, bookkeeping
# ---------------------------------------------------------------------------

def test_tick_forwards_valid_and_refuses_invalid(tmp_path):
    clock = {"now": _at(10, 0)}
    good = _intent()
    bad = _intent(intent_id="intent-2", signal_id="sig-2", qty=3)
    engine = _FakeEngine(intents=[good, bad])
    agent = _agent(tmp_path, engine, clock)
    result = agent.tick()
    assert result["forwarded"] == 1 and result["refused"] == 1
    assert engine.consumed == ["intent-1"]
    inbox = list((tmp_path / "inbox").glob("intent-*.json"))
    assert len(inbox) == 1
    kinds = [r["kind"] for r in engine.reports]
    assert "INTENT_REFUSED" in kinds and "HEARTBEAT" in kinds
    # A second tick does not re-report the same refusal.
    engine.reports.clear()
    agent.tick()
    assert "INTENT_REFUSED" not in [r["kind"] for r in engine.reports]


def test_outcomes_book_position_pnl_and_halt(tmp_path):
    clock = {"now": _at(10, 0)}
    engine = _FakeEngine()
    agent = _agent(tmp_path, engine, clock)
    agent.state.pending_intent_id = "intent-1"
    agent.process_outcomes([{
        "kind": "FILL", "intent_id": "intent-1", "signal_id": "sig-1",
        "direction": "LONG", "fill_price": 100.25}])
    assert agent.state.open_position["fill_price"] == 100.25
    assert agent.state.trades_today == 1
    agent.process_outcomes([{
        "kind": "EXIT", "intent_id": "intent-1", "signal_id": "sig-1",
        "pnl": -310.0}])
    assert agent.state.open_position is None
    assert agent.state.realized_pnl == -310.0
    # The daily-loss halt now refuses every new intent.
    ok, reason = ha.validate_intent(_fresh_intent(_at(10, 5),
                                                  intent_id="i9"),
                                    agent.limits, agent.state,
                                    _at(10, 5))
    assert not ok and reason == "DAILY_LOSS_LIMIT_REACHED"
    kinds = [r["kind"] for r in engine.reports]
    assert "FILL" in kinds and "EXIT" in kinds  # outcomes reported up


def test_bracket_anomaly_triggers_flatten_command(tmp_path):
    clock = {"now": _at(10, 0)}
    agent = _agent(tmp_path, _FakeEngine(), clock)
    agent.state.pending_intent_id = "intent-1"
    agent.process_outcomes([{
        "kind": "BRACKET_ANOMALY", "intent_id": "intent-1",
        "signal_id": "sig-1"}])
    cmds = list((tmp_path / "inbox").glob("command-flatten-*.json"))
    assert len(cmds) == 1
    assert json.loads(cmds[0].read_text())["reason"] == "BRACKET_ANOMALY"


def test_state_survives_restart(tmp_path):
    clock = {"now": _at(10, 0)}
    agent = _agent(tmp_path, _FakeEngine(), clock)
    agent.state.trades_today = 4
    agent.state.seen_intent_ids.append("intent-1")
    agent._save_state()
    agent2 = _agent(tmp_path, _FakeEngine(), clock)
    assert agent2.state.trades_today == 4
    assert "intent-1" in agent2.state.seen_intent_ids
