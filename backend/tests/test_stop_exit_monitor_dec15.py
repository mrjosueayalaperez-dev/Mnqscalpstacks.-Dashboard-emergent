"""Dec 15, 2026 paper stop failure — regression tests.

LONG 26469.5 stop 26412 sat open at market 26244, unrealized $0:
bracket exits only ran on TradingView PRICE alerts, canonical
pipeline records returned before that handling, and no background
loop fed prices to the bridge. Pins:
- pipeline ingest feeds the record price to bridge.on_price BEFORE
  execute_record, and surfaces a fired exit;
- a real bridge position stops out via a pipeline record price;
- unrealized PnL marks to market on a non-exit price;
- exit_monitor_price rejects stale/old/zero snapshots.
Paper only.
"""
import importlib.util
import os
import sys
import time
from datetime import timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import market_feed as mf
import pipeline_ingest as pi


def _load(name, filename):
    path = os.path.join(os.path.dirname(__file__), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


acc = _load("pb_acceptance_for_stop_exit",
            "test_paper_bridge_acceptance.py")


class _StubPipe:
    def __init__(self, rec):
        self._rec = rec

    def process_event(self, event):
        return {"status": "RECORDED", "record": self._rec}


def _rec(price, ts="2026-12-15T19:55:00+00:00"):
    return {"signal_id": "stop-test", "strategy_id": "STRATEGY_B",
            "market_state": {"price": price},
            "data_timestamp": ts,
            "classification": {}}


def test_ingest_feeds_price_before_execute_and_surfaces_exit():
    calls = []

    class Bridge:
        def on_price(self, price, ts=None):
            calls.append(("on_price", price, ts))
            return {"exit_reason": "STOP_LOSS", "fill_price": 26412.0,
                    "exit_pnl": -115.0}

        def execute_record(self, rec):
            calls.append(("execute",))
            return {"status": "REJECTED", "reason": "NOT_QUALIFIED"}

    out = pi.ingest_pipeline_event(
        {"event_kind": "strategy_b"}, Bridge(),
        pipeline=_StubPipe(_rec(26244.0)))
    assert calls[0][0] == "on_price" and calls[0][1] == 26244.0
    assert calls[1] == ("execute",)
    assert out["exit"] == {"reason": "STOP_LOSS",
                           "fill_price": 26412.0, "pnl": -115.0}


def test_real_position_stops_out_via_pipeline_price(tmp_path):
    h = acc.Harness(tmp_path)
    try:
        bars = acc._long_fixture()
        pipe = h.pipeline_at(
            acc._last_dt(bars) + timedelta(seconds=30))
        h.bridge.set_automation_paused(False)
        out = pi.ingest_pipeline_event(
            acc._b_event(bars), h.bridge, pipeline=pipe)
        assert out["bridge_status"] == "EXECUTED"
        pos = h.bridge.server._operator_state["position"]
        assert pos["side"] == "LONG" and pos["sl_price"] is not None
        # Mark-to-market on a non-exit price (was hard $0).
        h.bridge.on_price(pos["avg_entry"] + 10.0)
        pos = h.bridge.server._operator_state["position"]
        assert pos["unrealized_pnl"] == 20.0  # 10 pts x $2 x qty 1
        # Next pipeline record below the stop closes it.
        out = pi.ingest_pipeline_event(
            {"event_kind": "strategy_b"}, h.bridge,
            pipeline=_StubPipe(_rec(pos["sl_price"] - 5.0)))
        assert out["exit"]["reason"] == "STOP_LOSS"
        assert out["exit"]["fill_price"] == pos["sl_price"]
        assert h.bridge.server._operator_state["position"]["side"] \
            is None
    finally:
        h.close()


def test_exit_monitor_price_freshness_guard():
    now = time.time()
    fresh = {"price": 26244.0, "stale": False, "fetched_at": now}
    assert mf.exit_monitor_price(fresh, now=now) == 26244.0
    assert mf.exit_monitor_price(
        {**fresh, "stale": True}, now=now) is None
    assert mf.exit_monitor_price(
        {**fresh, "fetched_at": now - 600}, now=now) is None
    assert mf.exit_monitor_price(
        {**fresh, "price": 0}, now=now) is None
