import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gamma_context import gamma_levels, morning_brief, parse_occ
from datetime import datetime, timezone, timedelta

def payload():
    exp = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%y%m%d")
    def opt(cp, strike, oi, iv=0.25):
        return {"option": f"QQQ{exp}{cp}{int(strike*1000):08d}", "open_interest": oi,
                "iv": iv, "bid": 2.0, "ask": 2.2}
    return {"data": {"current_price": 600.0, "options": [
        opt("C", 610, 50000), opt("C", 620, 10000), opt("C", 600, 20000),
        opt("P", 590, 40000), opt("P", 580, 10000), opt("P", 600, 20000)]}}

def test_parse():
    p = parse_occ("QQQ261219C00610000")
    assert p["is_call"] and p["strike"] == 610.0

def test_levels():
    lv = gamma_levels(payload(), scale_to_nq=44.0)
    assert lv["status"] == "OK_DELAYED" and lv["supporting_only"]
    assert lv["trade_permission"] is False
    assert lv["call_wall"] in (600.0, 610.0) and lv["put_wall"] in (590.0, 600.0)
    assert lv["nq_estimate"]["call_wall"] == lv["call_wall"] * 44.0
    assert lv["expected_move"] == 4.2

def test_no_data_never_fabricates():
    lv = gamma_levels({"data": {"current_price": None, "options": []}})
    assert lv["status"] == "NO_DATA" and "call_wall" not in lv
    assert "NO DATA" in morning_brief(lv)

def test_brief_labels_context_only():
    assert "never trade permission" in morning_brief(gamma_levels(payload()))
