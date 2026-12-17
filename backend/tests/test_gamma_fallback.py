import sys, os, asyncio
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import gamma_api
from gamma_context import flashalpha_levels, tradier_levels, solve_iv

FA = {"symbol": "QQQ", "as_of": "2026-12-17T00:20:09Z",
      "price": {"last": 639.03}, "volatility": {"atm_iv": 29.94},
      "exposure": {"net_gex": -4074777111, "gamma_flip": 657.75,
                   "call_wall": 650, "put_wall": 630, "regime": "negative_gamma"},
      "snapshot_as_of": {"captured_at": "2026-12-17T00:20:16Z", "delayed": True}}


def test_flashalpha_mapping_honest():
    lv = flashalpha_levels(FA, scale_to_nq=41.0)
    assert lv["status"] == "OK_DELAYED" and lv["trade_permission"] is False
    assert lv["call_wall"] == 650 and lv["put_wall"] == 630
    assert lv["regime"] == "SHORT_GAMMA" and lv["source"] == "flashalpha_free_summary"
    assert "previous-session" in lv["data_honesty"]
    assert lv["nq_estimate"]["call_wall"] == 650 * 41.0
    assert lv["expected_move"] > 0


def test_flashalpha_missing_no_data():
    lv = flashalpha_levels({"price": {"last": 1}, "exposure": {}})
    assert lv["status"] == "NO_DATA" and "call_wall" not in lv


def test_tradier_levels_iv_solved():
    spot = 600.0
    opts = []
    for strike in range(540, 661, 20):
        for cp, bid, ask in [("C", 12.0, 12.4), ("P", 11.0, 11.4)]:
            opts.append({"symbol": f"QQQ270115{cp}{strike*1000:08d}",
                         "open_interest": 5000, "bid": bid, "ask": ask, "last": bid})
    lv = tradier_levels(spot, opts, scale_to_nq=44.0)
    assert lv["status"] == "OK_DELAYED" and lv["source"] == "tradier_sandbox_chain"
    assert lv["trade_permission"] is False and "15-min delayed" in lv["data_honesty"]
    assert solve_iv(12.2, 600, 600, 0.08, True) > 0


def test_fallback_chain_cboe_blocked_flashalpha_ok(monkeypatch=None):
    async def boom(client): raise RuntimeError("403")
    async def ok(client):
        lv = flashalpha_levels(FA, scale_to_nq=41.0); lv["_mnq_price"] = 26200.0; return lv
    orig = gamma_api._SOURCES
    gamma_api._SOURCES = [("cboe", boom), ("flashalpha", ok)]
    gamma_api._cache.update(at=0.0, levels=None)
    try:
        lv = asyncio.run(gamma_api._fetch_levels())
    finally:
        gamma_api._SOURCES = orig
    assert lv["status"] == "OK_DELAYED" and lv["attempts"][0]["source"] == "cboe"
    assert lv["attempts"][-1] == {"source": "flashalpha", "result": "OK"}


def test_fallback_all_fail_no_data():
    async def boom(client): raise RuntimeError("403")
    orig = gamma_api._SOURCES
    gamma_api._SOURCES = [("cboe", boom), ("flashalpha", boom), ("tradier", boom)]
    gamma_api._cache.update(at=0.0, levels=None)
    try:
        lv = asyncio.run(gamma_api._fetch_levels())
    finally:
        gamma_api._SOURCES = orig
    assert lv["status"] == "NO_DATA" and len(lv["attempts"]) == 3
    assert "call_wall" not in lv and lv["trade_permission"] is False
