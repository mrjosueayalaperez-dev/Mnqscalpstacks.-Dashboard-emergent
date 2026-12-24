import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dual_ticket_paper import evaluate, status, max_stop_points

ES_OK = {"symbol": "ES", "action": "LONG", "entry": 7400.0, "stop": 7394.0,
         "tp1": 7412.0, "signal_id": "es1"}  # 6pt * $50 = $300
MNQ_OK = {"symbol": "MNQ", "action": "SHORT", "entry": 28000.0,
          "stop": 28050.0, "signal_id": "m1"}  # 50pt * $2 = $100
KW = dict(armed=True, feed_delay_seconds=60)

def test_default_off():
    assert evaluate(ES_OK, feed_delay_seconds=60)["reason"] == "NOT_ARMED_DEFAULT_OFF"

def test_es_qualifies_same_dollars():
    d = evaluate(ES_OK, **KW)
    assert d["allowed"] and d["planned_risk_usd"] == 300.0
    assert d["symbol"] == "ES" and d["can_place_orders"] is False

def test_es_wide_stop_refused_738_cap():
    ev = dict(ES_OK, stop=7390.0)  # 10pt = $500 > $369
    d = evaluate(ev, **KW)
    assert not d["allowed"] and d["reason"] == "RISK_CAP_369_EXCEEDED"
    assert d["max_stop_points"] == 7.38 and max_stop_points("ES") == 7.38

def test_mes_never_substituted_only_explicit():
    ev = dict(ES_OK, stop=7390.0)
    assert not evaluate(ev, **KW)["allowed"]  # ES stays ES, refused
    mes = dict(ev, symbol="MES")  # 10pt * $5 = $50
    d = evaluate(mes, **KW)
    assert d["allowed"] and d["instrument_label"] == "MES"

def test_mnq_still_works():
    d = evaluate(MNQ_OK, **KW)
    assert d["allowed"] and d["planned_risk_usd"] == 100.0

def test_shared_daily_cap_both_tickets():
    assert evaluate(ES_OK, shared_daily_pnl=-600.0, **KW)["reason"] == "SHARED_DAILY_MAX_LOSS_600"
    # -$350 already lost on MNQ; ES risk $300 would breach shared -$600
    assert evaluate(ES_OK, shared_daily_pnl=-350.0, **KW)["reason"] == "WOULD_BREACH_SHARED_DAILY_600"

def test_one_position_total():
    d = evaluate(ES_OK, open_positions=["MNQ"], **KW)
    assert d["reason"] == "POSITION_ALREADY_OPEN_ONE_TOTAL"

def test_stale_and_unknown_feed_refused_labeled():
    assert evaluate(ES_OK, armed=True, feed_delay_seconds=999)["reason"] == "FEED_STALE_DELAYED"
    assert evaluate(ES_OK, armed=True)["reason"] == "FEED_FRESHNESS_UNKNOWN"
    assert "NOT LIVE" in evaluate(ES_OK, **KW)["feed_label"]

def test_qty_and_wrong_side_and_duplicate():
    assert evaluate(dict(ES_OK, qty=2), **KW)["reason"] == "QTY_MUST_BE_1"
    assert evaluate(dict(ES_OK, stop=7405.0), **KW)["reason"] == "STOP_WRONG_SIDE"
    assert evaluate(ES_OK, seen_ids=frozenset({"es1"}), **KW)["reason"] == "DUPLICATE_SIGNAL"

def test_status_honest():
    s = status()
    assert s["armed"] is False and s["tickets"]["ES"]["max_stop_points_at_369"] == 7.38
    assert s["tickets"]["MNQ"]["point_value_usd"] == 2.0
