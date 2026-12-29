"""TV signal -> paper execution wiring tests (Dec 28, 2026). Fake bridge."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tv_signal_execution import build_tv_signal_record, execute_tv_signal
from tv_paper_execution import handle_tv_paper_webhook

ENV = {"TV_PAPER_WEBHOOK_SECRET": "s3cret-test",
       "TV_PAPER_EXECUTION_ARMED": "true"}
BRIDGE = {"paper": {"position": {"qty": 0}},
          "risk": {"daily_pnl": 97.5, "automation_paused": False,
                   "kill_switch": False}}

def ev(**kw):
    e = {"secret": "s3cret-test", "action": "BUY", "symbol": "MNQ1!",
         "qty": 1, "event_id": "evt-28", "entry": 28200.0,
         "stop": 28150.0, "tp1": 28250.0, "ts": 1798460000}
    e.update(kw); return e

class FakeBridge:
    def __init__(self, status="EXECUTED"):
        self.status, self.records = status, []
    def execute_record(self, record):
        self.records.append(record)
        return {"status": self.status, "reason": None}

def qualified(**kw):
    code, p = handle_tv_paper_webhook(ev(**kw), ENV, BRIDGE,
                                      now_ts=1798460060)
    assert code == 200 and p["decision"] == "QUALIFIED_PAPER", p
    return p

def test_record_levels_and_provenance():
    r = build_tv_signal_record(ev(), qualified())
    assert r["strategy_id"] == "STRATEGY_B" and r["environment"] == "PAPER"
    assert r["classification"]["classification"] == "LONG"
    assert r["classification"]["qualification_status"] == "qualified"
    assert r["risk"]["proposed_entry"] == 28200.0
    assert r["risk"]["structural_stop"] == 28150.0
    assert r["market_state"]["target_price"] == 28250.0
    assert r["data_source"] == "signal_only_no_price_ingestion"
    assert r["risk"]["quantity"] is None  # bridge sets qty 1, never Pine

def test_signal_id_deterministic_dedup():
    a = build_tv_signal_record(ev(), qualified())
    b = build_tv_signal_record(ev(), qualified())
    assert a["signal_id"] == b["signal_id"]

def test_qualified_executes_paper():
    fb = FakeBridge()
    out = execute_tv_signal(fb, ev(), qualified())
    assert out["executed"] is True and out["execution"] == "PAPER_EXECUTED"
    assert out["can_place_orders"] is False and len(fb.records) == 1

def test_bridge_rejection_reported_not_executed():
    fb = FakeBridge(status="REJECTED")
    out = execute_tv_signal(fb, ev(), qualified())
    assert out["executed"] is False

def test_close_alert_only_no_execution():
    fb = FakeBridge()
    code, p = handle_tv_paper_webhook(ev(action="CLOSE"), ENV, BRIDGE,
                                      now_ts=1798460060)
    out = execute_tv_signal(fb, ev(action="CLOSE"), p)
    assert out["executed"] is False
    assert out["execution"] == "NOT_EXECUTED_CLOSE_ALERT_ONLY"
    assert fb.records == []

def test_not_armed_never_reaches_bridge():
    code, p = handle_tv_paper_webhook(
        ev(), {"TV_PAPER_WEBHOOK_SECRET": "s3cret-test"}, BRIDGE,
        now_ts=1798460060)
    assert p["reason"] == "TV_PAPER_EXECUTION_NOT_ARMED"
    fb = FakeBridge()
    assert execute_tv_signal(fb, ev(), p)["executed"] is False
    assert fb.records == []

def test_stale_and_risk_cap_refused_before_bridge():
    for kw, reason in [(dict(ts=1798450000), "STALE_EVENT"),
                       (dict(stop=28000.0), "RISK_CAP_369_EXCEEDED")]:
        code, p = handle_tv_paper_webhook(ev(**kw), ENV, BRIDGE,
                                          now_ts=1798460060)
        assert p["reason"] == reason, p
