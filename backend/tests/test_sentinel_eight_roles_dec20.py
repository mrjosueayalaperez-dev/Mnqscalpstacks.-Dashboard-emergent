"""A9 Sentinel eight watch/report roles (founder Dec 20, 2026).

Watch/report only: trade_permission=false, no orders/broker/deploy.
"""
from datetime import datetime, timezone

from sentinel.sentinel import evaluate_cycle

NOW = datetime(2026, 12, 21, 2, 0, tzinfo=timezone.utc)  # 9 PM ET Dec 20
EXPECTED = {"kill_switch": False, "automation_paused": False, "flags": {}}


def status(**over):
    s = {
        "environment": "PAPER",
        "paper": {"position": {"side": None, "qty": 0,
                               "unrealized_pnl": 0.0},
                  "executions": []},
        "risk": {"automation_paused": False, "kill_switch": False,
                 "automated_entries": "NOT BLOCKED", "daily_pnl": 0.0,
                 "strategy_b_paper_profile": {"risk_cap_dollars": 369.0}},
        "connectivity": {"provider": "NOT_CONNECTED",
                         "feed": {"price_basis": "SUPPLIED_TAPE",
                                  "live_feed": False,
                                  "price_age_seconds": 30}},
    }
    s.update(over)
    return s


def run(snap):
    snap.setdefault("journal", [])
    snap.setdefault("analyst_calls_today", 0)
    return evaluate_cycle(snap, EXPECTED, now=NOW)


def test_eight_roles_present_watch_only():
    out = run({"status": status()})
    sen = out["sentinel"]
    assert sen["mode"] == "WATCH_ONLY"
    assert sen["trade_permission"] is False
    assert sen["authority"] == {
        "can_place_orders": False, "can_modify_orders": False,
        "broker_access": False, "can_deploy_or_configure": False,
        "can_self_approve": False}
    assert set(sen["roles"]) == {
        "risk_monitor", "position_watcher", "compliance_monitor",
        "market_watcher", "feed_health", "safety_watchdog",
        "incident_reporter", "escalation_monitor"}
    assert all(r["label_es"] for r in sen["roles"].values())
    assert sen["escalation"]["level"] == "NONE"


def test_stale_feed_and_volatility_escalate():
    st = status()
    st["connectivity"]["feed"]["price_age_seconds"] = 5000
    out = run({"status": st, "market": {"move_15m_points": 150}})
    roles = out["sentinel"]["roles"]
    assert roles["feed_health"]["status"] == "UNSAFE-STATE"
    assert roles["market_watcher"]["status"] == "NEAR-VIOLATION"
    assert out["sentinel"]["escalation"]["level"] == "CRITICAL"
    feed_rec = [r for r in out["records"]
                if r["role"] == "feed_health"][0]
    assert feed_rec["evidence_label"] == "DELAYED"
    assert feed_rec["trade_permission"] is False


def test_stacking_and_unrealized_beyond_cap():
    st = status()
    st["paper"]["position"] = {"side": "LONG", "qty": 2,
                               "unrealized_pnl": -500.0}
    out = run({"status": st})
    assert out["sentinel"]["roles"]["position_watcher"]["status"] \
        == "VIOLATION"
    assert out["sentinel"]["roles"]["risk_monitor"]["status"] \
        == "VIOLATION"


def test_broker_connected_and_permission_flag_are_critical():
    st = status(connection={"status": "CONNECTED"}, trade_permission=True)
    out = run({"status": st})
    assert out["sentinel"]["roles"]["safety_watchdog"]["status"] \
        == "VIOLATION"
    assert out["sentinel"]["escalation"]["level"] == "CRITICAL"


def test_evening_execution_in_window_not_flagged():
    row = {"seq": 1, "ts": "2026-12-21T01:00:00+00:00",  # 8 PM ET
           "signal_id": "s1", "kind": "EXECUTION",
           "entry": {"action": "EXECUTED", "sl_ticks": 100,
                     "tp_ticks": 200,
                     "resulting_position": {"qty": 1},
                     "bridge": {"strategy_id": "STRATEGY_B",
                                "risk_decision": {"planned_risk":
                                                  {"total": 55.0}}}}}
    out = run({"status": status(), "journal": [row]})
    assert not [r for r in out["records"]
                if "entry windows" in r["watched_condition"]]
