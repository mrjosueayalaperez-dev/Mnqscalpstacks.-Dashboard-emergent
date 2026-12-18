"""Atomic risk-reservation ledger + idempotent paper store (v2 spec §3-§7).

PAPER ONLY, broker NOT_CONNECTED. SQLite is a LOCAL TEST ADAPTER ONLY (serialized BEGIN IMMEDIATE).
Production contract = MongoPaperLedger in paper_mongo_ledger.py
(conditional find_one_and_update on session doc version, v2.1 P0-3). Unique keys make at-least-once activities
effectively-once. No execution authority beyond simulated paper booking.
"""
from __future__ import annotations
import hashlib, json, sqlite3, threading, uuid

CAP, DAILY = 369.0, -600.0
_lock = threading.Lock()

def _db(path=":memory:"):
    c = sqlite3.connect(path, check_same_thread=False)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS reservations(reservation_id TEXT PRIMARY KEY, signal_id TEXT UNIQUE,
      planned_risk REAL, state TEXT, session_date TEXT);
    CREATE TABLE IF NOT EXISTS fills(signal_id TEXT PRIMARY KEY, price REAL, qty INT);
    CREATE TABLE IF NOT EXISTS exits(exit_key TEXT PRIMARY KEY, signal_id TEXT, price REAL,
      classification TEXT, pnl REAL, record TEXT);
    CREATE TABLE IF NOT EXISTS duplicates(submission_id TEXT PRIMARY KEY, signal_id TEXT,
      workflow_id TEXT, verdict TEXT);
    CREATE TABLE IF NOT EXISTS agent_reports(cycle_id TEXT, agent_id TEXT, envelope TEXT,
      envelope_hash TEXT, PRIMARY KEY(cycle_id, agent_id));
    CREATE TABLE IF NOT EXISTS ledger(id INT PRIMARY KEY CHECK(id=1), daily_pnl REAL);
    INSERT OR IGNORE INTO ledger VALUES(1, 0.0);
    """); return c

class PaperLedger:
    def __init__(self, path=":memory:"): self.c = _db(path)
    def reserve(self, signal_id, planned_risk, session_date, state):
        """Atomic: gate re-read + reservation write in one transaction (§4)."""
        with _lock:
            cur = self.c.cursor(); cur.execute("BEGIN IMMEDIATE")
            try:
                row = cur.execute("SELECT reservation_id,state FROM reservations WHERE signal_id=?", (signal_id,)).fetchone()
                if row: self.c.commit(); return {"reservation_id": row[0], "state": row[1], "existing": True}
                reason = None
                if state.get("broker_connected"): reason = "BROKER_CONNECTED_PAPER_ONLY_VIOLATION"
                elif state.get("kill_switch"): reason = "KILL_SWITCH"
                elif state.get("automation_paused", True): reason = "AUTOMATION_PAUSED"
                elif not state.get("risk_approved"): reason = "RISK_NOT_APPROVED"
                elif planned_risk > CAP: reason = "RISK_CAP_EXCEEDED"
                else:
                    pnl = cur.execute("SELECT daily_pnl FROM ledger WHERE id=1").fetchone()[0]
                    open_risk = cur.execute("SELECT COALESCE(SUM(planned_risk),0) FROM reservations WHERE state IN ('RESERVED','CONSUMED')").fetchone()[0]
                    slot = cur.execute("SELECT COUNT(*) FROM reservations WHERE state IN ('RESERVED','CONSUMED')").fetchone()[0]
                    if pnl - open_risk - planned_risk < DAILY: reason = "DAILY_LOSS_LIMIT_WOULD_BREACH"
                    elif slot: reason = "POSITION_ALREADY_OPEN"
                if reason: self.c.commit(); return {"rejected": reason}
                rid = f"risk-res-{signal_id}"
                cur.execute("INSERT INTO reservations VALUES(?,?,?,'RESERVED',?)", (rid, signal_id, planned_risk, session_date))
                self.c.commit(); return {"reservation_id": rid, "state": "RESERVED"}
            except Exception:
                self.c.rollback(); raise
    def fill(self, signal_id, price, qty=1):
        with _lock:
            cur = self.c.cursor(); cur.execute("BEGIN IMMEDIATE")
            row = cur.execute("SELECT price FROM fills WHERE signal_id=?", (signal_id,)).fetchone()
            if row: self.c.commit(); return {"price": row[0], "existing": True}
            cur.execute("INSERT INTO fills VALUES(?,?,?)", (signal_id, price, qty))
            cur.execute("UPDATE reservations SET state='CONSUMED' WHERE signal_id=?", (signal_id,))
            self.c.commit(); return {"price": price}
    def book_exit(self, signal_id, price, classification, pnl, record=None):
        """Key excludes reason: racing stop/target/time books once (§2)."""
        with _lock:
            cur = self.c.cursor(); cur.execute("BEGIN IMMEDIATE")
            key = f"paper-exit-{signal_id}"
            row = cur.execute("SELECT price,classification,pnl FROM exits WHERE exit_key=?", (key,)).fetchone()
            if row: self.c.commit(); return {"price": row[0], "classification": row[1], "pnl": row[2], "existing": True}
            cur.execute("INSERT INTO exits VALUES(?,?,?,?,?,?)", (key, signal_id, price, classification, pnl, json.dumps(record or {})))
            cur.execute("UPDATE ledger SET daily_pnl=daily_pnl+? WHERE id=1", (pnl,))
            cur.execute("UPDATE reservations SET state='SETTLED' WHERE signal_id=?", (signal_id,))
            self.c.commit(); return {"price": price, "classification": classification, "pnl": pnl}
    def duplicate(self, signal_id):
        sid = uuid.uuid4().hex
        with _lock:
            self.c.execute("INSERT INTO duplicates VALUES(?,?,?, 'DUPLICATE')", (sid, signal_id, f"paper-exec-{signal_id}")); self.c.commit()
        return {"submission_id": sid, "verdict": "DUPLICATE", "workflow_id": f"paper-exec-{signal_id}"}
    def agent_report(self, cycle_id, agent_id, envelope: dict):
        h = hashlib.sha256(json.dumps(envelope, sort_keys=True).encode()).hexdigest()
        with _lock:
            cur = self.c.cursor(); cur.execute("BEGIN IMMEDIATE")
            row = cur.execute("SELECT envelope_hash FROM agent_reports WHERE cycle_id=? AND agent_id=?", (cycle_id, agent_id)).fetchone()
            if row:
                self.c.commit()
                return {"status": "EXISTING" if row[0] == h else "CONFLICT", "envelope_hash": row[0]}
            cur.execute("INSERT INTO agent_reports VALUES(?,?,?,?)", (cycle_id, agent_id, json.dumps(envelope, sort_keys=True), h))
            self.c.commit(); return {"status": "PERSISTED", "envelope_hash": h,
                                       "signed": bool(envelope.get("signature"))}
    def counts(self):
        q = lambda t: self.c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        return {"reservations": q("reservations"), "fills": q("fills"), "exits": q("exits"),
                "duplicates": q("duplicates"), "agent_reports": q("agent_reports"),
                "daily_pnl": self.c.execute("SELECT daily_pnl FROM ledger").fetchone()[0]}

def gap_exit_record(last_price, last_ts, recovered_price, recovered_ts, stop, target, side, entry):
    """§3.3 missed-market record; exit at first recovered price, never stop."""
    crossed = (side == "LONG" and recovered_price <= stop) or (side == "SHORT" and recovered_price >= stop)
    pnl = (recovered_price - entry) * 2.0 if side == "LONG" else (entry - recovered_price) * 2.0  # MNQ $2/pt
    return {"last_verified_price": last_price, "last_verified_ts": last_ts,
            "first_recovered_price": recovered_price, "first_recovered_ts": recovered_ts,
            "stop_price": stop, "target_price": target, "crossed_during_outage": crossed,
            "actual_exit_price": recovered_price, "classification": "LATE_EXIT_EXCEPTION",
            "pnl": pnl, "gap_seconds": recovered_ts - last_ts, "broker": "NOT_CONNECTED", "paper_only": True}
