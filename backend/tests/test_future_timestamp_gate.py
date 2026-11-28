"""DR-27 — the future-timestamp gate (Nov 28, 2026).

Zelator's finding, confirmed against the frozen source: the freshness
gate compared only AGE (received - data), so a data timestamp in the
future produced a negative age, passed as "fresh", and — once
journaled — advanced the ordering watermark (a MAX over the journal),
making later honest events read as out-of-order.

The gate: a data timestamp ahead of receipt by more than
``max_future_skew_seconds`` (default 120 — derivation at the constant
in signal_pipeline.py) is rejected as FUTURE_DATA. The rejection is
preserved in the store's AUDIT table, never the journal, so it cannot
feed the watermark — the same treatment as an out-of-order rejection.

Negative tests, as the finding required — not just successful paths.
Offline, deterministic (the acceptance suite's builders; receipt time
pinned explicitly on every event).
"""

import importlib.util
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")  # never contacted

import signal_pipeline as sp  # noqa: E402


def _load(name, filename):
    path = os.path.join(os.path.dirname(__file__), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


acc = _load("pb_acceptance_for_dr27", "test_paper_bridge_acceptance.py")


def _pipe(tmp_path, now):
    store = sp.SignalStore(str(tmp_path / "signals.db"))
    return sp.SignalPipeline(store, now_fn=lambda: now), store


def _b_event(bars, received_dt):
    ev = acc._b_event(bars)
    ev["received_at"] = received_dt.isoformat()
    return ev


def _shift_bars(bars, seconds):
    # The fixture bars carry epoch-seconds timestamps.
    return [dict(b, time=b["time"] + seconds) for b in bars]


def _assert_future_rejection(out, store):
    assert out["status"] == "REJECTED"
    assert out["audit_recorded"] is True
    rec = out["record"]
    cls = rec["classification"]
    assert cls["qualification_status"] == "rejected"
    assert cls["classification"] == "NO_TRADE"
    assert cls["rejection_status"] == "FUTURE_DATA"
    # preserved in the audit trail...
    audits = store.get_rejections()
    assert any(r["classification"]["rejection_status"] == "FUTURE_DATA"
               for r in audits)
    # ...and NEVER journaled: the journal is what feeds the watermark.
    assert store.get_by_idempotency_key(rec["idempotency_key"]) is None
    return rec


# -- the finding itself ------------------------------------------------------

def test_future_one_hour_rejected(tmp_path):
    bars = acc._long_fixture()
    data_dt = acc._last_dt(bars)
    pipe, store = _pipe(tmp_path, data_dt + timedelta(seconds=30))
    out = pipe.process_event(_b_event(bars, data_dt - timedelta(hours=1)))
    _assert_future_rejection(out, store)


def test_future_one_second_beyond_allowance_rejected(tmp_path):
    bars = acc._long_fixture()
    data_dt = acc._last_dt(bars)
    pipe, store = _pipe(tmp_path, data_dt + timedelta(seconds=30))
    out = pipe.process_event(
        _b_event(bars, data_dt - timedelta(seconds=121)))
    _assert_future_rejection(out, store)


def test_strategy_a_future_bar_rejected(tmp_path):
    ev = acc._a_event()
    # The fixture's bar_time is epoch seconds.
    bar_dt = datetime.fromtimestamp(ev["alert"]["bar_time"],
                                    tz=timezone.utc)
    now = bar_dt - timedelta(hours=1)
    pipe, store = _pipe(tmp_path, now)
    out = pipe.process_event(ev)
    _assert_future_rejection(out, store)


# -- the boundary: at or inside the allowance, the event proceeds ------------

def test_future_exactly_at_allowance_proceeds(tmp_path):
    bars = acc._long_fixture()
    data_dt = acc._last_dt(bars)
    pipe, store = _pipe(tmp_path, data_dt + timedelta(seconds=30))
    out = pipe.process_event(
        _b_event(bars, data_dt - timedelta(seconds=120)))
    assert out["status"] == "RECORDED"
    assert out["record"]["classification"]["rejection_status"] is None


def test_future_within_allowance_proceeds(tmp_path):
    bars = acc._long_fixture()
    data_dt = acc._last_dt(bars)
    pipe, store = _pipe(tmp_path, data_dt + timedelta(seconds=30))
    out = pipe.process_event(
        _b_event(bars, data_dt - timedelta(seconds=30)))
    assert out["status"] == "RECORDED"


# -- the poisoning proof: the watermark does not move --------------------------

def test_future_event_cannot_poison_watermark(tmp_path):
    bars = acc._long_fixture()
    data_dt = acc._last_dt(bars)
    receipt = data_dt + timedelta(seconds=30)
    pipe, store = _pipe(tmp_path, receipt)

    # An honest event journals and sets the watermark.
    out1 = pipe.process_event(_b_event(bars, receipt))
    assert out1["status"] == "RECORDED"
    rec1 = out1["record"]
    wm_before = store.watermark(
        rec1["strategy_id"], rec1["instrument"], rec1["timeframe"])
    assert wm_before == rec1["data_timestamp"]

    # A future-dated event (a different, later candle) is rejected...
    future_bars = _shift_bars(bars, 3600)
    out_f = pipe.process_event(_b_event(future_bars, receipt))
    _assert_future_rejection(out_f, store)

    # ...and the watermark is exactly where the honest event left it.
    wm_after = store.watermark(
        rec1["strategy_id"], rec1["instrument"], rec1["timeframe"])
    assert wm_after == wm_before

    # The next honest event (one minute after the first) processes
    # normally — it is NOT out-of-order against a poisoned watermark.
    next_bars = _shift_bars(bars, 60)
    out2 = pipe.process_event(
        _b_event(next_bars, receipt + timedelta(seconds=60)))
    assert out2["status"] == "RECORDED"
    assert out2["record"]["classification"]["rejection_status"] is None
