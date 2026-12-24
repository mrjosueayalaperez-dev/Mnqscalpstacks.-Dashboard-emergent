"""Command Center Accuracy regression (founder Dec 24, 2026).

Zelator zip absent — equivalent tests written here, count stated
honestly. Fixture per-trade evening split labeled; totals are the
founder-verified journal cases. Own staged modules only.
"""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pnl_sessions import pnl_session_summary  # noqa: E402
from trade_markers import build_trade_markers  # noqa: E402


def exit_row(sig, ts_utc, pnl, reason="TAKE_PROFIT", **extra):
    entry = {"ts": ts_utc, "action": "EXIT_LONG", "exit_reason": reason,
             "exit_pnl": pnl, "fill_price": 28000.0, **extra}
    return {"seq": abs(hash(sig)) % 100000, "ts": ts_utc,
            "signal_id": sig, "kind": "EXIT", "entry": entry}


def fixture():
    rows = [exit_row("overnight-dec22", "2026-12-23T09:00:03+00:00",
                     -74.0, "TIME_EXIT",
                     time_exit={"session_date": "2026-12-22",
                                "deadline_et":
                                "2026-12-23T04:00:00-05:00"})]
    day = [("2026-12-23T14:33:00+00:00", -74.5),
           ("2026-12-23T14:41:00+00:00", 110.5),
           ("2026-12-23T15:20:00+00:00", -210.5),
           ("2026-12-23T17:44:00+00:00", 116.5),
           ("2026-12-23T18:16:00+00:00", 35.5),
           ("2026-12-23T20:30:00+00:00", 62.0)]
    rows += [exit_row(f"day-{i}", ts, pnl) for i, (ts, pnl)
             in enumerate(day)]
    eve = [("2026-12-24T00:30:00+00:00", 50.0),   # Dec 23 19:30 ET
           ("2026-12-24T02:30:00+00:00", 60.0),   # 21:30 ET
           ("2026-12-24T04:30:00+00:00", -22.5)]  # 23:30 ET
    rows += [exit_row(f"eve-{i}", ts, pnl) for i, (ts, pnl)
             in enumerate(eve)]
    rows.append(exit_row("flatten-dec24", "2026-12-24T09:00:09+00:00",
                         44.5, "TIME_EXIT",
                         time_exit={"session_date": "2026-12-23",
                                    "deadline_et":
                                    "2026-12-24T04:00:00-05:00"}))
    return rows


class AccuracyDec24(unittest.TestCase):
    def setUp(self):
        self.rows = fixture()
        self.d23 = pnl_session_summary(self.rows, date(2026, 12, 23),
                                       bridge_counter=97.5)
        self.d24 = pnl_session_summary(self.rows, date(2026, 12, 24),
                                       bridge_counter=97.5)

    def test_01_day_dec23(self):
        d = self.d23["day_session"]
        self.assertEqual((d["exits"], d["pnl"]), (6, 39.5))

    def test_02_overnight_dec23_24(self):
        o = self.d24["overnight_session"]
        self.assertEqual((o["exits"], o["pnl"]), (4, 132.0))

    def test_03_calendar_dec23(self):
        c = self.d23["calendar_day"]
        self.assertEqual((c["exits"], c["pnl"]), (10, 53.0))

    def test_04_calendar_dec24_through_flatten(self):
        c = self.d24["calendar_day"]
        self.assertEqual((c["exits"], c["pnl"]), (1, 44.5))

    def test_05_bridge_not_session_profit(self):
        b = self.d23["bridge_risk_counter"]
        self.assertEqual(b["value"], 97.5)
        self.assertFalse(b["is_session_profit"])

    def test_06_delayed_flatten_attribution(self):
        # 04:00:09 ET exit is overnight, not Dec 24 day session.
        self.assertEqual(self.d24["day_session"]["exits"], 0)

    def test_07_overnight_starting_full_session(self):
        o = self.d23["overnight_starting"]
        self.assertEqual((o["exits"], o["pnl"]), (4, 132.0))

    def test_08_win_rate(self):
        self.assertEqual(self.d23["day_session"]["win_rate"],
                         round(4 / 6, 4))

    def test_09_duplicates_counted_once(self):
        rows = self.rows + [self.rows[1]]
        s = pnl_session_summary(rows, date(2026, 12, 23))
        self.assertEqual(s["day_session"]["exits"], 6)

    def test_10_restart_recompute_identical(self):
        # Journal-derived: recomputing (simulated restart) is stable.
        again = pnl_session_summary(list(reversed(self.rows)),
                                    date(2026, 12, 23),
                                    bridge_counter=97.5)
        self.assertEqual(again["calendar_day"],
                         self.d23["calendar_day"])

    def test_11_late_exit_exception_attribution(self):
        rows = [exit_row("late", "2026-12-24T14:00:00+00:00", 10.0,
                         "LATE_EXIT_EXCEPTION",
                         late_exit_exception={
                             "session_date": "2026-12-23",
                             "deadline_et":
                             "2026-12-24T04:00:00-05:00"})]
        s = pnl_session_summary(rows, date(2026, 12, 24))
        self.assertEqual(s["overnight_session"]["pnl"], 10.0)

    def test_12_flatten_grace_without_block(self):
        rows = [exit_row("grace", "2026-12-24T09:12:00+00:00", 5.0,
                         "TIME_EXIT")]
        s = pnl_session_summary(rows, date(2026, 12, 24))
        self.assertEqual(s["overnight_session"]["exits"], 1)

    def test_13_session_reset_never_erases(self):
        rows = self.rows + [{"kind": "SESSION_RESET",
                             "entry": {"action": "SESSION_RESET"}}]
        s = pnl_session_summary(rows, date(2026, 12, 23))
        self.assertEqual(s["calendar_day"]["pnl"], 53.0)

    def test_14_marker_complete_tp2_not_invented(self):
        rows = [
            {"seq": 1, "signal_id": "s1", "kind": "EXECUTION",
             "entry": {"ts": "2026-12-23T14:00:00+00:00",
                       "action": "BUY", "fill_price": 27900.0,
                       "sl_price": 27850.0, "tp_price": 27950.0}},
            exit_row("s1", "2026-12-23T14:30:00+00:00", 100.0)]
        m = build_trade_markers(rows)["markers"][0]
        self.assertTrue(m["complete"])
        self.assertIsNone(m["tp2"])
        self.assertEqual(m["marker_id"], "journal:s1:1")

    def test_15_marker_tp2_only_when_recorded(self):
        rows = [{"seq": 2, "signal_id": "s2", "kind": "EXECUTION",
                 "entry": {"ts": "2026-12-23T14:00:00+00:00",
                           "action": "SELL", "fill_price": 27900.0,
                           "sl_price": 27950.0, "tp_price": 27850.0,
                           "tp2_price": 27800.0}}]
        m = build_trade_markers(rows)["markers"][0]
        self.assertEqual(m["tp2"], 27800.0)
        self.assertIn("UNMATCHED_NO_EXIT", m["flags"])

    def test_16_unmatched_exit_flagged(self):
        out = build_trade_markers(
            [exit_row("orphan", "2026-12-23T14:30:00+00:00", -20.0)])
        m = out["markers"][0]
        self.assertFalse(m["complete"])
        self.assertIn("UNMATCHED_NO_EXECUTION", m["flags"])
        self.assertFalse(out["can_place_orders"])


if __name__ == "__main__":
    unittest.main()
