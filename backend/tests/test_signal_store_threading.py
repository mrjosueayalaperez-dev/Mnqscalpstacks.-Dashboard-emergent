"""SignalStore / SignalPipeline cross-thread regression + concurrency tests.

Production defect (Dec 3–4, 2026, Render logs):

    sqlite3.ProgrammingError: SQLite objects created in a thread can
    only be used in that same thread.

Anchors: backend/server.py:1411 (the TradingView route runs
``ingest_pipeline_event`` via ``asyncio.to_thread``),
backend/pipeline_ingest.py:88 (``pipe.process_event(event)``),
backend/signal_pipeline.py:143 (a ``self._conn.execute`` inside
``SignalStore.get_by_idempotency_key``).

Root cause: ``pipeline_ingest.get_pipeline()`` builds ONE process-wide
``SignalStore`` whose ``sqlite3.connect()`` ran on whichever worker
thread happened to serve the first canonical alert. ``asyncio.to_thread``
dispatches later requests across the event loop's ThreadPoolExecutor,
so a later ingest landing on a DIFFERENT worker thread touched a
thread-affine connection and raised. Under light, strictly serialized
traffic the pool keeps reusing the one hot worker thread, which is why
production ingestion succeeded most of the time and failed only when a
second executor thread picked up an ingest call.

The correction follows the codebase's own DR-26 pattern (paper_bridge):
``check_same_thread=False`` plus an RLock serializing every connection
operation in the store, and a pipeline-level lock making the
idempotency-check → watermark-check → persist sequence atomic.

These tests assert the CORRECT behavior. On the pre-fix code the three
``test_repro_*`` tests fail with the production ProgrammingError; the
concurrency tests fail with the same error (or with lost/racing
writes). Fixtures only — temp SQLite files, no network, no Mongo.
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import signal_pipeline as sp

T0 = (1_700_000_000 // 900) * 900  # aligned to a 15m bucket boundary
EXITS = "PAPER: exit on close back through the boundary"
BIG_AGE = 10 ** 9  # freshness gate effectively off: ordering is the subject


def _bar(t, o, h, l, c, v=100):
    return {"time": t, "open": o, "high": h, "low": l, "close": c, "volume": v}


def _flat_bars(base, price=107.0, n=40):
    return [_bar(base + i * 60, price, price + 0.4, price - 0.4, price, 100)
            for i in range(n)]


def _b_event(bars, **over):
    ev = dict(
        event_kind="strategy_b",
        contract="MNQZ6",
        data_provider="FIXTURE — synthetic bars, no live feed",
        data_source="test_fixture",
        bars_1m=bars,
        range_high=130,
        range_low=85,
        risk_limit_dollars=500,
        candle_closed=True, exit_conditions=EXITS,
        approved=True,
    )
    ev.update(over)
    return ev


def _pipeline(tmp_path, name="signals.db", **kw):
    store = sp.SignalStore(str(tmp_path / name))
    kw.setdefault("max_data_age_seconds", BIG_AGE)
    return sp.SignalPipeline(store, **kw), store


def _run_in_thread(fn):
    """Run fn() on ONE fresh worker thread; re-raise whatever it raises."""
    with ThreadPoolExecutor(max_workers=1) as ex:
        return ex.submit(fn).result()


# --- Reproduction: the production call patterns ----------------------------

def test_repro_store_created_on_main_thread_used_from_worker(tmp_path):
    """Store-level reproduction: connection created here, used from a
    worker thread — the exact thread-affinity violation from the logs
    (signal_pipeline.py:143 is one of the executes exercised below)."""
    pipe, store = _pipeline(tmp_path)
    bars = _flat_bars(T0)
    out = pipe.process_event(_b_event(bars, source_event_id="repro-seed"))
    assert out["status"] == "RECORDED"

    def worker():
        return (
            store.count(),
            store.get_by_idempotency_key(out["record"]["idempotency_key"]),
            store.watermark("STRATEGY_B", "MNQ", "1m"),
            store.latest_qualified("STRATEGY_B", "MNQ", "1m"),
            store.rejection_count(),
        )

    count, rec, watermark, latest, rejections = _run_in_thread(worker)
    assert count == 1
    assert rec is not None and rec["signal_id"] == out["record"]["signal_id"]
    assert watermark is not None
    assert latest is None  # flat bars are NO_TRADE, never qualified
    assert rejections == 0


def test_repro_pipeline_process_event_via_asyncio_to_thread(tmp_path):
    """The server.py:1411 pattern verbatim: the pipeline/store are
    created on the event-loop (main) thread, the event is processed
    inside ``asyncio.to_thread`` on an executor worker thread."""
    pipe, store = _pipeline(tmp_path)
    bars = _flat_bars(T0)

    async def main():
        return await asyncio.to_thread(
            pipe.process_event, _b_event(bars, source_event_id="repro-tt"))

    out = asyncio.run(main())
    assert out["status"] == "RECORDED"
    assert store.count() == 1


def test_repro_singleton_created_in_one_worker_used_from_another(tmp_path):
    """The pipeline_ingest.get_pipeline() pattern: the singleton store
    is constructed inside one executor worker (first alert), then a
    later alert is served by a DIFFERENT executor worker."""
    holder = {}

    def create():
        pipe, store = _pipeline(tmp_path)
        holder["pipe"], holder["store"] = pipe, store

    _run_in_thread(create)  # worker thread A constructs the store
    bars = _flat_bars(T0)
    out = _run_in_thread(lambda: holder["pipe"].process_event(
        _b_event(bars, source_event_id="repro-singleton")))  # worker B
    assert out["status"] == "RECORDED"
    assert holder["store"].count() == 1


# --- Concurrency battery ----------------------------------------------------

def test_concurrent_distinct_events_all_journaled_exactly_once(tmp_path):
    pipe, store = _pipeline(tmp_path)
    n_threads, per_thread = 8, 6
    barrier = threading.Barrier(n_threads)
    errors = []

    def worker(tid):
        try:
            barrier.wait(timeout=10)
            for k in range(per_thread):
                # Same candle for every event: equal timestamps are
                # governed by idempotency, never by the ordering guard,
                # so all distinct-key events journal in ANY processing
                # order (events with differing candles would race the
                # watermark by design — that case has its own test).
                out = pipe.process_event(_b_event(
                    _flat_bars(T0), source_event_id=f"conc-{tid}-{k}"))
                assert out["status"] == "RECORDED", out
        except Exception as exc:  # collected, asserted below
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(t,)) for t in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not errors, errors
    assert store.count() == n_threads * per_thread
    assert store.rejection_count() == 0


def test_concurrent_duplicate_event_journaled_exactly_once(tmp_path):
    pipe, store = _pipeline(tmp_path)
    bars = _flat_bars(T0)
    event = _b_event(bars, source_event_id="dup-race")
    n = 10
    barrier = threading.Barrier(n)
    outcomes, errors = [], []
    lock = threading.Lock()

    def worker():
        try:
            barrier.wait(timeout=10)
            out = pipe.process_event(dict(event))
            with lock:
                outcomes.append(out["status"])
        except Exception as exc:
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not errors, errors
    assert outcomes.count("RECORDED") == 1
    assert outcomes.count("DUPLICATE") == n - 1
    assert store.count() == 1


def test_concurrent_out_of_order_events_audited_journal_untouched(tmp_path):
    pipe, store = _pipeline(tmp_path)
    late = _flat_bars(T0 + 10 * 3600)
    out = pipe.process_event(_b_event(late, source_event_id="ooo-anchor"))
    assert out["status"] == "RECORDED"
    watermark_before = store.watermark("STRATEGY_B", "MNQ", "1m")

    n = 6
    barrier = threading.Barrier(n)
    outcomes, errors = [], []
    lock = threading.Lock()

    def worker(k):
        try:
            barrier.wait(timeout=10)
            old = _flat_bars(T0 + k * 60)  # candles far behind the watermark
            out = pipe.process_event(_b_event(old, source_event_id=f"ooo-{k}"))
            with lock:
                outcomes.append(out["status"])
        except Exception as exc:
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=worker, args=(k,)) for k in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not errors, errors
    assert outcomes == ["REJECTED"] * n
    assert store.count() == 1  # journal untouched by out-of-order events
    assert store.rejection_count() == n  # every one preserved in the audit
    assert store.watermark("STRATEGY_B", "MNQ", "1m") == watermark_before


def test_watermark_is_true_max_over_journal_after_concurrent_load(tmp_path):
    pipe, store = _pipeline(tmp_path)
    n = 12
    bases = [T0 + k * 3600 for k in range(n)]
    barrier = threading.Barrier(n)
    errors = []

    def worker(k):
        try:
            barrier.wait(timeout=10)
            pipe.process_event(_b_event(
                _flat_bars(bases[k]), source_event_id=f"wm-{k}"))
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(k,)) for k in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not errors, errors
    # Every submission is accounted for exactly once: journal or audit.
    assert store.count() + store.rejection_count() == n
    # Independently recompute the watermark from the raw journal rows.
    raw = sqlite3.connect(str(tmp_path / "signals.db"))
    rows = raw.execute("SELECT record_json FROM signal_records").fetchall()
    raw.close()
    journaled_ts = []
    for (payload,) in rows:
        rec = json.loads(payload)  # raises if any row is corrupt/partial
        journaled_ts.append(
            (rec.get("market_state") or {}).get("candle_timestamp"))
    expected = max(journaled_ts)
    assert store.watermark("STRATEGY_B", "MNQ", "1m") == expected


def test_concurrent_reads_and_writes_no_errors(tmp_path):
    pipe, store = _pipeline(tmp_path)
    stop = threading.Event()
    errors = []

    def reader():
        try:
            while not stop.is_set():
                store.count()
                store.watermark("STRATEGY_B", "MNQ", "1m")
                store.latest_qualified("STRATEGY_B", "MNQ", "1m")
                store.get_rejections()
                store.rejection_count()
        except Exception as exc:
            errors.append(exc)

    def writer(wid):
        try:
            for k in range(8):
                base = T0 + (wid * 8 + k) * 3600
                pipe.process_event(_b_event(
                    _flat_bars(base), source_event_id=f"rw-{wid}-{k}"))
        except Exception as exc:
            errors.append(exc)

    readers = [threading.Thread(target=reader) for _ in range(3)]
    writers = [threading.Thread(target=writer, args=(w,)) for w in range(4)]
    for t in readers:
        t.start()
    for t in writers:
        t.start()
    for t in writers:
        t.join(timeout=60)
    stop.set()
    for t in readers:
        t.join(timeout=60)
    assert not errors, errors
    assert store.count() + store.rejection_count() == 32


def test_store_restart_recovers_and_accepts_cross_thread_writes(tmp_path):
    pipe, store = _pipeline(tmp_path)
    for k in range(3):
        out = pipe.process_event(_b_event(
            _flat_bars(T0 + k * 3600), source_event_id=f"restart-{k}"))
        assert out["status"] == "RECORDED"
    watermark_before = store.watermark("STRATEGY_B", "MNQ", "1m")
    store.close()

    def reopen_and_write():
        store2 = sp.SignalStore(str(tmp_path / "signals.db"))
        pipe2 = sp.SignalPipeline(store2, max_data_age_seconds=BIG_AGE)
        assert store2.count() == 3
        assert store2.watermark("STRATEGY_B", "MNQ", "1m") == watermark_before
        out = pipe2.process_event(_b_event(
            _flat_bars(T0 + 5 * 3600), source_event_id="restart-new"))
        assert out["status"] == "RECORDED"
        assert store2.count() == 4
        store2.close()

    _run_in_thread(reopen_and_write)


def test_no_partial_or_corrupt_records_after_concurrent_load(tmp_path):
    pipe, store = _pipeline(tmp_path)
    n_threads, per_thread = 6, 5
    errors = []

    def worker(tid):
        try:
            for k in range(per_thread):
                base = T0 + (tid * per_thread + k) * 3600
                pipe.process_event(_b_event(
                    _flat_bars(base), source_event_id=f"atomic-{tid}-{k}"))
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(t,)) for t in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not errors, errors

    raw = sqlite3.connect(str(tmp_path / "signals.db"))
    rows = raw.execute(
        "SELECT idempotency_key, signal_id, record_json FROM signal_records"
    ).fetchall()
    raw.close()
    journaled = store.count()
    audited = store.rejection_count()
    assert len(rows) == journaled
    assert journaled + audited == n_threads * per_thread
    for key, signal_id, payload in rows:
        rec = json.loads(payload)  # any torn write raises here
        assert rec["idempotency_key"] == key
        assert rec["signal_id"] == signal_id
        assert rec["classification"]["classification"] in (
            "LONG", "SHORT", "NO_TRADE")
