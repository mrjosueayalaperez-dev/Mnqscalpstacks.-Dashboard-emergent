"""Finalization Dec 15: P0 write-key on signal mutations + lifecycle proof.

Paper only. No broker order path is exercised or exists here.
"""
import asyncio, os, sys
import pytest
from fastapi.testclient import TestClient
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("JWT_SECRET", "unit-test-only-secret")
os.environ.setdefault("MONGO_URL", "mongodb://127.0.0.1:1")
mongomock_motor = pytest.importorskip("mongomock_motor")
import server  # noqa: E402

KEY = "test-write-key-123"
def _run(c): return asyncio.get_event_loop().run_until_complete(c)

@pytest.fixture
def ctx(monkeypatch):
    monkeypatch.setattr(server, "RETOOL_API_KEY", KEY)
    db = mongomock_motor.AsyncMongoMockClient()["t"]
    monkeypatch.setattr(server, "db", db)
    _run(db.signals.insert_one({"id": "sig1", "side": "long", "status": "active",
        "entry_price": 26000.0, "tp1": 26020.0, "stop_loss": 25980.0,
        "created_at": "2026-12-15T14:30:00+00:00", "source": "tradingview"}))
    return TestClient(server.app), db

MUTATIONS = [
    ("post", "/api/signals/kill-switch", {"enabled": True}),
    ("patch", "/api/signals/sig1?status=stopped", None),
    ("post", "/api/signals/test-punch", {"side": "long"}),
    ("post", "/api/signals/sig1/auto-log?outcome=stopped", None),
    ("post", "/api/seed", None),
]

@pytest.mark.parametrize("m,p,body", MUTATIONS)
def test_mutation_without_key_rejected(ctx, m, p, body):
    c, _ = ctx
    r = getattr(c, m)(p, json=body) if body else getattr(c, m)(p)
    assert r.status_code == 401, (p, r.status_code)

@pytest.mark.parametrize("m,p,body", MUTATIONS)
def test_mutation_wrong_key_rejected(ctx, m, p, body):
    c, _ = ctx
    h = {"X-API-Key": "wrong"}
    r = getattr(c, m)(p, json=body, headers=h) if body else getattr(c, m)(p, headers=h)
    assert r.status_code == 401, (p, r.status_code)

def test_signal_lifecycle_with_key(ctx):
    """Signal in DB -> dashboard read -> authorized outcome update -> read back."""
    c, db = ctx
    h = {"X-API-Key": KEY}
    r = c.patch("/api/signals/sig1?status=hit_tp1&pnl_points=20", headers=h)
    assert r.status_code == 200
    doc = _run(db.signals.find_one({"id": "sig1"}))
    assert doc["status"] == "hit_tp1" and doc["outcome"] == "win"
    r = c.post("/api/signals/kill-switch", json={"enabled": True}, headers=h)
    assert r.status_code == 200 and r.json()["kill_switch"] is True
    r = c.post("/api/signals/kill-switch", json={"enabled": False}, headers=h)
    assert r.json()["kill_switch"] is False

def test_strategy_b_profile_preserved():
    import paper_bridge as pb
    assert pb.B_PAPER_RISK_CAP_DOLLARS == 369.0
    assert server.MAX_BRACKET_TICKS == 6000
    assert str(pb.B_PAPER_TIME_EXIT_ET) == "15:30:00"
