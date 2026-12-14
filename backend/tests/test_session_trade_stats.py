"""Dec 14, 2026 panel disagreement: all-time total_pnl was labeled
Session/Daily (+$22.50/2 old trades) vs Execution Hub today-only $0/0.
_session_trade_stats is the single server source for session_* fields."""
import os, sys
from datetime import datetime, timezone
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
from server import _session_trade_stats

NOW = datetime(2026, 12, 14, 21, 1, tzinfo=timezone.utc)  # 4:01 PM ET

def test_old_trades_not_in_session():
    trades = [
        {"status": "closed", "pnl": 11.25, "exit_date": "2026-12-11T20:00:00+00:00"},
        {"status": "closed", "pnl": 11.25, "exit_date": "2026-12-10T20:00:00+00:00"},
    ]
    s = _session_trade_stats(trades, now=NOW)
    assert s["session_total_pnl"] == 0 and s["session_trades"] == 0
    assert s["session_date"] == "2026-12-14" and s["session_win_rate"] is None

def test_today_et_counts_evening_utc():
    trades = [{"status": "closed", "pnl": -5.0,
               "exit_date": datetime(2026, 12, 14, 20, 30, tzinfo=timezone.utc)}]
    s = _session_trade_stats(trades, now=NOW)
    assert s["session_total_pnl"] == -5.0 and s["session_closed_trades"] == 1

def test_bad_dates_ignored():
    s = _session_trade_stats([{"pnl": 9, "exit_date": "junk"}, {"pnl": 9}], now=NOW)
    assert s["session_trades"] == 0
