"""Dec 23, 2026 P&L counter regression (founder directive).

Founder record for Dec 23: day session 6 trades 4W/2L +$39.50;
overnight -$74.00 (04:00 ET TIME_EXIT flatten); calendar -$34.50.
The per-trade split below is a labeled fixture that sums to the
founder-stated day total; only the totals are the record.
Run: python -m pytest backend/tests/test_pnl_sessions_dec23.py
(or plain unittest). Pure module — no bridge, no orders, paper only.
"""
import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pnl_sessions import classify_exit_et, pnl_session_summary  # noqa: E402
from datetime import datetime  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

ET = ZoneInfo("America/New_York")


def exit_row(ts_et, pnl, signal):
    return {"kind": "EXIT", "signal_id": signal,
            "entry": {"action": "EXIT_LONG", "exit_reason": "TAKE_PROFIT",
                      "ts": ts_et, "exit_pnl": pnl,
                      "bridge": {"signal_id": signal}}}


DEC23 = [
    # Overnight session started Dec 22 evening, flattened 04:00 ET Dec 23.
    exit_row("2026-12-23T04:00:00-05:00", -74.00, "overnight-1"),
    # Day session Dec 23: 4 wins / 2 losses = +$39.50 (fixture split).
    exit_row("2026-12-23T09:41:00-05:00", 24.00, "day-1"),
    exit_row("2026-12-23T10:17:00-05:00", 18.50, "day-2"),
    exit_row("2026-12-23T11:03:00-05:00", -11.00, "day-3"),
    exit_row("2026-12-23T13:26:00-05:00", 12.00, "day-4"),
    exit_row("2026-12-23T14:48:00-05:00", -12.00, "day-5"),
    exit_row("2026-12-23T15:30:00-05:00", 8.00, "day-6"),
]


class PnlSessionsDec23(unittest.TestCase):
    def test_dec23_reconciliation(self):
        s = pnl_session_summary(DEC23, date(2026, 12, 23))
        self.assertEqual(s["day_session"]["trades"], 6)
        self.assertEqual(s["day_session"]["wins"], 4)
        self.assertEqual(s["day_session"]["losses"], 2)
        self.assertEqual(s["day_session"]["pnl"], 39.50)
        self.assertEqual(s["overnight_session"]["trades"], 1)
        self.assertEqual(s["overnight_session"]["pnl"], -74.00)
        self.assertEqual(s["overnight_session"]["session_date"], "2026-12-22")
        self.assertEqual(s["calendar_day"]["trades"], 7)
        self.assertEqual(s["calendar_day"]["pnl"], -34.50)
        self.assertFalse(s["can_place_orders"])

    def test_duplicate_exit_never_double_counts(self):
        s = pnl_session_summary(DEC23 + [DEC23[1], DEC23[0]],
                                date(2026, 12, 23))
        self.assertEqual(s["day_session"]["pnl"], 39.50)
        self.assertEqual(s["calendar_day"]["pnl"], -34.50)

    def test_session_reset_row_does_not_erase_history(self):
        reset = {"kind": "SESSION_RESET",
                 "entry": {"action": "SESSION_RESET", "daily_pnl": 0.0,
                           "ts": "2026-12-23T16:00:00-05:00"}}
        s = pnl_session_summary(DEC23 + [reset], date(2026, 12, 23))
        self.assertEqual(s["calendar_day"]["pnl"], -34.50)

    def test_evening_exit_belongs_to_starting_session(self):
        rows = DEC23 + [exit_row("2026-12-23T21:15:00-05:00", 10.00, "ev-1")]
        s = pnl_session_summary(rows, date(2026, 12, 23))
        self.assertEqual(s["overnight_starting"]["pnl"], 10.00)
        self.assertEqual(s["day_session"]["pnl"], 39.50)
        self.assertEqual(s["calendar_day"]["pnl"], -24.50)
        nxt = pnl_session_summary(rows, date(2026, 12, 24))
        self.assertEqual(nxt["overnight_session"]["pnl"], 10.00)

    def test_boundaries(self):
        at = lambda h, m: classify_exit_et(  # noqa: E731
            datetime(2026, 12, 23, h, m, tzinfo=ET))
        self.assertEqual(at(4, 0)["bucket"], "overnight")   # flatten incl.
        self.assertEqual(at(4, 1)["bucket"], "day")
        self.assertEqual(at(15, 30)["late_day_exit"], False)
        self.assertEqual(at(16, 0)["late_day_exit"], True)
        self.assertEqual(at(18, 0)["bucket"], "overnight")

    def test_utc_stamps_convert_to_et(self):
        rows = [exit_row("2026-12-23T09:00:00+00:00", -74.00, "utc-1")]
        s = pnl_session_summary(rows, date(2026, 12, 23))
        self.assertEqual(s["overnight_session"]["pnl"], -74.00)


if __name__ == "__main__":
    unittest.main()
