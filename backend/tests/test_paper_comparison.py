import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from paper_comparison import compare_trade, guard_sim101, signal_alert

D = {"signal_id": "s1", "direction": "LONG", "entry": 28000.0, "stop": 27950.0,
     "tp1": 28050.0, "tp2": None, "exit": 28050.0, "pnl": 96.0}
S = dict(D, account="Sim101", entry=28000.25, pnl=95.5)
# Complete journal row (TP2 recorded) and an exact Sim101 mirror.
D2 = dict(D, tp2=28100.0)
S2 = dict(D2, account="Sim101")
# Founder-observed TradingView reference leg (exact).
TV = {"entry": 28000.0, "exit": 28050.0, "source": "founder_eyes",
      "observed_at_et": "2026-12-28T10:00:00-05:00"}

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

def test_exact_reconciliation_is_match():
    r = compare_trade(D2, S2, TV)
    assert r["status"] == "MATCH" and r["flags"] == []
    assert r["entry_diff_ticks"] == 0.0 and r["exit_diff_ticks"] == 0.0
    assert r["stop_diff_ticks"] == 0.0 and r["tp1_diff_ticks"] == 0.0
    assert r["tp2_diff_ticks"] == 0.0 and r["pnl_diff"] == 0.0

def test_no_tv_leg_is_review_not_manufactured_match():
    # Dec 28: dashboard+Sim101 exact but no TradingView leg must not
    # read as a three-way MATCH.
    r = compare_trade(D2, S2)
    assert "TV_REFERENCE_MISSING" in r["flags"] and r["status"] == "REVIEW"

def test_tv_missing_exit_is_review():
    r = compare_trade(D2, S2, {"entry": 28000.0, "source": "founder_eyes"})
    assert "TV_EXIT_MISSING" in r["flags"] and r["status"] == "REVIEW"

def test_four_tick_entry_diff_is_review_not_match():
    # Regression: 28001.00 vs journal 28000.00 = 4 ticks (1.00 pt).
    # Previously entry_diff_ticks was computed but never flagged, so a
    # complete row returned MATCH despite the excessive fill diff.
    r = compare_trade(D2, dict(S2, entry=28001.0, pnl=94.0), TV)
    assert r["entry_diff_ticks"] == 4.0
    assert "ENTRY_DIFF_EXCESSIVE" in r["flags"]
    assert "PNL_DIFF_EXCESSIVE" in r["flags"]
    assert r["status"] == "REVIEW"

def test_four_tick_exit_diff_is_review_not_match():
    r = compare_trade(D2, dict(S2, exit=28049.0, pnl=94.0), TV)
    assert r["exit_diff_ticks"] == -4.0
    assert "EXIT_DIFF_EXCESSIVE" in r["flags"] and r["status"] == "REVIEW"

def test_one_tick_fill_slippage_still_matches():
    r = compare_trade(D2, dict(S2, entry=28000.25, exit=28049.75, pnl=95.0), TV)
    assert r["entry_diff_ticks"] == 1.0 and r["exit_diff_ticks"] == -1.0
    assert r["pnl_diff"] == -1.0
    assert r["status"] == "MATCH" and r["flags"] == []

def test_two_tick_entry_diff_is_review():
    r = compare_trade(D2, dict(S2, entry=28000.5, pnl=95.0), TV)
    assert r["entry_diff_ticks"] == 2.0
    assert "ENTRY_DIFF_EXCESSIVE" in r["flags"] and r["status"] == "REVIEW"

def test_missing_sim101_entry_fill_is_review():
    r = compare_trade(D2, dict(S2, entry=None), TV)
    assert r["entry_diff_ticks"] is None
    assert "SIM101_ENTRY_MISSING" in r["flags"] and r["status"] == "REVIEW"

