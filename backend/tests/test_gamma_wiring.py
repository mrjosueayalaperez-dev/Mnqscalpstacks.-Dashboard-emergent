import sys, os, asyncio
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import gamma_api
from gamma_context import gamma_levels, agent_context, brief_due
from test_gamma_context import payload


def test_agent_context_supporting_only():
    lv = gamma_levels(payload(), scale_to_nq=44.0)
    ctx = agent_context(lv, mnq_price=26400.0)
    assert ctx["trade_permission"] is False and ctx["supporting_only"]
    assert ctx["agent_roles"] == ["A6_MARKET_STRUCTURE", "A7_CROSS_MARKET"]
    assert ctx["nq_call_wall"] == lv["nq_estimate"]["call_wall"]


def test_agent_context_no_data_honest():
    ctx = agent_context({"status": "NO_DATA"})
    assert ctx["status"] == "NO_DATA" and ctx["trade_permission"] is False
    assert "nq_call_wall" not in ctx


def test_brief_due_730_weekday_only():
    et = ZoneInfo("America/New_York")
    assert brief_due(datetime(2026, 12, 17, 7, 30, tzinfo=et))       # Thu
    assert not brief_due(datetime(2026, 12, 17, 7, 29, tzinfo=et))
    assert not brief_due(datetime(2026, 12, 19, 7, 30, tzinfo=et))   # Sat


def test_route_no_data_when_cboe_blocked(monkeypatch=None):
    # Simulate CBOE block: fetch raises -> honest NO_DATA, never fabricated.
    async def boom(*a, **k):
        raise RuntimeError("403 blocked")
    orig = gamma_api.httpx.AsyncClient
    class FakeClient:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        get = staticmethod(boom)
    gamma_api.httpx.AsyncClient = FakeClient
    gamma_api._cache.update(at=0.0, levels=None)
    try:
        levels = asyncio.run(gamma_api._fetch_levels())
    finally:
        gamma_api.httpx.AsyncClient = orig
    assert levels["status"] == "NO_DATA" and levels["trade_permission"] is False
    assert "call_wall" not in levels
