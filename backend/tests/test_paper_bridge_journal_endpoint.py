"""Stage B — GET /api/paper-bridge/journal (Dec 3, 2026).

Read-only journal surface for the phone app. Seeded rows are written
through the bridge's real writer (``PaperBridge._journal``) into a
temp bridge DB; the endpoint is exercised through the real FastAPI
app with the product singleton seam pointed at that bridge.

Read-only proof: the bridge DB file's SHA-256, its row count, and a
sentinel row's raw bytes are identical before and after endpoint
calls (including filtered calls) — the handler opens the DB with a
SQLite ``mode=ro`` connection and issues SELECTs only.
"""

import hashlib
import json
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")  # never contacted

import paper_bridge as pb  # noqa: E402
import paper_bridge_api  # noqa: E402


@pytest.fixture()
def bridge(tmp_path):
    b = pb.PaperBridge(db_path=str(tmp_path / "bridge.db"))
    yield b
    b.close()


@pytest.fixture()
def client(bridge, monkeypatch):
    from fastapi.testclient import TestClient
    import server

    monkeypatch.setattr(paper_bridge_api, "_bridge", bridge)
    return TestClient(server.app)


def _seed(bridge, n=3):
    entries = []
    for i in range(n):
        kind = "REJECTION" if i % 2 == 0 else "ANALYST_RANGE_PROPOSAL"
        entry = {"ts": f"2026-12-03T10:0{i}:00+00:00",
                 "action": "SEEDED",
                 "bridge": {"signal_id": f"sig-{i}", "seq_hint": i}}
        bridge._journal(kind, entry)
        entries.append(entry)
    return entries


def _db_snapshot(path):
    raw = open(path, "rb").read()
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM bridge_journal").fetchone()[0]
        sentinel = conn.execute(
            "SELECT entry FROM bridge_journal ORDER BY seq LIMIT 1"
        ).fetchone()
    finally:
        conn.close()
    return hashlib.sha256(raw).hexdigest(), count, sentinel


def test_returns_seeded_rows_newest_first(client, bridge):
    seeded = _seed(bridge, 3)
    resp = client.get("/api/paper-bridge/journal")
    assert resp.status_code == 200
    body = resp.json()
    assert body["surface"] == "paper_bridge_journal"
    assert body["environment"] == "PAPER"
    assert body["data_label"] == "PAPER"
    rows = body["journal"]["entries"]
    assert [r["seq"] for r in rows] == [3, 2, 1]
    assert body["journal"]["count"] == 3
    assert body["journal"]["total"] == 3
    assert body["journal"]["limit"] == 50  # default
    assert body["journal"]["kind"] is None
    newest = rows[0]
    assert newest["kind"] == "REJECTION"
    assert newest["signal_id"] == "sig-2"
    assert newest["entry"] == seeded[2]


def test_limit_default_and_clamp(client, bridge):
    _seed(bridge, 5)
    rows = client.get("/api/paper-bridge/journal",
                      params={"limit": 2}).json()["journal"]
    assert rows["count"] == 2 and rows["limit"] == 2
    assert [r["seq"] for r in rows["entries"]] == [5, 4]
    clamped = client.get("/api/paper-bridge/journal",
                         params={"limit": 9999}).json()["journal"]
    assert clamped["limit"] == 200  # hard max, clamped not errored
    assert clamped["count"] == 5
    low = client.get("/api/paper-bridge/journal",
                     params={"limit": 0}).json()["journal"]
    assert low["limit"] == 1 and low["count"] == 1


def test_kind_filter(client, bridge):
    _seed(bridge, 4)  # REJECTION, ANALYST_RANGE_PROPOSAL, REJECTION, ARP
    body = client.get("/api/paper-bridge/journal",
                      params={"kind": "ANALYST_RANGE_PROPOSAL"}).json()
    rows = body["journal"]["entries"]
    assert body["journal"]["kind"] == "ANALYST_RANGE_PROPOSAL"
    assert body["journal"]["total"] == 2
    assert all(r["kind"] == "ANALYST_RANGE_PROPOSAL" for r in rows)
    assert [r["seq"] for r in rows] == [4, 2]
    none = client.get("/api/paper-bridge/journal",
                      params={"kind": "NO_SUCH_KIND"}).json()
    assert none["journal"]["entries"] == []
    assert none["journal"]["total"] == 0


def test_empty_journal_returns_empty_list(client):
    resp = client.get("/api/paper-bridge/journal")
    assert resp.status_code == 200
    body = resp.json()
    assert body["journal"]["entries"] == []
    assert body["journal"]["count"] == 0
    assert body["journal"]["total"] == 0


def test_read_only_proof(client, bridge):
    _seed(bridge, 3)
    before = _db_snapshot(bridge.db_path)
    client.get("/api/paper-bridge/journal")
    client.get("/api/paper-bridge/journal", params={"limit": 2})
    client.get("/api/paper-bridge/journal",
               params={"kind": "REJECTION"})
    client.get("/api/paper-bridge/journal",
               params={"kind": "ANALYST_RANGE_PROPOSAL", "limit": 200})
    after = _db_snapshot(bridge.db_path)
    assert before == after  # (sha256, row count, sentinel row bytes)


def test_malformed_params_handled_sanely(client, bridge):
    _seed(bridge, 1)
    resp = client.get("/api/paper-bridge/journal",
                      params={"limit": "not-a-number"})
    assert resp.status_code == 422
    # A negative limit clamps instead of erroring or dumping the table.
    body = client.get("/api/paper-bridge/journal",
                      params={"limit": -5}).json()
    assert body["journal"]["limit"] == 1


def test_non_json_entry_returned_raw(tmp_path):
    db = tmp_path / "raw.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE bridge_journal (seq INTEGER PRIMARY KEY"
                 " AUTOINCREMENT, ts TEXT NOT NULL, signal_id TEXT,"
                 " kind TEXT NOT NULL, entry TEXT NOT NULL)")
    conn.execute("INSERT INTO bridge_journal (ts, signal_id, kind, entry)"
                 " VALUES ('2026-12-03T00:00:00+00:00', NULL, 'REJECTION',"
                 " 'not json at all')")
    conn.commit()
    conn.close()
    out = paper_bridge_api.read_journal_rows(str(db), 50, None)
    row = out["journal"]["entries"][0]
    assert row["entry"] == "not json at all"
    assert row["signal_id"] is None


def test_secret_bearing_keys_redacted(tmp_path):
    db = tmp_path / "sec.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE bridge_journal (seq INTEGER PRIMARY KEY"
                 " AUTOINCREMENT, ts TEXT NOT NULL, signal_id TEXT,"
                 " kind TEXT NOT NULL, entry TEXT NOT NULL)")
    conn.execute("INSERT INTO bridge_journal (ts, signal_id, kind, entry)"
                 " VALUES ('2026-12-03T00:00:00+00:00', 's1', 'REJECTION',"
                 " ?)", (json.dumps({"webhook_secret": "x",
                                     "note": "ok"}),))
    conn.commit()
    conn.close()
    out = paper_bridge_api.read_journal_rows(str(db), 50, None)
    entry = out["journal"]["entries"][0]["entry"]
    assert entry["webhook_secret"] == "[REDACTED]"
    assert entry["note"] == "ok"
