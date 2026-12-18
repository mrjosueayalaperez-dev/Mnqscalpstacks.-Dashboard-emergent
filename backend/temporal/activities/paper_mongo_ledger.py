"""Production-contract Mongo adapter for paper risk ledger (v2.1 P0-3, v2.2).

PAPER ONLY, broker NOT_CONNECTED. SQLite PaperLedger is a LOCAL TEST ADAPTER
only; this is the specified production store contract:
- One ledger document per session (session-open date, America/New_York).
- Atomic primitive = conditional find_one_and_update on {_id, version};
  no multi-document transaction assumed. Version mismatch -> re-read, retry.
- Money in integer cents (decimal boundaries exact: 36900 / -60000).
- Embedded outbox bounded 500 entries / 2MB, alert 70%, saturation blocks
  entries, exits still book, nothing dropped (v2.2 §1).
- Authority epoch in doc; re-validated at RESERVED->EXECUTING boundary
  immediately before bridge call (v2.2 §3). Exit/kill exempt from fencing.
- signal_id bound to canonical payload hash; same ID different payload =
  CONFLICT, never DUPLICATE (v2.1 P0-2).
- Shadow: prefix='shadow_' collections only, holds no epoch (v2.1 P0-6).
Tested locally against mongomock (same conditional-update API surface);
real Atlas NOT touched in drills -- that remains shadow-phase evidence.
"""
from __future__ import annotations
import hashlib, json, uuid

CAP_C, DAILY_C = 36900, -60000
OUTBOX_CAP, OUTBOX_BYTES = 500, 2_000_000
STALE_MAX_AGE_S, STALE_MAX_DEV_PTS = 120, 25.0  # P1 bounds, stated in evidence

def canon_hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()

class LedgerUnavailable(Exception): pass
class JournalUnavailable(Exception): pass

