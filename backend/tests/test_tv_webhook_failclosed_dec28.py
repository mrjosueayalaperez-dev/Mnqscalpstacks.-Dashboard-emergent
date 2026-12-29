"""Dec 28, 2026 TV audit: webhook gate must fail closed on malformed
numbers. Paper only; pure helpers, no bridge, no orders."""
import os, pathlib, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tv_paper_execution import handle_tv_paper_webhook, verify_secret

ENV = {"TV_PAPER_WEBHOOK_SECRET": "s3cret-test",
       "TV_PAPER_EXECUTION_ARMED": "true"}
BRIDGE = {"paper": {"position": {"qty": 0}},
          "risk": {"daily_pnl": 0.0}}
NOW = 1798460060

def ev(**kw):
    e = {"secret": "s3cret-test", "action": "BUY", "symbol": "MNQ1!",
         "qty": 1, "event_id": "evt-audit", "entry": 28200.0,
         "stop": 28150.0, "tp1": 28250.0, "ts": NOW - 60}
    e.update(kw); return e

def reason(**kw):
    code, p = handle_tv_paper_webhook(ev(**kw), ENV, BRIDGE, now_ts=NOW)
    return code, p.get("decision"), p.get("reason")

def test_nan_ts_rejected_not_qualified():
    assert reason(ts=float("nan"))[2] == "TS_REQUIRED"

def test_missing_ts_rejected_even_without_now_ts():
    e = ev(); del e["ts"]
    code, p = handle_tv_paper_webhook(e, ENV, BRIDGE)
    assert p["reason"] == "TS_REQUIRED" and p["executed"] is False

def test_stale_and_future_rejected():
    assert reason(ts=NOW - 121)[2] == "STALE_EVENT"
    assert reason(ts=NOW + 121)[2] == "FUTURE_EVENT"

def test_qty_strictly_one():
    for bad in (1.9, "1", [1], True, float("nan"), 2, 0):
        assert reason(qty=bad)[2] == "QTY_MUST_BE_1_MNQ", bad

def test_levels_must_be_finite_numbers():
    for kw in (dict(entry=float("nan")), dict(entry=True, stop=0.5, tp1=2.0),
               dict(stop=float("inf")), dict(tp1="28250")):
        assert reason(**kw)[2] == "ENTRY_STOP_TP1_REQUIRED", kw

def test_daily_pnl_nan_is_unknown_bridge_state():
    b = {"paper": {"position": {"qty": 0}},
         "risk": {"daily_pnl": float("nan")}}
    code, p = handle_tv_paper_webhook(ev(), ENV, b, now_ts=NOW)
    assert p["reason"] == "BRIDGE_STATE_UNKNOWN" and p["executed"] is False

def test_secret_compare_never_raises_and_placeholder_rejected():
    assert verify_secret("sécret", "sécret") is True
    assert verify_secret(["x"], "x") is False
    code, p = handle_tv_paper_webhook(
        ev(secret="replace-me"),
        {"TV_PAPER_WEBHOOK_SECRET": "replace-me",
         "TV_PAPER_EXECUTION_ARMED": "true"}, BRIDGE, now_ts=NOW)
    assert code == 401

def test_phone_alert_says_not_tv_paper_fill():
    code, p = handle_tv_paper_webhook(ev(), ENV, BRIDGE, now_ts=NOW)
    assert p["decision"] == "QUALIFIED_PAPER"
    assert "not a TradingView Paper fill" in p["phone_alert"]["en"]

def test_legacy_route_pipeline_cannot_bypass_410():
    src = (pathlib.Path(__file__).resolve().parents[1]
           / "server.py").read_text()
    guard = src.index("must not route around the #119 410")
    ingest = src.index("Phase 2 pipeline ingest")
    assert guard < ingest
