"""Operator cockpit regression: state, candles, order safety, master controls."""
import os
import time

import httpx
import pytest

BASE = os.environ.get("REACT_APP_BACKEND_URL", "http://localhost:8001")
API = f"{BASE}/api"

# /operator/order and /operator/control/{action} are guarded server-side by
# require_write_key (X-API-Key vs the server's RETOOL_API_KEY, fails closed).
# Mirror the server: read the same env var here and present it on write calls
# and on the admin-gated operator reads (/operator/state, /operator/journal).
WRITE_KEY = os.environ.get("RETOOL_API_KEY", "")
WRITE_HEADERS = {"X-API-Key": WRITE_KEY} if WRITE_KEY else {}


def _require_write_key_for_live_target():
    """Guarded tests cannot run without the write key. Against a live server a
    missing key is a hard failure — the guard fails closed (401), so silently
    skipping would hide a real configuration problem. With no server reachable
    at all there is nothing to exercise, so skip (the suite's offline posture)."""
    if WRITE_KEY:
        return
    try:
        httpx.get(f"{API}/operator/state", timeout=3)
    except Exception:
        pytest.skip("no live operator server reachable and RETOOL_API_KEY unset")
    raise AssertionError(
        "RETOOL_API_KEY is not set in the test environment: /operator/order and "
        "/operator/control require the X-API-Key write key and fail closed "
        "without it. Export RETOOL_API_KEY matching the server under test."
    )


def _reset():
    httpx.post(f"{API}/operator/control/unkill", headers=WRITE_HEADERS, timeout=10)
    httpx.post(f"{API}/operator/control/resume", headers=WRITE_HEADERS, timeout=10)
    httpx.post(f"{API}/operator/control/reset_session", headers=WRITE_HEADERS, timeout=10)


def test_state_shape():
    _reset()
    r = httpx.get(f"{API}/operator/state", headers=WRITE_HEADERS, timeout=10)
    assert r.status_code == 200
    s = r.json()
    for k in ("connection", "balance", "daily_pnl", "daily_trades", "max_daily_loss",
             "max_daily_trades", "automation_paused", "kill_switch", "position",
             "session_seconds", "market_open", "cooldown_ms_remaining"):
        assert k in s, f"missing {k}"


def test_candles_have_indicators():
    r = httpx.get(f"{API}/operator/candles", params={"timeframe": "5m", "count": 30}, timeout=10)
    assert r.status_code == 200
    d = r.json()
    assert len(d["candles"]) == 30
    assert len(d["ema21"]) >= 1  # 30 candles is enough for ema21
    assert len(d["vwap"]) == 30
    assert d["last_close"] is not None
    # OHLC sanity
    c = d["candles"][0]
    assert c["high"] >= max(c["open"], c["close"])
    assert c["low"] <= min(c["open"], c["close"])


def test_order_flow_buy_then_close():
    _require_write_key_for_live_target()
    _reset()
    time.sleep(1.6)  # clear any cooldown left by other test files in the suite
    r1 = httpx.post(f"{API}/operator/order",
                    json={"action": "BUY", "symbol": "MNQ", "qty": 1, "order_type": "MARKET"},
                    headers=WRITE_HEADERS, timeout=10)
    assert r1.status_code == 200
    assert r1.json()["state"]["side"] == "LONG"

    # Immediate retry — cooldown
    r2 = httpx.post(f"{API}/operator/order",
                    json={"action": "BUY", "symbol": "MNQ", "qty": 1, "order_type": "MARKET"},
                    headers=WRITE_HEADERS, timeout=10)
    assert r2.status_code == 429

    time.sleep(1.7)
    r3 = httpx.post(f"{API}/operator/order",
                    json={"action": "CLOSE_LONG", "symbol": "MNQ", "qty": 1, "order_type": "MARKET"},
                    headers=WRITE_HEADERS, timeout=10)
    assert r3.status_code == 200
    assert r3.json()["state"]["side"] is None


def test_kill_switch_blocks_orders():
    _require_write_key_for_live_target()
    _reset()
    httpx.post(f"{API}/operator/control/kill", headers=WRITE_HEADERS, timeout=10)
    r = httpx.post(f"{API}/operator/order",
                   json={"action": "BUY", "symbol": "MNQ", "qty": 1, "order_type": "MARKET"},
                   headers=WRITE_HEADERS, timeout=10)
    assert r.status_code == 423
    httpx.post(f"{API}/operator/control/unkill", headers=WRITE_HEADERS, timeout=10)


def test_master_controls():
    _require_write_key_for_live_target()
    _reset()
    for act, key in [("pause", "automation_paused"),
                     ("resume", "automation_paused"),
                     ("kill", "kill_switch"),
                     ("unkill", "kill_switch"),
                     ("flatten", "position"),
                     ("reset_session", "action")]:
        r = httpx.post(f"{API}/operator/control/{act}", headers=WRITE_HEADERS, timeout=10)
        assert r.status_code == 200, f"{act} failed: {r.text}"
        assert r.json()["ok"] is True

    bad = httpx.post(f"{API}/operator/control/nonsense", headers=WRITE_HEADERS, timeout=10)
    assert bad.status_code == 400


def test_limit_requires_price():
    _require_write_key_for_live_target()
    _reset()
    time.sleep(1.7)
    r = httpx.post(f"{API}/operator/order",
                   json={"action": "BUY", "symbol": "MNQ", "qty": 1, "order_type": "LIMIT"},
                   headers=WRITE_HEADERS, timeout=10)
    assert r.status_code == 400


def test_journal_writes():
    _require_write_key_for_live_target()
    _reset()
    httpx.post(f"{API}/operator/order",
               json={"action": "BUY", "symbol": "MNQ", "qty": 1, "order_type": "MARKET"},
               headers=WRITE_HEADERS, timeout=10)
    r = httpx.get(f"{API}/operator/journal", params={"limit": 5}, headers=WRITE_HEADERS, timeout=10)
    assert r.status_code == 200
    entries = r.json()["entries"]
    assert len(entries) >= 1
    assert entries[0]["action"] in ("BUY", "FLATTEN_ALL", "CLOSE_LONG")
