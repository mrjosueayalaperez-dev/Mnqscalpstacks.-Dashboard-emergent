"""Temporal heartbeat proof shared via Mongo (Dec 18, 2026).

Worker heartbeat activity writes one proof doc; API e2e-proof reads it.
Paper only. No secrets in the doc. Best-effort: any failure means
NOT proven, never a fabricated claim.
"""
import os
from datetime import datetime, timezone

COLLECTION = "temporal_heartbeat"
DOC_ID = "worker"
FRESH_SECONDS = 24 * 3600


def _coll():
    url = os.environ.get("MONGO_URL")
    if not url:
        return None
    from pymongo import MongoClient
    client = MongoClient(url, serverSelectionTimeoutMS=3000)
    return client[os.environ.get("DB_NAME", "test_database")][COLLECTION]


def write_proof(worker_host, note="heartbeat"):
    doc = {"_id": DOC_ID, "ok": True, "worker_host": worker_host,
           "ts": datetime.now(timezone.utc).isoformat(), "note": note,
           "paper_only": True}
    try:
        coll = _coll()
        if coll is None:
            return False
        coll.replace_one({"_id": DOC_ID}, doc, upsert=True)
        return True
    except Exception:
        return False


def read_proof(now=None):
    """Return proof dict with age_seconds/fresh, or None."""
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
        return {"worker_host": doc.get("worker_host"), "ts": doc["ts"],
                "note": doc.get("note"), "age_seconds": round(age, 1),
                "fresh": 0 <= age <= FRESH_SECONDS}
    except Exception:
        return None
