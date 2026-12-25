"""A1 ATTENTION root-cause fix (Dec 25, 2026).

Live evidence: A1 ATTENTION listed A6 OK_DELAYED, A8 DISCREPANCY,
A9 UNSAFE-STATE. A6 was a director bug (OK_DELAYED is healthy);
A9 was stale tape on the CME Christmas closure while flat+paused
(expected, labeled MARKET_CLOSED_STALE_EXPECTED, still DELAYED);
A8 DISCREPANCY is real and must keep A1 at ATTENTION — no fake green.
"""
from datetime import datetime, timezone

from director import build_director_brief
from sentinel.sentinel import evaluate_cycle

CHRISTMAS = datetime(2026, 12, 25, 23, 32, tzinfo=timezone.utc)
OPEN_DAY = datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)  # Wed 10am ET


def _status(age=105511, paused=True, qty=0):
    return {
        "environment": "PAPER",
        "paper": {"position": {"side": None, "qty": qty,
                               "unrealized_pnl": 0.0}, "executions": []},
        "risk": {"automation_paused": paused, "kill_switch": False,
                 "daily_pnl": 97.5,
                 "strategy_b_paper_profile": {"risk_cap_dollars": 369.0}},
        "connectivity": {"provider": "NOT_CONNECTED",
                         "feed": {"price_basis": "SUPPLIED_TAPE",
                                  "live_feed": False,
                                  "price_age_seconds": age}},
    }


def _run(now, **kw):
    return evaluate_cycle(
        {"status": _status(**kw), "journal": [],
         "analyst_calls_today": 0},
        {"kill_switch": False,
         "automation_paused": kw.get("paused", True), "flags": {}},
        now=now)


def test_director_ok_delayed_is_ok_not_attention():
    brief = build_director_brief([
        {"agent_id": "A6", "status": "OK_DELAYED", "record_count": 1},
        {"agent_id": "A2", "status": "OK", "record_count": 4},
    ], bars_supplied=809)
    assert brief["cycle_status"] == "OK"
    assert brief["agents_attention"] == []
    assert "A6" in brief["agents_ok"]


def test_director_a8_discrepancy_still_attention_no_fake_green():
    brief = build_director_brief([
        {"agent_id": "A6", "status": "OK_DELAYED", "record_count": 1},
        {"agent_id": "A8", "status": "DISCREPANCY", "record_count": 699},
        {"agent_id": "A9", "status": "COMPLIANT", "record_count": 2},
    ], bars_supplied=809)
    assert brief["cycle_status"] == "ATTENTION"
    assert brief["agents_attention"] == [
        {"agent_id": "A8", "status": "DISCREPANCY"}]


def test_sentinel_christmas_stale_flat_paused_is_expected_closed():
    out = _run(CHRISTMAS)
    feed = [r for r in out["records"] if r["role"] == "feed_health"]
    assert feed and feed[0]["classification"] == "COMPLIANT"
    assert "MARKET_CLOSED_STALE_EXPECTED" in feed[0]["observation"]
    assert feed[0]["evidence_label"] == "DELAYED"
    assert out["sentinel"]["roles"]["feed_health"]["status"] == "COMPLIANT"


def test_sentinel_stale_on_open_day_still_unsafe():
    out = _run(OPEN_DAY)
    feed = [r for r in out["records"] if r["role"] == "feed_health"]
    assert feed and feed[0]["classification"] == "UNSAFE-STATE"


def test_sentinel_christmas_stale_but_armed_still_unsafe():
    out = _run(CHRISTMAS, paused=False)
    feed = [r for r in out["records"] if r["role"] == "feed_health"]
    assert feed and feed[0]["classification"] == "UNSAFE-STATE"