def test_missing_sim101_exit_and_pnl_is_review():
    r = compare_trade(D2, dict(S2, exit=None, pnl=None), TV)
    assert "SIM101_EXIT_MISSING" in r["flags"]
    assert "SIM101_PNL_MISSING" in r["flags"] and r["status"] == "REVIEW"

def test_stop_mismatch_is_review():
    r = compare_trade(D2, dict(S2, stop=27949.75), TV)
    assert "STOP_MISMATCH" in r["flags"] and r["status"] == "REVIEW"

def test_tp1_mismatch_is_review():
    r = compare_trade(D2, dict(S2, tp1=28050.25), TV)
    assert "TP1_MISMATCH" in r["flags"] and r["status"] == "REVIEW"

def test_tp2_mismatch_is_review():
    r = compare_trade(D2, dict(S2, tp2=28100.25), TV)
    assert "TP2_MISMATCH" in r["flags"] and r["status"] == "REVIEW"

def test_dashboard_missing_exit_is_review():
    r = compare_trade(dict(D2, exit=None), S2, TV)
    assert "DASHBOARD_EXIT_MISSING" in r["flags"] and r["status"] == "REVIEW"

def test_tv_four_tick_reference_diff_is_review():
    r = compare_trade(D2, S2, {"entry": 28001.0, "exit": 28050.0,
                               "source": "founder_eyes"})
    assert r["tv_entry_diff_ticks"] == 4.0
    assert "TV_ENTRY_DIFF_EXCESSIVE" in r["flags"] and r["status"] == "REVIEW"

def test_direction_mismatch_is_review():
    r = compare_trade(D2, dict(S2, direction="SHORT"), TV)
    assert "DIRECTION_MISMATCH" in r["flags"] and r["status"] == "REVIEW"

def test_direction_missing_is_review():
    s = dict(S2); del s["direction"]
    r = compare_trade(D2, s, TV)
    assert "SIM101_DIRECTION_MISSING" in r["flags"] and r["status"] == "REVIEW"

def test_pnl_diff_excessive_alone_is_review():
    r = compare_trade(D2, dict(S2, pnl=91.0), TV)
    assert r["pnl_diff"] == -5.0
    assert "PNL_DIFF_EXCESSIVE" in r["flags"] and r["status"] == "REVIEW"

def test_qty_and_exit_reason_mismatch_is_review():
    d = dict(D2, qty=1, exit_reason="TAKE_PROFIT")
    s = dict(S2, qty=2, exit_reason="STOP_LOSS")
    r = compare_trade(d, s, TV)
    assert "QTY_MISMATCH" in r["flags"] and "EXIT_REASON_MISMATCH" in r["flags"]
    assert r["status"] == "REVIEW"

def test_extended_fields_exact_still_matches():
    ext = {"qty": 1, "exit_reason": "TAKE_PROFIT", "fees": 4.0,
           "entry_time": "2026-12-28T15:00:00+00:00",
           "exit_time": "2026-12-28T15:30:00+00:00"}
    r = compare_trade(dict(D2, **ext), dict(S2, **ext), TV)
    assert r["status"] == "MATCH" and r["flags"] == []
    assert r["entry_time_diff_seconds"] == 0.0 and r["fees_diff"] == 0.0

def test_timestamp_diff_excessive_is_review():
    d = dict(D2, entry_time="2026-12-28T15:00:00+00:00")
    s = dict(S2, entry_time="2026-12-28T15:20:00+00:00")
    r = compare_trade(d, s, TV)
    assert r["entry_time_diff_seconds"] == 1200.0
    assert "ENTRY_TIME_DIFF_EXCESSIVE" in r["flags"] and r["status"] == "REVIEW"

def test_fees_one_sided_is_review():
    r = compare_trade(D2, dict(S2, fees=4.0), TV)
    assert "DASHBOARD_FEES_MISSING" in r["flags"] and r["status"] == "REVIEW"

if __name__ == "__main__":
    for n, f in sorted(globals().items()):
        if n.startswith("test_"):
            f(); print("PASS", n)
