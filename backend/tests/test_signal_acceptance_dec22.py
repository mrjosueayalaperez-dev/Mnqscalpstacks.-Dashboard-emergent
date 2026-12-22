"""Signal pipeline acceptance package (founder Dec 22, 2026).

Consolidates Zelator's seven SIM/PAPER scenarios into one traceable suite:
valid simulated signal end-to-end, invalid webhook auth, duplicate,
stale/replayed, incomplete candle, webhook/persistence failure, and
recovery after restart. Plus INNER/OUTER boundary tiers and MTF
conformance pins. Fixtures only: no network, no Mongo, no broker, no
order is ever created (order_created is asserted False throughout).
Plain-runner and pytest compatible (no fixtures).
"""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import signal_pipeline as sp
import strategy_engine as eng

ET = ZoneInfo("America/New_York")
T0 = (1_700_000_000 // 900) * 900
EXITS = "PAPER: exit on close back through the boundary"
SERVER_SRC = pathlib.Path(__file__).resolve().parents[1].joinpath(
    "server.py").read_text()


def _bar(t, o, h, l, c, v=100):
    return {"time": t, "open": o, "high": h, "low": l, "close": c,
            "volume": v}


def _long_fixture():
    bars, i = [], 0

    def add(o, h, l, c, v):
        nonlocal i
        bars.append(_bar(T0 + i * 60, o, h, l, c, v))
        i += 1

    p = 118.0
    for _ in range(45):
        o = p; c = p - 18 / 45; add(o, o + 0.3, c - 0.3, c, 50); p = c
    for k in range(45):
        o = 99.0; c = 99.0 + (0.2 if k % 2 else -0.2)
        add(o, max(o, c) + 0.3, min(o, c) - 0.3, c, 200)
    p = 100.0
    for _ in range(15):
        o = p; c = p - 8 / 15; add(o, o + 0.3, c - 0.3, c, 300); p = c
    p = 91.0
    for k in range(15):
        o = p; c = p + 13 / 15
        add(o, c + 0.3, 85.0 if k == 0 else o - 0.3, c, 400); p = c
    return bars


def _event(bars, **over):
    ev = dict(event_kind="strategy_b", contract="MNQZ6",
              data_provider="FIXTURE — synthetic bars, no live feed",
              data_source="acceptance_fixture", bars_1m=bars,
              range_high=130, range_low=85, risk_limit_dollars=369,
              candle_closed=True, exit_conditions=EXITS, approved=True,
              source_event_id="acceptance-dec22-001")
    ev.update(over)
    return ev


def _pipe(bars, db_path, age_seconds=30):
    store = sp.SignalStore(db_path)
    now = datetime.fromtimestamp(bars[-1]["time"], tz=timezone.utc) \
        + timedelta(seconds=age_seconds)
    return sp.SignalPipeline(store, now_fn=lambda: now), store


def _tmpdb():
    return os.path.join(tempfile.mkdtemp(), "signals.db")


# 1 — Valid simulated signal, traced end to end -----------------------------

def test_1_valid_simulated_signal_traced_no_order():
    bars = _long_fixture()
    pipe, store = _pipe(bars, _tmpdb())
    out = pipe.process_event(_event(bars))
    assert out["status"] == "RECORDED" and out["created"] is True
    assert out["order_created"] is False
    rec = out["record"]
    # One identity through receipt -> journal -> read-back.
    assert rec["signal_id"] and rec["idempotency_key"]
    assert rec["source_event_id"] == "acceptance-dec22-001"
    back = store.get_by_idempotency_key(rec["idempotency_key"])
    assert back["signal_id"] == rec["signal_id"]
    assert rec["classification"]["classification"] == "LONG"
    assert rec["classification"]["qualification_status"] == "qualified"
    assert rec["risk"]["quantity"] is None  # signal != order/fill
    assert store.count() == 1


# 2 — Invalid webhook authentication ---------------------------------------
# Deployed-route behavior is pinned by source order (auth before any
# 410/pipeline path) plus the existing TestClient suite
# (test_lawful_feed_dec20: bad secret -> 401 first, valid PRICE -> 410).

def test_2_webhook_auth_before_410_and_pipeline():
    primary = SERVER_SRC[SERVER_SRC.index('"/signals/tradingview"'):]
    assert primary.index("_verify_webhook_secret") < \
        primary.index('action == "PRICE"')
    assert primary.index("_verify_webhook_secret") < \
        primary.index('action in ("BUY", "SELL", "CLOSE")')
    assert primary.index('action in ("BUY", "SELL", "CLOSE")') < \
        primary.index("Phase 2 pipeline ingest")
    # Fail closed: unset secret 503, mismatch 401, constant-time compare.
    assert "status_code=503" in SERVER_SRC
    assert "status_code=401" in SERVER_SRC
    assert "hmac.compare_digest" in SERVER_SRC


# 3 — Duplicate delivery ----------------------------------------------------

def test_3_duplicate_creates_nothing():
    bars = _long_fixture()
    pipe, store = _pipe(bars, _tmpdb())
    first = pipe.process_event(_event(bars))
    second = pipe.process_event(_event(bars))
    assert second["status"] == "DUPLICATE"
    assert second["created"] is False and second["order_created"] is False
    assert second["record"]["signal_id"] == first["record"]["signal_id"]
    assert store.count() == 1


# 4 — Stale / replayed event ------------------------------------------------

def test_4_stale_and_out_of_order_rejected():
    bars = _long_fixture()
    pipe, store = _pipe(bars, _tmpdb(), age_seconds=3600)
    out = pipe.process_event(_event(bars))
    assert out["record"]["classification"]["classification"] == "NO_TRADE"
    assert out["record"]["classification"]["rejection_status"] == "STALE_DATA"
    assert out["order_created"] is False
    # Replay of an older candle after a newer one: audit, never journal.
    pipe2, store2 = _pipe(bars, _tmpdb())
    pipe2.process_event(_event(bars))
    older = bars[:-15]
    out2 = pipe2.process_event(_event(
        older, source_event_id="acceptance-dec22-old"))
    assert out2["record"]["classification"]["rejection_status"] == \
        "OUT_OF_ORDER"
    assert store2.count() == 1


# 5 — Incomplete candle -----------------------------------------------------

def test_5_open_candle_never_qualifies():
    bars = _long_fixture()
    pipe, _ = _pipe(bars, _tmpdb())
    out = pipe.process_event(_event(bars, candle_closed=False))
    assert out["record"]["classification"]["rejection_status"] == \
        "OPEN_CANDLE"
    assert out["order_created"] is False


# 6 — Webhook / persistence failure fails closed ----------------------------

def test_6_persistence_failure_fails_closed():
    bars = _long_fixture()

    class _FailingStore:
        def get_by_idempotency_key(self, key):
            return None

        def put(self, rec):
            raise sp.PersistenceError("disk gone")

        def count(self):
            return 0

    now = datetime.fromtimestamp(bars[-1]["time"], tz=timezone.utc) \
        + timedelta(seconds=30)
    pipe = sp.SignalPipeline(_FailingStore(), now_fn=lambda: now)
    try:
        pipe.process_event(_event(bars))
    except sp.PipelinePersistenceError as exc:
        assert exc.record["persistence_status"] == "PERSISTENCE_FAILED"
    else:
        raise AssertionError("persistence failure must raise, not swallow")


# 7 — Recovery after restart ------------------------------------------------

def test_7_restart_preserves_idempotency_and_watermark():
    bars = _long_fixture()
    db = _tmpdb()
    pipe, _ = _pipe(bars, db)
    first = pipe.process_event(_event(bars))
    # New pipeline + store objects on the same file = process restart.
    pipe2, store2 = _pipe(bars, db)
    again = pipe2.process_event(_event(bars))
    assert again["status"] == "DUPLICATE"
    assert again["record"]["signal_id"] == first["record"]["signal_id"]
    assert store2.count() == 1


# INNER / OUTER tiers --------------------------------------------------------

def _slot_bars(start_et, slot_closes):
    bars = []
    t0 = int(start_et.timestamp())
    for s_idx, close in enumerate(slot_closes):
        for m in range(15):
            i = s_idx * 15 + m
            bars.append({"time": t0 + i * 60, "open": close,
                         "high": close + 2, "low": close - 2,
                         "close": close, "volume": 10})
    return bars


def _prev_day():
    closes = [28000.0] * 26
    closes[4] = 28100.0; closes[5] = 28300.0; closes[6] = 28100.0
    closes[14] = 28000.0; closes[15] = 27900.0; closes[16] = 28000.0
    return _slot_bars(datetime(2026, 12, 21, 9, 30, tzinfo=ET), closes)


def _today(last_close=28150.0):
    closes = [28050.0, 28100.0, 28150.0, 28100.0, 28080.0, 28120.0,
              28100.0, 28090.0, 28110.0, 28100.0, last_close]
    return _slot_bars(datetime(2026, 12, 22, 9, 30, tzinfo=ET), closes)


def test_inner_outer_tiers_and_agents():
    today = _today()
    tiers = eng.swing_boundaries(
        eng.aggregate_bars(today, 900), today[-1]["time"],
        _prev_day() + today)
    assert tiers["inner"]["basis"] == "15m_close_range"
    assert tiers["outer"]["basis"] == "previous_day_swing"
    assert tiers["outer"]["high"] > tiers["inner"]["high"]
    assert tiers["outer"]["low"] < tiers["inner"]["low"]
    agents = {a["agent"] for a in tiers["agents"]}
    assert agents == {"TOP_LINE", "BOTTOM_LINE"}
    out = eng.evaluate_strategy_b(
        today, range_high=28200.0, range_low=28000.0,
        risk_limit_dollars=369, approved=True, exit_conditions="x",
        history_bars=_prev_day() + today)
    assert out["range_state"]["setup_tier"] == "INNER"


# MTF conformance pins -------------------------------------------------------
# Strategy B: 15m confirmation / 5m bias / 1m entry; EMA21+VWAP supporting
# (R4/R5), engulfing at boundary (R3), no-chase (R8), stale halt (R9).
# Honest gap: chart EMA8 blue is display; engine EMA9 is context-only and
# never gates — documented, not silently changed.

def test_mtf_conformance_labels_and_rules():
    out = eng.evaluate_strategy_b(
        _today(), range_high=28200.0, range_low=28000.0,
        risk_limit_dollars=369, approved=True, exit_conditions="x",
        history_bars=_prev_day() + _today())
    assert out["timeframe"] == "15m confirmation / 5m bias / 1m entry"
    # Rules evaluate progressively: an early WAIT (R3 engulfing pending)
    # legitimately carries only the gates reached. The full R1-R9 label
    # set is pinned in bot_b; a qualified record carries R1-R7 PASS
    # (test_1 / test_signal_pipeline).
    assert {"R1", "R2", "R3", "R9"} <= set(out["rules"])
    import bot_b
    for key in ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9"):
        assert key in bot_b._RULE_LABELS, key
    src = pathlib.Path(bot_b.__file__).read_text()
    assert "EMA9 is reported as context only and never gates" in src


if __name__ == "__main__":
    fns = [(n, f) for n, f in sorted(globals().items())
           if n.startswith("test_") and callable(f)]
    for name, fn in fns:
        fn()
        print("PASS", name)
    print(f"{len(fns)}/{len(fns)} acceptance tests passed")