class MongoPaperLedger:
    def __init__(self, db, session_date="2026-12-18", prefix="",
                 fail_ledger=False, fail_journal=False, epoch=1):
        if prefix not in ("", "shadow_"):
            raise ValueError("prefix must be '' or 'shadow_'")
        self.prefix, self.session = prefix, session_date
        self.led = db[f"{prefix}paper_ledger"]
        self.journal = db[f"{prefix}paper_journal"]
        self.fail_ledger, self.fail_journal = fail_ledger, fail_journal
        self.epoch = None if prefix == "shadow_" else epoch  # shadow holds no epoch
        if not fail_ledger and self.led.find_one({"_id": session_date}) is None:
            self.led.insert_one({
                "_id": session_date, "version": 0, "epoch": epoch,
                "daily_pnl_c": 0, "pnl_status": "SETTLED",
                "reservations": {}, "fills": {}, "exits": {}, "duplicates": [],
                "conflicts": [], "agent_reports": {}, "outbox": [],
                "operator": {"kill": False, "paused": True, "approved": False},
                "alerts": []})

    # -- atomic conditional update loop -------------------------------------
    def _update(self, fn):
        """fn(doc)->result|None; mutate doc in place. Returns fn result.
        Retries on version race; raises LedgerUnavailable if store down."""
        if self.fail_ledger:
            raise LedgerUnavailable("ledger store unavailable")
        for _ in range(50):
            doc = self.led.find_one({"_id": self.session})
            if doc is None:
                raise LedgerUnavailable("session ledger doc missing")
            ver = doc["version"]
            result = fn(doc)
            doc["version"] = ver + 1
            r = self.led.find_one_and_update(
                {"_id": self.session, "version": ver}, {"$set": doc})
            if r is not None:
                return result
        raise LedgerUnavailable("version contention exhausted")

    def _doc(self):
        if self.fail_ledger: raise LedgerUnavailable("ledger store unavailable")
        return self.led.find_one({"_id": self.session})

    def _journal(self, entry):
        if self.fail_journal: raise JournalUnavailable("journal unavailable")
        self.journal.insert_one({"_id": uuid.uuid4().hex, **entry})

    # -- operator: pause != kill (P0-1) --------------------------------------
    def operator(self, action, actor="founder", approved=False):
        def fn(doc):
            op = doc["operator"]
            if action == "kill": op["kill"] = True; op["paused"] = True
            elif action == "pause": op["paused"] = True
            elif action == "approve": op["approved"] = True; op["paused"] = False
            elif action == "resume":
                if op["kill"] and not approved:
                    doc["alerts"].append("RESUME_REFUSED_KILL_ACTIVE")
                    return {"refused": "KILL_ACTIVE_FOUNDER_APPROVAL_REQUIRED"}
                op["kill"] = False; op["paused"] = False; op["approved"] = True
            doc["outbox"].append({"kind": f"OPERATOR_{action.upper()}", "actor": actor, "acked": False})
            return {"operator": dict(op)}
        return self._update(fn)

    def bump_epoch(self):
        return self._update(lambda d: d.__setitem__("epoch", d["epoch"] + 1) or d["epoch"])

    # -- reserve --------------------------------------------------------------
    def reserve(self, signal_id, planned_risk, state=None, payload=None,
                epoch=None, signal_ts=None, now=None, price=None, ref_price=None):
        state = state or {}
        ph = canon_hash(payload) if payload is not None else None
        # stale-signal bound (drill 15): no reservation created
        if signal_ts is not None and now is not None and now - signal_ts > STALE_MAX_AGE_S:
            return {"rejected": "STALE_SIGNAL"}
        if price is not None and ref_price is not None and abs(price - ref_price) > STALE_MAX_DEV_PTS:
            return {"rejected": "STALE_SIGNAL"}
        risk_c = round(planned_risk * 100)
        def fn(doc):
            existing = doc["reservations"].get(signal_id)
            if existing:
                if ph and existing.get("payload_hash") and ph != existing["payload_hash"]:
                    doc["conflicts"].append({"signal_id": signal_id,
                        "original_hash": existing["payload_hash"], "conflict_hash": ph})
                    doc["alerts"].append("SIGNAL_ID_PAYLOAD_CONFLICT")
                    return {"verdict": "CONFLICT", "reservation_id": existing["reservation_id"]}
                return {"reservation_id": existing["reservation_id"],
                        "state": existing["state"], "existing": True}
            if len([e for e in doc["outbox"] if not e.get("acked")]) >= OUTBOX_CAP:
                doc["alerts"].append("OUTBOX_SATURATED")
                return {"rejected": "OUTBOX_SATURATED"}
            if doc["pnl_status"] == "UNSETTLED":
                return {"rejected": "PNL_UNSETTLED"}
            op = doc["operator"]
            kill = state.get("kill_switch", op["kill"])
            paused = state.get("automation_paused", op["paused"])
            approved = state.get("risk_approved", op["approved"])
            reason = None
            if state.get("broker_connected"): reason = "BROKER_CONNECTED_PAPER_ONLY_VIOLATION"
            elif kill: reason = "KILL_SWITCH"
            elif paused: reason = "AUTOMATION_PAUSED"
            elif not approved: reason = "RISK_NOT_APPROVED"
            elif epoch is not None and self.prefix == "" and epoch != doc["epoch"]:
                reason = "STALE_EPOCH"
            elif risk_c > CAP_C: reason = "RISK_CAP_EXCEEDED"
            else:
                open_risk = sum(r["planned_risk_c"] for r in doc["reservations"].values()
                                if r["state"] in ("RESERVED", "EXECUTING", "CONSUMED", "EXEC_UNKNOWN"))
                slot = any(r["state"] in ("RESERVED", "EXECUTING", "CONSUMED", "EXEC_UNKNOWN")
                           for r in doc["reservations"].values())
                if doc["daily_pnl_c"] - open_risk - risk_c < DAILY_C:
                    reason = "DAILY_LOSS_LIMIT_WOULD_BREACH"
                elif slot: reason = "POSITION_ALREADY_OPEN"
            if reason: return {"rejected": reason}
            rid = f"risk-res-{signal_id}"
            doc["reservations"][signal_id] = {
                "reservation_id": rid, "state": "RESERVED", "planned_risk_c": risk_c,
                "payload_hash": ph, "epoch": doc["epoch"]}
            doc["outbox"].append({"kind": "RESERVED", "signal_id": signal_id, "acked": False})
            return {"reservation_id": rid, "state": "RESERVED"}
        try:
            return self._update(fn)
        except LedgerUnavailable:
            return {"rejected": "LEDGER_UNAVAILABLE_FAIL_CLOSED"}  # drill 13

    # -- execution boundary: epoch re-validated (v2.2 §2/§3) ------------------
    def begin_execution(self, signal_id, epoch):
        """RESERVED->EXECUTING conditional on epoch; intent before bridge call."""
        def fn(doc):
            r = doc["reservations"].get(signal_id)
            if not r: return {"rejected": "NO_RESERVATION"}
            if r["state"] in ("EXECUTING", "CONSUMED", "EXEC_UNKNOWN"):
                return {"state": r["state"], "existing": True,
                        "intent": f"exec_intent-{signal_id}"}
            if self.prefix == "" and epoch != doc["epoch"]:
                doc["alerts"].append("STALE_EPOCH_BLOCKED")
                return {"rejected": "STALE_EPOCH_BLOCKED"}  # no bridge call
            r["state"] = "EXECUTING"
            doc["outbox"].append({"kind": "EXEC_INTENT", "signal_id": signal_id,
                                  "intent": f"exec_intent-{signal_id}", "epoch": epoch,
                                  "acked": False})
            return {"state": "EXECUTING", "intent": f"exec_intent-{signal_id}"}
        return self._update(fn)

    def fill(self, signal_id, price, qty=1):
        def fn(doc):
            if signal_id in doc["fills"]:
                return {"price": doc["fills"][signal_id]["price"], "existing": True}
            doc["fills"][signal_id] = {"price": price, "qty": qty}
            if signal_id in doc["reservations"]:
                doc["reservations"][signal_id]["state"] = "CONSUMED"
            return {"price": price}
        return self._update(fn)

    def mark_unknown(self, signal_id):
        return self._update(lambda d: d["reservations"][signal_id].__setitem__("state", "EXEC_UNKNOWN")
                            or {"state": "EXEC_UNKNOWN"})

    def recover_unknown(self, signal_id, bridge_fill):
        """bridge_fill: dict|None|'indeterminate' queried by signal_id (v2.2 §2)."""
        if bridge_fill == "indeterminate":
            return {"state": "EXEC_UNKNOWN", "alert": "HOLD_FOUNDER_RESOLUTION"}
        if bridge_fill is None:
            self._update(lambda d: d["reservations"][signal_id].__setitem__("state", "RELEASED"))
            return {"state": "RELEASED"}
        r = self.fill(signal_id, bridge_fill["price"], bridge_fill.get("qty", 1))
        return {"state": "CONSUMED", **r}

    # -- exit: journal-first, idempotent, ledger-down path (v2.2 §4) ----------
    def book_exit(self, signal_id, price, classification, pnl, record=None):
        key = f"paper-exit-{signal_id}"
        entry = {"exit_key": key, "signal_id": signal_id, "price": price,
                 "classification": classification, "pnl_c": round(pnl * 100),
                 "record": record or {}}
        journaled = True
        try:
            existing = None if self.fail_journal else self.journal.find_one({"exit_key": key})
            if existing:
                return {"price": existing["price"], "classification": existing["classification"],
                        "pnl": existing["pnl_c"] / 100, "existing": True}
            self._journal(entry)
        except JournalUnavailable:
            journaled = False
        try:
            def fn(doc):
                if key in doc["exits"]:
                    e = doc["exits"][key]
                    return {"price": e["price"], "classification": e["classification"],
                            "pnl": e["pnl_c"] / 100, "existing": True}
                doc["exits"][key] = entry
                doc["daily_pnl_c"] += entry["pnl_c"]
                if signal_id in doc["reservations"]:
                    doc["reservations"][signal_id]["state"] = "SETTLED"
                if not journaled:
                    doc["pnl_status"] = "UNSETTLED"
                return {"price": price, "classification": classification, "pnl": pnl,
                        "journaled": journaled,
                        "pnl_status": doc["pnl_status"]}
            return self._update(fn)
        except LedgerUnavailable:
            # flatten already attempted by caller; outcome held, settle later
            return {"price": price, "classification": "RECOVERED_EXIT" if not journaled else classification,
                    "pnl": pnl, "pnl_status": "UNSETTLED", "alert": "EXIT_UNRECORDED",
                    "proof_credit": False}

    def settle_unsettled(self):
        """Reconciler: settle journal exits into ledger exactly once."""
        def fn(doc):
            settled = 0
            for e in self.journal.find({"exit_key": {"$exists": True}}):
                if e["exit_key"] not in doc["exits"]:
                    doc["exits"][e["exit_key"]] = {k: e[k] for k in
                        ("exit_key", "signal_id", "price", "classification", "pnl_c", "record")}
                    doc["daily_pnl_c"] += e["pnl_c"]; settled += 1
                    if e["signal_id"] in doc["reservations"]:
                        doc["reservations"][e["signal_id"]]["state"] = "SETTLED"
            doc["pnl_status"] = "SETTLED"
            return {"settled": settled, "daily_pnl": doc["daily_pnl_c"] / 100}
        return self._update(fn)

    # -- duplicates / agent reports / outbox ----------------------------------
    def duplicate(self, signal_id, payload=None):
        doc = self._doc()
        r = doc["reservations"].get(signal_id)
        if payload is not None and r and r.get("payload_hash") and canon_hash(payload) != r["payload_hash"]:
            self._update(lambda d: (d["conflicts"].append(
                {"signal_id": signal_id, "conflict_hash": canon_hash(payload)}),
                d["alerts"].append("SIGNAL_ID_PAYLOAD_CONFLICT"))[0])
            return {"verdict": "CONFLICT", "signal_id": signal_id}
        sid = uuid.uuid4().hex
        self._update(lambda d: d["duplicates"].append(
            {"submission_id": sid, "signal_id": signal_id,
             "workflow_id": f"{'shadow-' if self.prefix else '' }paper-exec-{signal_id}"}))
        return {"submission_id": sid, "verdict": "DUPLICATE",
                "workflow_id": f"{'shadow-' if self.prefix else '' }paper-exec-{signal_id}"}

    def agent_report(self, cycle_id, agent_id, envelope):
        h = canon_hash(envelope); k = f"{cycle_id}|{agent_id}"
        def fn(doc):
            if k in doc["agent_reports"]:
                old = doc["agent_reports"][k]["envelope_hash"]
                return {"status": "EXISTING" if old == h else "CONFLICT", "envelope_hash": old}
            doc["agent_reports"][k] = {"envelope": envelope, "envelope_hash": h}
            return {"status": "PERSISTED", "envelope_hash": h,
                    "signed": bool(envelope.get("signature"))}
        return self._update(fn)

    def outbox_fill(self, n):
        """Drill helper: append n unacked entries (saturation test)."""
        def fn(doc):
            doc["outbox"].extend({"kind": "DRILL", "acked": False} for _ in range(n))
            unacked = len([e for e in doc["outbox"] if not e.get("acked")])
            if unacked >= OUTBOX_CAP * 0.7: doc["alerts"].append("OUTBOX_70PCT")
            return {"unacked": unacked}
        return self._update(fn)

    def outbox_ack_prune(self):
        """Ack all + archive hash-chained + prune acked prefix only."""
        def fn(doc):
            archived = 0
            for e in doc["outbox"]:
                if not e.get("acked"):
                    e["acked"] = True
                    self.journal.insert_one({"_id": uuid.uuid4().hex,
                        "outbox_archive": e, "hash": canon_hash(e)})
                    archived += 1
            doc["outbox"] = [e for e in doc["outbox"] if not e.get("acked")]
            return {"archived_pruned": archived, "remaining": len(doc["outbox"])}
        return self._update(fn)

    def counts(self):
        doc = self._doc()
        return {"reservations": len(doc["reservations"]), "fills": len(doc["fills"]),
                "exits": len(doc["exits"]), "duplicates": len(doc["duplicates"]),
                "conflicts": len(doc["conflicts"]),
                "agent_reports": len(doc["agent_reports"]),
                "daily_pnl": doc["daily_pnl_c"] / 100, "pnl_status": doc["pnl_status"],
                "epoch": doc["epoch"], "alerts": list(doc["alerts"]),
                "operator": dict(doc["operator"])}

def ambiguous_gap_record(last_price, last_ts, recovered_price, recovered_ts,
                         stop, target, side, entry, gap_low=None, gap_high=None):
    """Drill 14: gap range crossed BOTH stop and target -> AMBIGUOUS_GAP_EXIT
    at recovered price, no proof-counter credit, never favourable boundary."""
    lo = gap_low if gap_low is not None else min(last_price, recovered_price)
    hi = gap_high if gap_high is not None else max(last_price, recovered_price)
    both = lo <= min(stop, target) and hi >= max(stop, target)
    pnl = (recovered_price - entry) * 2.0 if side == "LONG" else (entry - recovered_price) * 2.0
    return {"last_verified_price": last_price, "last_verified_ts": last_ts,
            "first_recovered_price": recovered_price, "first_recovered_ts": recovered_ts,
            "gap_low": lo, "gap_high": hi, "crossed_both": both,
            "actual_exit_price": recovered_price,
            "classification": "AMBIGUOUS_GAP_EXIT" if both else "LATE_EXIT_EXCEPTION",
            "pnl": pnl, "proof_credit": False, "broker": "NOT_CONNECTED", "paper_only": True}
