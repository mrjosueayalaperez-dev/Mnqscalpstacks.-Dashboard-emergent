"""Agent-context wiring tests (Dec 17, 2026).

The merged-but-inert agents A2/A4/A5/A7/A8/A9 now run in one read-only
cycle. These tests pin the honesty contract: supporting only,
trade_permission always False, A1 Director brief + A3 ESTIMATED
DOM (never true depth), A7 UNVERIFIABLE
without a second leg, one agent's failure never 500s the cycle, and
EN/ES labels on every agent.
"""
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agent_context_api import build_agent_context  # noqa: E402

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 12, 17, 10, 35, tzinfo=ET)


def _bars(minutes=65):
    start = datetime(2026, 12, 17, 9, 30, tzinfo=ET)
    bars = []
    price = 26800.0
    for i in range(minutes):
        price += 0.5 if i % 3 else -0.25
        bars.append({
            "time": int((start + timedelta(minutes=i)).timestamp()),
            "open": price, "high": price + 1.0, "low": price - 1.0,
            "close": price + 0.25, "volume": 100 + i,
        })
    return bars


def _status():
    return {"risk": {"kill_switch": False, "automation_paused": True,
                     "automated_entries": "NOT BLOCKED",
                     "daily_pnl": 0.0, "max_daily_loss": -300.0,
                     "strategy_b_paper_profile": {
                         "profile": "STRATEGY_B_PAPER", "qty": 1,
                         "risk_cap_dollars": 369.0}},
            "paper": {"position": {"qty": 0}}}


def _by_id(ctx):
    return {a["agent_id"]: a for a in ctx["agents"]}


def test_cycle_shape_and_no_trade_permission():
    ctx = build_agent_context(bars=_bars(), tick={"price": 26832.0},
                              bars_fetched_at=NOW.timestamp(),
                              status=_status(), journal=[], now=NOW)
    assert ctx["paper_only"] is True
    assert ctx["supporting_only"] is True
    assert ctx["trade_permission"] is False
    assert [a["agent_id"] for a in ctx["agents"]] == [
        "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9"]
    for agent in ctx["agents"]:
        assert agent["trade_permission"] is False
        assert agent["supporting_only"] is True
        assert agent["label"]["en"] and agent["label"]["es"]


def test_director_and_dom_honest_not_simulated():
    agents = _by_id(build_agent_context(bars=[], status=_status(),
                                        journal=[], now=NOW))
    # A1 Director built Dec 17: brief over the cycle, EN/ES, no permission.
    assert agents["A1"]["record_count"] == 1
    brief = agents["A1"]["records"][0]
    assert brief["trade_permission"] is False
    assert brief["summary"]["en"] and brief["summary"]["es"]
    # A3 DOM with no bars fails closed; never claims true depth.
    assert agents["A3"]["status"] == "NO_DATA"
    assert agents["A3"]["is_true_depth"] is False
    assert agents["A3"]["depth_available"] is False
    # A6 gamma unified into the cycle (Dec 17): no gamma supplied
    # here, so NO_DATA is stated honestly, route retained for detail.
    assert agents["A6"]["status"] == "NO_DATA"
    assert agents["A6"]["route"] == "/api/gamma-context"


def test_agents_actually_run_on_bars():
    agents = _by_id(build_agent_context(
        bars=_bars(), bars_fetched_at=NOW.timestamp(),
        status=_status(), journal=[], now=NOW))
    assert agents["A2"]["record_count"] >= 3
    assert agents["A4"]["record_count"] >= 1
    # A7 has no NQ leg: its own UNVERIFIABLE, never a divergence claim.
    assert agents["A7"]["record_count"] == 1
    assert "UNVERIFIABLE" in agents["A7"]["classifications"]
    # A8 reports coverage over this cycle's A4/A5 records.
    assert "coverage" in agents["A8"]
    # A3 DOM estimated tape on real bars, never true depth.
    assert agents["A3"]["status"] == "ESTIMATED"
    assert agents["A3"]["records"][0]["is_true_depth"] is False
    # A9 ran and disclosed its expectation basis.
    assert agents["A9"]["record_count"] >= 1
    assert agents["A9"]["expectation_basis"]


def test_empty_inputs_fail_closed_not_fabricated():
    ctx = build_agent_context(bars=[], tick=None, status=None,
                              journal=None, now=NOW)
    agents = _by_id(ctx)
    # A4 with no bars: exactly its INSUFFICIENT record.
    assert agents["A4"]["record_count"] == 1
    assert ctx["trade_permission"] is False
    for agent in ctx["agents"]:
        assert agent["status"] != "ERROR" or agent["record_count"] == 0


def test_records_are_capped_counts_exact():
    agents = _by_id(build_agent_context(
        bars=_bars(120), bars_fetched_at=NOW.timestamp(),
        status=_status(), journal=[], now=NOW))
    for agent in agents.values():
        assert len(agent["records"]) <= 5
    assert agents["A4"]["record_count"] > len(agents["A4"]["records"])
