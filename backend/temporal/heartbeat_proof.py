"""Temporal heartbeat proof shared via Mongo (Dec 18, 2026; sync proof Dec 28).

Worker heartbeat activity writes one proof doc; API e2e-proof reads it.

Paper only. No secrets in the doc. Best-effort: any failure means
NOT proven, never a fabricated claim.

Dec 28 audit defect: the proof carried only worker_host/ts/note, so
(a) backend-vs-worker commit sync was unprovable from any endpoint, and
(b) any fresh doc -- including a manual one-shot starter run, or a doc
written by a worker on a stale commit -- read PROVEN in e2e-proof.
The proof now carries the worker's git commit (RENDER_GIT_COMMIT on the
worker service) and the genuine server-assigned workflow_id/run_id from
activity.info(). read_proof() reports fresh=True only when the doc is
<24h old AND the run_id is a genuine UUID AND the worker commit exactly
matches this (API) service's git commit. Anything else stays
CONFIGURED_NOT_PROVEN with invalid_reasons naming why -- never PROVEN.
"""

import os
import uuid
from datetime import datetime, timezone

COLLECTION = "temporal_heartbeat"
DOC_ID = "worker"
FRESH_SECONDS = 24 * 3600


def _git_commit(env=None):
    env = os.environ if env is None else env
    return (env.get("RENDER_GIT_COMMIT") or env.get("GIT_COMMIT") or "").strip() or None


def _is_genuine_run_id(run_id):
    if not isinstance(run_id, str) or not run_id.strip():
        return False
    try:
        return str(uuid.UUID(run_id.strip())) == run_id.strip().lower()
    except (ValueError, AttributeError):
        return False


def _coll():
    url = os.environ.get("MONGO_URL")
    if not url:
        return None
    from pymongo import MongoClient

    client = MongoClient(url, serverSelectionTimeoutMS=3000)
    return client[os.environ.get("DB_NAME", "test_database")][COLLECTION]


def write_proof(worker_host, note="heartbeat", workflow_id=None, run_id=None,
                git_commit=None, env=None):
    doc = {"_id": DOC_ID, "ok": True, "worker_host": worker_host,
           "ts": datetime.now(timezone.utc).isoformat(), "note": note,
           "workflow_id": workflow_id,
           "run_id": run_id.strip().lower() if _is_genuine_run_id(run_id) else None,
           "git_commit": git_commit or _git_commit(env),
           "paper_only": True}
    try:
        coll = _coll()
        if coll is None:
            return False
        coll.replace_one({"_id": DOC_ID}, doc, upsert=True)
        return True
    except Exception:
        return False


def read_proof(now=None, env=None):
    """Return proof dict with age_seconds/fresh, or None.

    fresh means: age <24h AND genuine UUID run_id AND heartbeat
    workflow_id AND worker git_commit == this service's git_commit.
    age_fresh reports the age check alone; invalid_reasons lists every
    failed check so a stale/mismatched/manual proof is diagnosable
    instead of silently NOT_PROVEN.
    """
    try:
        coll = _coll()
        if coll is None:
            return None
        doc = coll.find_one({"_id": DOC_ID})
        if not doc or not doc.get("ok") or not doc.get("ts"):
            return None
        ts = datetime.fromisoformat(str(doc["ts"]).replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        age = ((now or datetime.now(timezone.utc)) - ts).total_seconds()
        age_fresh = 0 <= age <= FRESH_SECONDS
        worker_commit = doc.get("git_commit") or None
        backend_commit = _git_commit(env)
        commit_match = (worker_commit == backend_commit
                        if worker_commit and backend_commit else None)
        genuine = _is_genuine_run_id(doc.get("run_id"))
        reasons = []
        if not age_fresh:
            reasons.append("STALE_OR_FUTURE")
        if not genuine:
            reasons.append("RUN_ID_NOT_GENUINE")
        if not str(doc.get("workflow_id") or "").startswith("heartbeat-"):
            reasons.append("WORKFLOW_ID_MISSING_OR_NOT_HEARTBEAT")
        if not worker_commit:
            reasons.append("WORKER_COMMIT_MISSING")
        if not backend_commit:
            reasons.append("BACKEND_COMMIT_UNKNOWN")
        elif worker_commit and not commit_match:
            reasons.append("COMMIT_MISMATCH_BACKEND_VS_WORKER")
        return {"worker_host": doc.get("worker_host"), "ts": doc["ts"],
                "note": doc.get("note"), "age_seconds": round(age, 1),
                "age_fresh": age_fresh,
                "workflow_id": doc.get("workflow_id"),
                "run_id": doc.get("run_id") if genuine else None,
                "genuine_run_id": genuine,
                "worker_git_commit": worker_commit,
                "backend_git_commit": backend_commit,
                "commit_match": commit_match,
                "invalid_reasons": reasons,
                "fresh": not reasons}
    except Exception:
        return None
