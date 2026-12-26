"""Audit Dec 26, 2026: A8/A9 full-cycle detail + TV gate fail-closed.

Defects pinned:
- A8 discrepancy_detail / A9 unverifiable_detail were computed from
  the last-5 capped records, hiding findings (Dec 25 live A8:
  640 CONFIRMED / 3 DISCREPANCY / 56 UNVERIFIABLE, detail hid 2).
- TV Paper gate accepted events with no ts (stale check bypassed;
  Pine sent no ts and no CLOSE), and unknown bridge state defaulted
  to flat/$0 past the -$600 / one-position gates.
Paper only; trade_permission False; can_place_orders False.
"""
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["MQCONNECT_KEYS_DIR"] = "/nonexistent-mqkeys-audit-dec26"

try:  # fastapi absent on the test VM; stub the import surface only
    import fastapi  # noqa: F401
except ImportError:
    import types
    _fa = types.ModuleType("fastapi")
    _fa.APIRouter = object
    _fa.Request = object
    _resp = types.ModuleType("fastapi.responses")
    _resp.JSONResponse = object
    _resp.Response = object
    sys.modules["fastapi"] = _fa
    sys.modules["fastapi.responses"] = _resp

from agent_context_api import build_agent_context  # noqa: E402
from tv_paper_execution import (  # noqa: E402
    evaluate_tv_paper_event, handle_tv_paper_webhook)

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 12, 17, 10, 35, tzinfo=ET)


def _bars(minutes=65):
    start = datetime(2026, 12, 17, 9, 30, tzinfo=ET)
    bars, price = [], 26800.0
    for i in range(minutes):
        price += 0.5 if i % 3 else -0.25
        bars.append({"time": int((start + timedelta(minutes=i)).timestamp()),
                     "open": price, "high": price + 1.0, "low": price - 1.0,
                     "close": price + 0.25, "volume": 100 + i})
    return bars


def _status():
    return {"risk": {"kill_switch": False, "automation_paused": True,
                     "daily_pnl": 0.0,
                     "strategy_b_paper_profile": {
                         "profile": "STRATEGY_B_PAPER", "qty": 1,
                         "risk_cap_dollars": 369.0}},
            "paper": {"position": {"qty": 0}}}


def test_a8_a9_detail_full_cycle_not_capped():
    ctx = build_agent_context(
        bars=_bars(), bars_fetched_at=NOW.timestamp(), status=_status(),
        journal=[], analyst_calls_today=0, now=NOW)
    agents = {a["agent_id"]: a for a in ctx["agents"]}
    a8 = agents["A8"]
    assert a8["record_count"] > 5 and len(a8["records"]) <= 5
    detail = a8["discrepancy_detail"]
    assert detail["detail_scope"] == "full_cycle"
    assert detail["discrepancies_total"] == \
        a8["classifications"].get("DISCREPANCY", 0)
    assert sum(detail["by_check"].values()) == detail["discrepancies_total"]
    a9 = agents["A9"]
    unv = a9["unverifiable_detail"]
    assert unv["detail_scope"] == "full_cycle"
    assert unv["unverifiable_total"] == \
        a9["classifications"].get("UNVERIFIABLE", 0)
    # A9 watch-only + nobody grants trade permission.
    assert a9["sentinel"]["mode"] == "WATCH_ONLY"
    assert a9["sentinel"]["trade_permission"] is False
    assert all(a["trade_permission"] is False for a in ctx["agents"])
    assert ctx["trade_permission"] is False
    # Nine reports, honestly unsigned without founder seeds.
    signed = ctx["signed_reports"]
    assert len(signed["reports"]) == 9
    assert signed["signed_count"] == 0
    assert signed["unsigned_count"] == 9


def _ev(**kw):
    e = {"action": "BUY", "symbol": "MNQ1!", "qty": 1,
         "entry": 28100.0, "stop": 28050.0, "tp1": 28200.0,
         "event_id": "e1", "ts": 1000.0}
    e.update(kw)
    return e


def _run(e, **kw):
    kw.setdefault("armed", True)
    kw.setdefault("daily_pnl", 0.0)
    kw.setdefault("open_qty", 0)
    kw.setdefault("now_ts", 1010.0)
    return evaluate_tv_paper_event(e, **kw)


def test_tv_missing_ts_rejected_not_stale_bypass():
    e = _ev()
    del e["ts"]
    assert _run(e)["reason"] == "TS_REQUIRED"
    assert _run(_ev(ts="1000"))["reason"] == "TS_REQUIRED"
    assert _run(_ev(ts=True))["reason"] == "TS_REQUIRED"


def test_tv_ms_ts_normalized_and_future_rejected():
    # Pine {{timenow}} is epoch ms (~1.7e12).
    assert _run(_ev(ts=1700000000000.0),
                now_ts=1700000010.0)["decision"] == "QUALIFIED_PAPER"
    assert _run(_ev(ts=2000.0))["reason"] == "FUTURE_EVENT"
    assert _run(_ev(ts=100.0))["reason"] == "STALE_EVENT"


def test_tv_unknown_bridge_state_fail_closed():
    env = {"TV_PAPER_WEBHOOK_SECRET": "s3cret-test",
           "TV_PAPER_EXECUTION_ARMED": "true"}
    e = _ev(secret="s3cret-test")
    for bridge in ({}, {"paper": {"position": {"qty": 0}}},
                   {"risk": {"daily_pnl": 0.0}},
                   {"paper": {"position": {"qty": None}},
                    "risk": {"daily_pnl": None}}):
        code, p = handle_tv_paper_webhook(e, env, bridge, now_ts=1010.0)
        assert code == 200 and p["reason"] == "BRIDGE_STATE_UNKNOWN"
        assert p["can_place_orders"] is False and p["executed"] is False


def test_pine_sends_close_and_ts_and_caps_risk():
    pine = open(os.path.join(os.path.dirname(__file__), "..", "..",
                             "pine", "MQ_StrategyB_TV_Paper_Alert.pine")
                ).read()
    assert '"action":"CLOSE"' in pine
    assert '"ts":{{timenow}}' in pine
    assert "maxval=184.5" in pine
    assert "FOUNDER_SETS_SECRET" in pine  # placeholder only, no secret
