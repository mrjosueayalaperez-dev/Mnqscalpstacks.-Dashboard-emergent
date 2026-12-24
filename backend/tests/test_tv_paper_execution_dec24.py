import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tv_paper_execution import evaluate_tv_paper_event, phone_alert_payload, verify_secret

BASE = {"action": "BUY", "symbol": "MNQ1!", "qty": 1, "entry": 28100.0,
        "stop": 28050.0, "tp1": 28200.0, "event_id": "e1", "ts": 1000.0}
def ev(**kw):
    d = dict(BASE); d.update(kw); return d
def run(e, **kw):
    kw.setdefault("armed", True); kw.setdefault("daily_pnl", 0.0)
    kw.setdefault("open_qty", 0); kw.setdefault("now_ts", 1010.0)
    return evaluate_tv_paper_event(e, **kw)

def test_not_armed_default_off():
    assert run(ev(), armed=False)["reason"] == "TV_PAPER_EXECUTION_NOT_ARMED"
def test_qualified_long_risk_100():
    r = run(ev()); assert r["decision"] == "QUALIFIED_PAPER" and r["planned_risk_usd"] == 100.0
    assert r["can_place_orders"] is False and r["paper_only"] is True
def test_risk_cap_369():
    assert run(ev(stop=27900.0))["reason"] == "RISK_CAP_369_EXCEEDED"  # 200pt*$2=$400
def test_daily_max_loss():
    assert run(ev(), daily_pnl=-600.0)["reason"] == "DAILY_MAX_LOSS_REACHED"
def test_qty_and_symbol_and_position():
    assert run(ev(qty=2))["reason"] == "QTY_MUST_BE_1_MNQ"
    assert run(ev(symbol="ES1!"))["reason"] == "SYMBOL_NOT_MNQ"
    assert run(ev(), open_qty=1)["reason"] == "POSITION_ALREADY_OPEN"
def test_duplicate_and_stale():
    assert run(ev(), seen_ids=frozenset({"e1"}))["reason"] == "DUPLICATE_EVENT"
    assert run(ev(), now_ts=2000.0)["reason"] == "STALE_EVENT"
def test_short_levels_and_secret():
    assert run(ev(action="SELL", stop=28150.0, tp1=28000.0))["decision"] == "QUALIFIED_PAPER"
    assert verify_secret("x", "x") and not verify_secret("x", None) and not verify_secret(None, "x")
def test_phone_alert_en_es_discord_off():
    p = phone_alert_payload(run(ev()), discord_configured=False)
    assert "PAPER BUY" in p["en"] and "Replica manual" in p["es"]
    assert "DISCORD_WEBHOOK_URL" in p["discord_note"]
