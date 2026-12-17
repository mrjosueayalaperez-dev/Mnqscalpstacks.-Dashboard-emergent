"""Daily P&L counter reset (Dec 17, 2026, paper only).

Live: exits summed +$438.50 but status showed +$278.50 (last exit
only) — daily_pnl reset to 0 at 12:47 ET while LONG open, during
Temporal deploy restarts. Cause: bridge construction wipes operator
state to pristine, then _rehydrate read daily_pnl from ONLY the last
journal row; trailing rows without the field (price deviation, tape
re-anchor, approval expiry...) erased the day. Fix: rehydrate from
latest row carrying numeric daily_pnl; _journal stamps every row.
"""
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")
os.environ.setdefault(
    "MQ_COMMAND_TREE",
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))))

import paper_bridge as pb  # noqa: E402


def test_restart_keeps_daily_pnl_past_legacy_trailing_row(tmp_path):
    db = str(tmp_path / "bridge.db")
    bridge = pb.PaperBridge(db_path=db)
    bridge.server._operator_state["daily_pnl"] = 46.0
    bridge._journal("REJECTION", {"ts": "2026-12-17T17:22:00+00:00",
                                  "action": "REJECTED", "daily_pnl": 46.0})
    bridge.close()
    # Legacy trailing row with NO daily_pnl, as written pre-fix.
    con = sqlite3.connect(db)
    con.execute(
        "INSERT INTO bridge_journal (ts, signal_id, kind, entry)"
        " VALUES (?, NULL, 'PRICE_DEVIATION_REJECTED', ?)",
        ("2026-12-17T17:47:00+00:00",
         json.dumps({"action": "PRICE_DEVIATION_REJECTED"})))
    con.commit(); con.close()

    bridge2 = pb.PaperBridge(db_path=db)
    try:
        assert bridge2.server._operator_state["daily_pnl"] == 46.0
        assert bridge2.status()["risk"]["daily_pnl"] == 46.0
    finally:
        bridge2.close()


def test_every_journal_row_carries_daily_pnl(tmp_path):
    bridge = pb.PaperBridge(db_path=str(tmp_path / "bridge.db"))
    try:
        bridge.server._operator_state["daily_pnl"] = -50.0
        entry = bridge._journal("TAPE_REANCHORED",
                                {"action": "TAPE_REANCHORED"})
        assert entry["daily_pnl"] == -50.0
        assert bridge.journal_entries()[-1]["daily_pnl"] == -50.0
    finally:
        bridge.close()
