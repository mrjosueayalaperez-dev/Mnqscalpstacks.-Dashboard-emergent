"""Dec 28 Temporal/Render audit: heartbeat sync proof + escape gate.

Paper only. Staged authored tests; run against staged modules.
"""
import importlib.util
import os
import sys
import types
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
# correlation_core imports temporal_correlation; stub it (storage gate only).
sys.modules.setdefault("temporal_correlation", types.ModuleType("temporal_correlation"))

from temporal import heartbeat_proof as hp  # noqa: E402
from temporal.correlation_core import storage_status  # noqa: E402

COMMIT = "a" * 40
OTHER = "b" * 40
RUN = str(uuid.uuid4())


class FakeColl:
    def __init__(self):
        self.doc = None

    def replace_one(self, _q, doc, upsert=False):
        self.doc = dict(doc)

    def find_one(self, _q):
        return self.doc


class HeartbeatSyncProof(unittest.TestCase):
    def setUp(self):
        self.coll = FakeColl()
        self._orig = hp._coll
        hp._coll = lambda: self.coll

    def tearDown(self):
        hp._coll = self._orig

    def _write(self, **kw):
        kw.setdefault("workflow_id", "heartbeat-20261228T220000Z")
        kw.setdefault("run_id", RUN)
        kw.setdefault("git_commit", COMMIT)
        self.assertTrue(hp.write_proof("worker-host", "worker-self-heartbeat", **kw))

    def test_genuine_same_commit_fresh(self):
        self._write()
        proof = hp.read_proof(env={"RENDER_GIT_COMMIT": COMMIT})
        self.assertTrue(proof["fresh"], proof)
        self.assertTrue(proof["commit_match"])
        self.assertEqual(proof["run_id"], RUN)
        self.assertEqual(proof["invalid_reasons"], [])

    def test_commit_mismatch_not_fresh(self):
        self._write(git_commit=OTHER)
        proof = hp.read_proof(env={"RENDER_GIT_COMMIT": COMMIT})
        self.assertFalse(proof["fresh"])
        self.assertTrue(proof["age_fresh"])
        self.assertIn("COMMIT_MISMATCH_BACKEND_VS_WORKER", proof["invalid_reasons"])

    def test_legacy_manual_doc_not_fresh(self):
        # Dec 18 shape: host/ts/note only, fresh age -- must not prove.
        self.coll.doc = {"_id": "worker", "ok": True, "worker_host": "h",
                         "ts": datetime.now(timezone.utc).isoformat(),
                         "note": "manual", "paper_only": True}
        proof = hp.read_proof(env={"RENDER_GIT_COMMIT": COMMIT})
        self.assertFalse(proof["fresh"])
        self.assertIn("RUN_ID_NOT_GENUINE", proof["invalid_reasons"])
        self.assertIn("WORKER_COMMIT_MISSING", proof["invalid_reasons"])

    def test_fabricated_run_id_rejected_at_write(self):
        self._write(run_id="run-1")
        self.assertIsNone(self.coll.doc["run_id"])
        proof = hp.read_proof(env={"RENDER_GIT_COMMIT": COMMIT})
        self.assertFalse(proof["fresh"])

    def test_stale_not_fresh(self):
        self._write()
        later = datetime.now(timezone.utc) + timedelta(hours=25)
        proof = hp.read_proof(now=later, env={"RENDER_GIT_COMMIT": COMMIT})
        self.assertFalse(proof["fresh"])
        self.assertIn("STALE_OR_FUTURE", proof["invalid_reasons"])

    def test_backend_commit_unknown_not_fresh(self):
        self._write()
        proof = hp.read_proof(env={})
        self.assertFalse(proof["fresh"])
        self.assertIn("BACKEND_COMMIT_UNKNOWN", proof["invalid_reasons"])


class NonmountedEscapeGate(unittest.TestCase):
    def _env(self, **extra):
        env = {"TEMPORAL_CORRELATION_ENABLED": "true",
               "TEMPORAL_CORRELATION_ALLOW_NONMOUNTED": "true",
               "TEMPORAL_CORRELATION_DB_PATH": "/tmp/corr.db",
               "TEMPORAL_USAGE_STATE_PATH": "/tmp/usage.json"}
        env.update(extra)
        return env

    def test_escape_works_locally(self):
        st = storage_status(self._env())
        self.assertTrue(st["ready"], st)
        self.assertTrue(st["allow_nonmounted"])

    def test_escape_ignored_on_render(self):
        st = storage_status(self._env(RENDER="true"))
        self.assertFalse(st["ready"])
        self.assertFalse(st["allow_nonmounted"])
        self.assertTrue(st["escape_ignored_in_production"])
        self.assertIn("NONMOUNTED_ESCAPE_IGNORED_IN_PRODUCTION", st["blockers"])

    def test_escape_ignored_in_production_env(self):
        st = storage_status(self._env(ENVIRONMENT="production"))
        self.assertFalse(st["ready"])


if __name__ == "__main__":
    unittest.main()
