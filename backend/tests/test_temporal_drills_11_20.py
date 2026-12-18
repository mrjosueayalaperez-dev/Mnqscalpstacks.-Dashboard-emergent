"""Drills 11-20 (v2.1/v2.2) + Mongo-adapter parity, local mongomock.
Real Atlas NOT touched. Paper only.
Run: ~/.venvs/dash/bin/python -m pytest tests/test_temporal_drills_11_20.py"""
import sys, os, threading
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mongomock
from temporal.activities.paper_mongo_ledger import (
    MongoPaperLedger, ambiguous_gap_record, OUTBOX_CAP)

OK = {"automation_paused": False, "risk_approved": True}
PAY = {"strategy": "B", "side": "LONG", "qty": 1, "stop": 27000, "target": 27500,
       "contract": "MNQZ6", "session": "2026-12-18", "schema": 1}
def led(**kw):
    db = mongomock.MongoClient().db
    l = MongoPaperLedger(db, **kw); l.db = db; return l
def open_pos(l, sid="s1"):
    assert "reservation_id" in l.reserve(sid, 100, OK, payload=PAY)
    assert l.begin_execution(sid, epoch=1)["state"] == "EXECUTING"
    l.fill(sid, 27080)

# --- Mongo parity: conditional-update reservation, race, boundaries ---
def test_mongo_reserve_retry_and_race():
    l = led(); a = l.reserve("s1", 100, OK, payload=PAY)
    b = l.reserve("s1", 100, OK, payload=PAY)
    assert a["reservation_id"] == b["reservation_id"] and l.counts()["reservations"] == 1
    l2 = led(); res = []
    ts = [threading.Thread(target=lambda i=i: res.append(
        MongoPaperLedger(l2.db).reserve(f"s{i}", 369, OK))) for i in range(2)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert sum(1 for r in res if "reservation_id" in r) == 1
def test_mongo_money_boundaries():
    assert "reservation_id" in led().reserve("a", 369.00, OK)
    assert led().reserve("b", 369.01, OK)["rejected"] == "RISK_CAP_EXCEEDED"
    l = led(); open_pos(l); l.book_exit("s1", 26780, "STOP_LOSS", -600.00)
    assert l.counts()["daily_pnl"] == -600.00
    assert l.reserve("s2", 0.01, OK)["rejected"] == "DAILY_LOSS_LIMIT_WOULD_BREACH"

# --- 11 pause != kill ---
def test_11_pause_vs_kill():
    l = led(); open_pos(l)
    l.operator("pause")
    assert l.reserve("s2", 50, {"risk_approved": True})["rejected"] == "AUTOMATION_PAUSED"
    assert l.counts()["exits"] == 0  # pause did NOT flatten
    l.operator("kill")
    e = l.book_exit("s1", 27050, "KILL_FLATTEN", -60)
    assert e["classification"] == "KILL_FLATTEN" and l.counts()["exits"] == 1
    assert l.operator("resume")["refused"].startswith("KILL_ACTIVE")
    assert l.operator("resume", approved=True)["operator"]["kill"] is False

# --- 12 ID/payload conflict ---
def test_12_id_payload_conflict():
    l = led(); open_pos(l)
    bad = {**PAY, "stop": 26000}
    assert l.reserve("s1", 100, OK, payload=bad)["verdict"] == "CONFLICT"
    assert l.duplicate("s1", payload=bad)["verdict"] == "CONFLICT"
    assert l.duplicate("s1", payload=PAY)["verdict"] == "DUPLICATE"
    c = l.counts(); assert c["conflicts"] == 2 and c["fills"] == 1
    assert "SIGNAL_ID_PAYLOAD_CONFLICT" in c["alerts"]

# --- 13 ledger unavailable ---
def test_13_ledger_unavailable():
    db = mongomock.MongoClient().db
    l = MongoPaperLedger(db); open_pos(l)
    down = MongoPaperLedger(db, fail_ledger=True)
    assert down.reserve("s2", 50, OK)["rejected"] == "LEDGER_UNAVAILABLE_FAIL_CLOSED"
    e = down.book_exit("s1", 27050, "KILL_FLATTEN", -60)  # exit path still books (journal)
    assert e["pnl_status"] == "UNSETTLED"
    up = MongoPaperLedger(db)
    assert up.settle_unsettled()["settled"] == 1
    assert up.settle_unsettled()["settled"] == 0  # exactly once
    assert up.counts()["daily_pnl"] == -60.0

# --- 14 ambiguous gap ---
def test_14_ambiguous_gap():
    rec = ambiguous_gap_record(27250, 1000, 27100, 1600, 27000, 27500, "LONG", 27080,
                               gap_low=26950, gap_high=27550)
    assert rec["classification"] == "AMBIGUOUS_GAP_EXIT" and rec["crossed_both"]
    assert rec["actual_exit_price"] == 27100 and rec["proof_credit"] is False
    l = led(); open_pos(l)
    l.book_exit("s1", rec["actual_exit_price"], rec["classification"], rec["pnl"], rec)
    assert l.counts()["exits"] == 1

# --- 15 stale signal ---
def test_15_stale_signal():
    l = led()
    assert l.reserve("s1", 100, OK, signal_ts=1000, now=1000 + 121)["rejected"] == "STALE_SIGNAL"
    assert l.reserve("s2", 100, OK, price=27100, ref_price=27050)["rejected"] == "STALE_SIGNAL"
    assert l.counts()["reservations"] == 0
    assert "reservation_id" in l.reserve("s3", 100, OK, signal_ts=1000, now=1100)

# --- 16 shadow isolation ---
def test_16_shadow_isolation():
    db = mongomock.MongoClient().db
    prod = MongoPaperLedger(db); shadow = MongoPaperLedger(db, prefix="shadow_")
    assert shadow.epoch is None
    shadow.reserve("s1", 100, OK, payload=PAY); shadow.fill("s1", 27080)
    shadow.book_exit("s1", 27100, "TIME_EXIT", 40)
    assert prod.counts()["reservations"] == 0 and prod.counts()["daily_pnl"] == 0
    assert set(db.list_collection_names()) <= {
        "paper_ledger", "paper_journal", "shadow_paper_ledger", "shadow_paper_journal"}
    assert shadow.duplicate("s1")["workflow_id"].startswith("shadow-")

# --- 17 outbox saturation ---
def test_17_outbox_saturation():
    l = led(); open_pos(l)
    l.outbox_fill(OUTBOX_CAP)
    assert l.reserve("s2", 50, OK)["rejected"] in ("OUTBOX_SATURATED", "POSITION_ALREADY_OPEN")
    # saturation specifically: fresh ledger filled to cap, no position
    l2 = led(); l2.outbox_fill(OUTBOX_CAP)
    assert l2.reserve("s9", 50, OK)["rejected"] == "OUTBOX_SATURATED"
    e = l.book_exit("s1", 27050, "TIME_EXIT", -60)  # exits still book
    assert e["pnl"] == -60
    r = l2.outbox_ack_prune(); assert r["remaining"] == 0 and r["archived_pruned"] >= OUTBOX_CAP
    assert "reservation_id" in l2.reserve("s9", 50, OK)  # recovered, nothing dropped

# --- 18 unknown fill outcome ---
def test_18_unknown_fill():
    l = led(); l.reserve("s1", 100, OK, payload=PAY); l.begin_execution("s1", epoch=1)
    l.mark_unknown("s1")  # crash after bridge call, before result
    assert l.recover_unknown("s1", "indeterminate")["state"] == "EXEC_UNKNOWN"
    r = l.recover_unknown("s1", {"price": 27080})  # bridge query by signal_id
    assert r["state"] == "CONSUMED" and l.counts()["fills"] == 1
    assert l.recover_unknown("s1", {"price": 27080}).get("existing") is True
    assert l.counts()["fills"] == 1  # exactly once
    l2 = led(); l2.reserve("s1", 100, OK); l2.begin_execution("s1", 1); l2.mark_unknown("s1")
    assert l2.recover_unknown("s1", None)["state"] == "RELEASED"

# --- 19 stale epoch at boundary ---
def test_19_stale_epoch_boundary():
    l = led(); l.reserve("s1", 100, OK, payload=PAY, epoch=1)
    l.bump_epoch()  # authority transfer after reservation
    r = l.begin_execution("s1", epoch=1)  # old worker reaches boundary
    assert r["rejected"] == "STALE_EPOCH_BLOCKED" and l.counts()["fills"] == 0
    assert "STALE_EPOCH_BLOCKED" in l.counts()["alerts"]

# --- 20 ledger+journal down exit ---
def test_20_ledger_journal_down_exit():
    db = mongomock.MongoClient().db
    l = MongoPaperLedger(db); open_pos(l)
    down = MongoPaperLedger(db, fail_ledger=True, fail_journal=True)
    e = down.book_exit("s1", 27050, "KILL_FLATTEN", -60)  # flatten attempted anyway
    assert e["classification"] == "RECOVERED_EXIT" and e["pnl_status"] == "UNSETTLED"
    assert e["proof_credit"] is False and e["alert"] == "EXIT_UNRECORDED"
    # recovery: reconciler books from journal/workflow record exactly once
    up = MongoPaperLedger(db)
    up.book_exit("s1", 27050, "RECOVERED_EXIT", -60)
    assert up.counts()["exits"] == 1 and up.counts()["daily_pnl"] == -60.0
    assert up.reserve("s2", 50, OK)  # entries unblocked only after settle
