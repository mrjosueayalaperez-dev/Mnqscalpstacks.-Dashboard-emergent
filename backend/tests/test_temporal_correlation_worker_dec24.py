"""Dec 24: correlation wired into Temporal worker (shadow observe-only).

Paper only. No orders/arm/risk change. Genuine workflow/run IDs only:
fabricated run ids never persist and never read PROVEN.
"""
import asyncio
import sys
import tempfile
import types
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
fa = types.ModuleType("fastapi")


class _R:
    def __init__(self, *a, **k):
        pass

    def get(self, *a, **k):
        return lambda f: f


fa.APIRouter = _R
sys.modules.setdefault("fastapi", fa)

import temporal_correlation as tc
from temporal import correlation_core as core

NOW = 1_798_128_000.0
SID = "75a0f9538e5349119a44381f792fb358"
RUN = str(uuid.uuid4())
RUN2 = str(uuid.uuid4())


def ev(**kw):
    d = {"signal_id": SID, "ts_epoch": NOW - 10, "candle_complete": True}
    d.update(kw)
    return d


class T(unittest.TestCase):
    def setUp(self):
        self.db = str(Path(tempfile.mkdtemp()) / "corr.db")
        self.store = tc.CorrelationStore(self.db)
        self.journal = core.CorrelationJournal(self.db)

    def tearDown(self):
        self.journal.close()
        self.store.close()

    def observe(self, run=RUN, wf=None, **kw):
        return core.observe_event(
            self.store, self.journal, ev(**kw),
            wf or tc.workflow_id_for(SID), run, now=NOW)

    def test_flag_default_off_registration_empty(self):
        self.assertFalse(core.correlation_enabled({}))
        self.assertEqual(core.correlation_registration({}), ([], []))

    def test_genuine_pair_persists_and_journals_compat(self):
        r = self.observe()
        self.assertEqual(r["outcome"], "CORRELATED")
        self.assertFalse(r["can_place_orders"])
        rows = self.journal.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["kind"], "TEMPORAL_CORRELATION")
        self.assertEqual(rows[0]["entry"]["temporal"],
                         {"workflow_id": f"mnq-paper-{SID}", "run_id": RUN})
        leg = core.verify_against_store(rows, self.store)
        self.assertEqual(leg["status"], "PROVEN")
        self.assertTrue(leg["store_checked"])

    def test_fabricated_or_missing_run_id_rejected_nothing_persisted(self):
        for bad in ("run-1", "", None, "not-a-uuid"):
            r = self.observe(run=bad)
            self.assertEqual((r["outcome"], r["reason"]),
                             ("REJECTED", "RUN_ID_NOT_GENUINE"))
        self.assertIsNone(self.store.get(SID))
        self.assertEqual(self.journal.rows(), [])

    def test_workflow_id_mismatch_rejected(self):
        r = self.observe(wf="mnq-paper-someoneelse123")
        self.assertEqual(r["reason"], "WORKFLOW_ID_MISMATCH")
        self.assertIsNone(self.store.get(SID))

    def test_duplicate_no_second_journal_row(self):
        self.observe()
        r = self.observe()
        self.assertEqual(r["outcome"], "DUPLICATE_REJECTED")
        self.assertEqual(r["run_id"], RUN)
        self.assertEqual(len(self.journal.rows()), 1)

    def test_run_conflict_rejected_original_kept(self):
        self.observe()
        r = self.observe(run=RUN2)
        self.assertEqual(r["outcome"], "DUPLICATE_REJECTED_RUN_CONFLICT")
        self.assertEqual(self.store.get(SID)["run_id"], RUN)
        self.assertEqual(len(self.journal.rows()), 1)

    def test_restart_recovery_no_duplicate_execution(self):
        self.observe()
        self.journal.close(); self.store.close()
        self.store = tc.CorrelationStore(self.db)      # worker restart
        self.journal = core.CorrelationJournal(self.db)
        r = self.observe()
        self.assertEqual(r["outcome"], "DUPLICATE_REJECTED")
        self.assertEqual(len(self.journal.rows()), 1)

    def test_crash_mid_observe_resumes_same_run(self):
        self.store.register(SID, RUN, status="REGISTERED")  # crash point
        r = self.observe()
        self.assertEqual(r["outcome"], "RECOVERED")
        self.assertEqual(self.store.get(SID)["status"], "CORRELATED")
        self.assertEqual(len(self.journal.rows()), 1)
        self.assertEqual(self.observe()["outcome"], "DUPLICATE_REJECTED")
        self.assertEqual(len(self.journal.rows()), 1)

    def test_stale_and_incomplete_rejected(self):
        self.assertEqual(self.observe(ts_epoch=NOW - 901)["reason"],
                         "STALE_EVENT")
        self.assertEqual(self.observe(candle_complete=False)["reason"],
                         "INCOMPLETE_CANDLE")
        self.assertIsNone(self.store.get(SID))

    def test_no_false_proven(self):
        for run in ("run-1", None):
            entry = tc.stamp_journal_entry(
                {}, {"workflow_id": tc.workflow_id_for(SID), "run_id": run})
            leg = core.verify_against_store(
                [{"seq": 1, "signal_id": SID, "entry": entry}], None)
            self.assertEqual(leg["status"], "OPEN")
            self.assertEqual(leg["stamped_unverified_in_window"], 1)
        # Genuine format but store has no matching record -> OPEN.
        entry = tc.stamp_journal_entry(
            {}, {"workflow_id": tc.workflow_id_for(SID), "run_id": RUN})
        leg = core.verify_against_store(
            [{"seq": 1, "signal_id": SID, "entry": entry}], self.store)
        self.assertEqual(leg["status"], "OPEN")

    def test_e2e_leg_no_false_proven(self):
        from e2e_proof import build_e2e_proof
        bad = tc.stamp_journal_entry(
            {}, {"workflow_id": tc.workflow_id_for(SID), "run_id": "run-1"})
        out = build_e2e_proof(status={}, env={}, journal=[
            {"seq": 1, "signal_id": SID, "kind": "REJECTION", "entry": bad}])
        self.assertEqual(out["temporal_correlation"]["status"], "OPEN")
        good = tc.stamp_journal_entry(
            {}, {"workflow_id": tc.workflow_id_for(SID), "run_id": RUN})
        out = build_e2e_proof(status={}, env={}, journal=[
            {"seq": 1, "signal_id": SID, "kind": "REJECTION", "entry": good}])
        self.assertEqual(out["temporal_correlation"]["status"], "PROVEN")
        self.assertFalse(out["trade_permission"])

    def test_client_disabled_starts_nothing(self):
        from temporal.correlation_client import start_correlation
        out = asyncio.run(start_correlation(ev(ts_epoch=__import__("time").time()),
                                            client=object(), env={}))
        self.assertEqual(out["outcome"], "DISABLED")


if __name__ == "__main__":
    unittest.main()
