"""Lawful-feed pivot (Dec 20, 2026): PRICE disabled, Massive scaffold OFF.

TradingView Terms §3 = display-only. PRICE with a valid secret -> 410,
tape unchanged, event logged; bad secret still 401 first. Massive
scaffold: disabled by default, no key, start() refuses, normalize is
pure and strict. Paper only."""
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")

mongomock_motor = pytest.importorskip("mongomock_motor")
import massive_feed  # noqa: E402
import market_feed  # noqa: E402
import server  # noqa: E402

SECRET = "s" * 32


@pytest.fixture()
def client(monkeypatch):
    from mongomock_motor import AsyncMongoMockClient
    from fastapi.testclient import TestClient
    mdb = AsyncMongoMockClient()["lawful_feed_test"]
    monkeypatch.setattr(server, "db", mdb)
    monkeypatch.setattr(server, "SIGNAL_WEBHOOK_SECRET", SECRET)
    monkeypatch.setitem(market_feed._live_override, "price", None)
    monkeypatch.setitem(market_feed._live_override, "source", "supplied:live")
    c = TestClient(server.app)
    c._db = mdb
    return c


def test_price_valid_secret_410_tape_unchanged_logged(client):
    r = client.post("/api/signals/tradingview",
                    json={"secret": SECRET, "action": "PRICE",
                          "symbol": "MNQ1!", "price": 28118.25})
    assert r.status_code == 410
    assert "display-only" in r.json()["detail"]
    assert market_feed._live_override["price"] is None  # tape untouched
    import asyncio
    async def _events():
        return [d async for d in client._db.signal_events.find({})]
    events = asyncio.new_event_loop().run_until_complete(_events())
    assert any(e.get("status") == 410 and e.get("action") == "PRICE"
               for e in events)


def test_price_bad_secret_still_401_first(client):
    r = client.post("/api/signals/tradingview",
                    json={"secret": "wrong", "action": "PRICE", "price": 1})
    assert r.status_code == 401


def test_data_mode_ingest_string_honest(client):
    r = client.get("/api/market/data-mode").json()
    assert r["price_tape_ingestion"] == "disabled"
    assert "JSON body" in r["ingest"] and "display-only" in r["ingest"]


def test_massive_scaffold_disabled_by_default(monkeypatch):
    monkeypatch.delenv("MASSIVE_FEED_ENABLED", raising=False)
    monkeypatch.delenv("MASSIVE_API_KEY", raising=False)
    st = massive_feed.status()
    assert st["enabled"] is False and st["connected"] is False
    assert st["state"] == "disabled" and st["key_configured"] is False
    assert massive_feed.start()["started"] is False
    assert massive_feed.apply_print(
        {"price": 28118.25, "timestamp": time.time()}) is False


def test_massive_normalize_print_strict():
    now = time.time()
    p = massive_feed.normalize_print({"price": 28118.25, "timestamp": now * 1000})
    assert p["source"] == "massive:live" and abs(p["as_of"] - now) < 1
    for bad in ({"price": 0, "timestamp": now}, {"price": -1, "timestamp": now},
                {"price": float("nan"), "timestamp": now},
                {"price": 100, "timestamp": 0}, {"price": "x", "timestamp": now},
                {}):
        assert massive_feed.normalize_print(bad) is None


def test_front_month_code():
    assert massive_feed.front_month_code(2026, 12) == "MNQZ6"
    assert massive_feed.front_month_code(2027, 1) == "MNQH7"
    assert massive_feed.front_month_code(2027, 5) == "MNQM7"
