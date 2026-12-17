import sys, os
from datetime import datetime
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gamma_briefing import brief_email, chart_levels, recap_due

LV = {"status":"OK_DELAYED","source":"flashalpha_free_summary","spot":639.03,
 "as_of":"2026-12-17T00:20:09Z","net_gex_usd_per_1pct":-4074777111,
 "regime":"SHORT_GAMMA","call_wall":650,"put_wall":630,"gamma_flip":657.75,
 "expected_move":12.05,"nq_estimate":{"call_wall":27453.84,"put_wall":26609.1,"gamma_flip":27781.17},
 "data_honesty":"FlashAlpha delayed previous-session; context only."}

def test_morning_email_en_es_delayed_no_send():
    e=brief_email(LV,"morning")
    assert e["sent"] is False and e["send_requires_founder_approval"] and e["trade_permission"] is False
    assert "Delayed data" in e["body_en"] and "Datos retrasados" in e["body_es"]
    assert "27,453.84" in e["body_en"] and "no profit promise" in e["body_en"]

def test_evening_recap():
    e=brief_email(LV,"evening")
    assert "Evening Gamma Recap" in e["body_en"] and "Recap Gamma" in e["body_es"]
    assert recap_due(datetime(2026,12,17,16,5)) and not recap_due(datetime(2026,12,19,16,5))

def test_chart_levels_lines():
    c=chart_levels(LV, mnq_price=26990.5)
    ids=[l["id"] for l in c["lines"]]
    assert ids[:3]==["CALL_WALL","PUT_WALL","GAMMA_FLIP"] and "EXPECTED_MOVE_UP" in ids
    assert c["delayed"] and c["trade_permission"] is False

def test_no_data_never_fabricated():
    nd={"status":"NO_DATA","note":"sources down"}
    assert chart_levels(nd)["lines"]==[]
    assert "NO DATA" in brief_email(nd,"evening")["body_en"]
