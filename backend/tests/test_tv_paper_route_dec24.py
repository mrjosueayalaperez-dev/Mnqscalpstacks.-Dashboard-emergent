"""TV Paper route wiring tests (Dec 24, 2026). Pure helpers only."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tv_paper_execution import handle_tv_paper_webhook, tv_paper_status

BRIDGE = {"paper": {"position": {"qty": 0}},
          "risk": {"daily_pnl": 97.5, "automation_paused": True,
                   "kill_switch": False}}
ENV_OFF = {"TV_PAPER_WEBHOOK_SECRET": "s3cret-test"}
ENV_ON = dict(ENV_OFF, TV_PAPER_EXECUTION_ARMED="true")

def ev(**kw):
    e = {"secret": "s3cret-test", "action": "BUY", "symbol": "MNQ1!",
         "qty": 1, "event_id": "evt-1", "entry": 28200.0,
         "stop": 28150.0, "tp1": 28250.0, "ts": time.time()}
    e.update(kw); return e

def test_status_default_off_honest():
    s = tv_paper_status({}, BRIDGE)
    assert s["armed"] is False and s["secret_configured"] is False
    assert s["discord_configured"] is False
    assert s["tv_inbound_api"] is False
    assert s["tv_paper_mirror"] == "manual_tap_from_phone_alert"
    assert s["can_place_orders"] is False and s["canPlaceOrders"] is False
    assert s["bridge"]["flat"] is True and s["bridge"]["daily_pnl"] == 97.5
    assert s["limits"] == {"symbol": "MNQ", "qty": 1,
                           "max_risk_usd": 369.0, "daily_max_loss_usd": -600.0}

def test_webhook_secret_unconfigured_fail_closed():
    code, p = handle_tv_paper_webhook(ev(), {}, BRIDGE)
    assert code == 401 and p["can_place_orders"] is False

def test_webhook_secret_wrong_fail_closed_no_echo():
    code, p = handle_tv_paper_webhook(ev(secret="wrong"), ENV_ON, BRIDGE)
    assert code == 401 and "s3cret" not in str(p) and "wrong" not in str(p)

def test_webhook_not_armed_default_off():
    code, p = handle_tv_paper_webhook(ev(), ENV_OFF, BRIDGE)
    assert code == 200 and p["reason"] == "TV_PAPER_EXECUTION_NOT_ARMED"
    assert p["executed"] is False

def test_webhook_qualified_alert_not_executed():
    code, p = handle_tv_paper_webhook(ev(), ENV_ON, BRIDGE)
    assert code == 200 and p["decision"] == "QUALIFIED_PAPER"
    assert p["executed"] is False
    assert p["execution"] == "NOT_EXECUTED_GATE_DECISION_ONLY"
    assert "manual" in p["phone_alert"]["en"].lower()
    assert "DISCORD_WEBHOOK_URL" in p["phone_alert"]["discord_note"]
    assert p["can_place_orders"] is False

def test_webhook_duplicate_refused():
    code, p = handle_tv_paper_webhook(ev(), ENV_ON, BRIDGE,
                                      seen_ids=frozenset({"evt-1"}))
    assert p["reason"] == "DUPLICATE_EVENT"

def test_webhook_risk_cap_369():
    code, p = handle_tv_paper_webhook(ev(stop=28000.0), ENV_ON, BRIDGE)
    assert p["reason"] == "RISK_CAP_369_EXCEEDED"

def test_webhook_daily_stop_600():
    b = {"paper": {"position": {"qty": 0}}, "risk": {"daily_pnl": -600.0}}
    code, p = handle_tv_paper_webhook(ev(), ENV_ON, b)
    assert p["reason"] == "DAILY_MAX_LOSS_REACHED"

def test_webhook_position_open_refused():
    b = {"paper": {"position": {"qty": 1}}, "risk": {"daily_pnl": 0.0}}
    code, p = handle_tv_paper_webhook(ev(), ENV_ON, b)
    assert p["reason"] == "POSITION_ALREADY_OPEN"
