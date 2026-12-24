"""Phase II Dec 24: Temporal correlation scenarios. Paper only.

Worker-wiring update (Dec 24): e2e-proof leg requires a genuine UUID
run_id for PROVEN; a fabricated label like "run-1" reads OPEN there.
The pure correlation_from_journal reader is unchanged.
"""
import sys, tempfile, time, types, unittest, uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# e2e_proof imports fastapi; stub for pure-function tests
fa = types.ModuleType("fastapi")
class _R:
    def __init__(self, *a, **k): pass
    def get(self, *a, **k):
        return lambda f: f
fa.APIRouter = _R
sys.modules.setdefault("fastapi", fa)
from temporal_correlation import (CorrelationStore, correlation_from_journal,
    process_event, stamp_journal_entry, validate_event, workflow_id_for)

NOW = 1_798_128_000.0
SID = "75a0f9538e5349119a44381f792fb358"
def ev(**kw):
    d = {"signal_id": SID, "ts_epoch": NOW - 10, "candle_complete": True}
    d.update(kw); return d

class T(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = str(Path(self.dir) / "corr.db")
        self.store = CorrelationStore(self.db)
    def tearDown(self): self.store.close()

    def test_valid_deterministic(self):
        self.assertEqual(workflow_id_for(SID), f"mnq-paper-{SID}")
        r = process_event(self.store, ev(), run_id="run-1", now=NOW)
        self.assertEqual(r["outcome"], "CORRELATED")
        self.assertEqual(self.store.get(SID)["run_id"], "run-1")
        self.assertFalse(r["can_place_orders"])

    def test_invalid(self):
        for bad in (ev(signal_id=""), ev(signal_id="!!"), ev(ts_epoch=None)):
            r = process_event(self.store, bad, now=NOW)
            self.assertEqual(r["outcome"], "REJECTED")

    def test_duplicate_rejected_and_run_conflict(self):
        process_event(self.store, ev(), run_id="run-1", now=NOW)
        r = process_event(self.store, ev(), run_id="run-1", now=NOW)
        self.assertEqual(r["outcome"], "DUPLICATE_REJECTED")
        reg = self.store.register(SID, "run-2")
        self.assertEqual(reg["outcome"], "DUPLICATE_REJECTED_RUN_CONFLICT")
        self.assertEqual(self.store.get(SID)["run_id"], "run-1")

    def test_stale(self):
        r = process_event(self.store, ev(ts_epoch=NOW - 901), now=NOW)
        self.assertEqual((r["outcome"], r["reason"]), ("REJECTED", "STALE_EVENT"))

    def test_incomplete_candle(self):
        r = process_event(self.store, ev(candle_complete=False), now=NOW)
        self.assertEqual(r["reason"], "INCOMPLETE_CANDLE")

    def test_webhook_failure_retryable(self):
        r = process_event(self.store, ev(), run_id="run-1",
                          webhook=lambda p: False, now=NOW)
        self.assertEqual(r["outcome"], "WEBHOOK_FAILED_RETRYABLE")
        r2 = process_event(self.store, ev(), run_id="run-1",
                           webhook=lambda p: True, now=NOW)
        self.assertEqual(r2["outcome"], "RECOVERED_RETRY")
        r3 = process_event(self.store, ev(), run_id="run-1", now=NOW)
        self.assertEqual(r3["outcome"], "DUPLICATE_REJECTED")

    def test_restart_recovery_and_journal_compat(self):
        process_event(self.store, ev(), run_id="run-1", now=NOW)
        self.store.close()
        self.store = CorrelationStore(self.db)  # simulated restart
        self.assertEqual(self.store.get(SID)["workflow_id"], f"mnq-paper-{SID}")
        entry = stamp_journal_entry({"action": "REJECTED", "reason": "NOT_QUALIFIED"},
                                    self.store.get(SID))
        self.assertEqual(entry["reason"], "NOT_QUALIFIED")  # legacy preserved
        rows = [{"seq": 1, "signal_id": SID, "entry": entry},
                {"seq": 2, "signal_id": "legacy123456", "entry": {"action": "EXIT"}}]
        leg = correlation_from_journal(rows)
        self.assertEqual((leg["status"], leg["correlated_in_window"],
                          leg["uncorrelated_in_window"]), ("PROVEN", 1, 1))

    def test_e2e_proof_leg(self):
        from e2e_proof import build_e2e_proof
        # Fabricated run label: never PROVEN in e2e-proof.
        entry = stamp_journal_entry({}, {"workflow_id": workflow_id_for(SID),
                                         "run_id": "run-1"})
        out = build_e2e_proof(status={}, journal=[
            {"seq": 1, "signal_id": SID, "kind": "REJECTION", "entry": entry}],
            env={})
        self.assertEqual(out["temporal_correlation"]["status"], "OPEN")
        self.assertFalse(out["trade_permission"])
        # Genuine UUID run_id (server-assigned format): PROVEN.
        entry = stamp_journal_entry({}, {"workflow_id": workflow_id_for(SID),
                                         "run_id": str(uuid.uuid4())})
        out = build_e2e_proof(status={}, journal=[
            {"seq": 1, "signal_id": SID, "kind": "REJECTION", "entry": entry}],
            env={})
        self.assertEqual(out["temporal_correlation"]["status"], "PROVEN")
        legacy = build_e2e_proof(status={}, journal=[
            {"seq": 1, "signal_id": SID, "kind": "EXIT", "entry": {}}], env={})
        self.assertEqual(legacy["temporal_correlation"]["status"], "OPEN")

if __name__ == "__main__":
    unittest.main()
