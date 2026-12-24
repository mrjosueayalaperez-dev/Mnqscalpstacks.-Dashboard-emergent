import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from paper_comparison import compare_trade, guard_sim101, signal_alert

D = {"signal_id": "s1", "direction": "LONG", "entry": 28000.0, "stop": 27950.0,
     "tp1": 28050.0, "tp2": None, "exit": 28050.0, "pnl": 96.0}
S = dict(D, account="Sim101", entry=28000.25, pnl=95.5)

def test_wrong_account_refused():
    assert guard_sim101("Live123")["ok"] is False
    assert compare_trade(D, dict(S, account="Live123"))["status"] == "REFUSED"

def test_match_with_tp2_flag():
    r = compare_trade(D, S)
    assert r["entry_diff_ticks"] == 1.0 and r["pnl_diff"] == -0.5
    assert "TP2_NOT_RECORDED" in r["flags"] and r["can_place_orders"] is False

def test_missing_sim101_and_tv_label():
    r = compare_trade(D, None, {"entry": 28001.0, "source": "founder_eyes"})
    assert "SIM101_FILL_MISSING" in r["flags"] and r["tv_entry_diff_ticks"] == 4.0

def test_alert_en_es():
    a = signal_alert(D, "EXECUTED")
    assert "PAPER EXECUTED" in a["en"] and "entrada" in a["es"]

if __name__ == "__main__":
    for n, f in sorted(globals().items()):
        if n.startswith("test_"):
            f(); print("PASS", n)
