"""Intelligence Layer Stage 4 — A5 Volume & Candle classifier +
Option 3 three-scenario hypothetical tracker.

Covers:
* adapt_bars volume passthrough (OI-2): volume carried when present
  and numeric; bars without volume produce exactly the pre-Stage-4
  shape — the recognizer's behavior is unchanged.
* Bubble classification under the PROPOSED threshold table: SMALL /
  MEDIUM / LARGE, side via ESTIMATOR_CLOSE_POSITION_V1, consecutive
  same-side counts, and the borderline rule (both classes named,
  never forced).
* No volume -> no bubble records (volume is never fabricated);
  partial volume -> no aggregate-timeframe bubble for the incomplete
  bucket, while complete timeframes still classify.
* Candle classification: strict body engulf, boundary reach,
  rejection, and the section 4.3 body/wick measurements (zero-body
  candle reports wick-to-body as None).
* Option 3 tracker parallelism: Conservative, Standard, and Early
  each record a hypothetical outcome for the same session; Standard
  enters where Conservative cannot (risk gate); Early is labeled
  HYPOTHETICAL — NOT STRATEGY B v1.0 and exits on failure.
* Structural safety: neither new module imports or references any
  bridge / server / pipeline / store / execution surface.
"""

import ast
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from intelligence_layer import recognition as rec
from intelligence_layer import volcandle as vc
from intelligence_layer import scenario_tracker as st
from intelligence_layer.live_runner import adapt_bars
from intelligence_layer.spec import STRATEGY_B_SPEC_FILE, load_spec

ET = ZoneInfo("America/New_York")
DAY = date(2026, 12, 3)


@pytest.fixture()
def spec():
    return load_spec(STRATEGY_B_SPEC_FILE)


# ---------------------------------------------------------------------------
# Bar builders (mirroring test_recognition_shadow.py, plus volume)
# ---------------------------------------------------------------------------

def _bar(day, hh, mm, o, h, l, c, volume=None):
    bar = {"ts": datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET),
           "open": o, "high": h, "low": l, "close": c}
    if volume is not None:
        bar["volume"] = volume
    return bar


def _block(day, hh, mm, o, h, l, c, volume=None):
    """Fifteen 1m bars forming a 15m block with the given OHLC (the
    shadow suite's builder, with an optional per-bar volume)."""
    start = datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET)
    raw = []
    for i in range(15):
        bo = o if i == 0 else raw[-1]["close"]
        bc = o + (c - o) * i / 14 if i else o + (c - o) / 14
        if i == 14:
            bc = c
        raw.append({"ts": start + timedelta(minutes=i), "open": bo,
                    "high": max(bo, bc), "low": min(bo, bc), "close": bc})
    hi_bar = max(raw, key=lambda b: max(b["open"], b["close"]))
    lo_bar = min(raw, key=lambda b: min(b["open"], b["close"]))
    hi_bar["high"] = h
    lo_bar["low"] = l
    if volume is not None:
        for b in raw:
            b["volume"] = volume
    return raw


def _positive_bars(day, engulf_low, volume=None, block3_volume=None):
    bars = []
    bars += _block(day, 9, 30, 27250.00, 27300.00, 27200.00, 27240.00,
                   volume=volume)
    bars += _block(day, 9, 45, 27240.00, 27245.00, 27215.00, 27220.00,
                   volume=volume)
    bars += _block(day, 10, 0, 27218.00, 27250.00, engulf_low, 27245.00,
                   volume=block3_volume if block3_volume is not None
                   else volume)
    return bars


TEST_TABLE = {
    "table_id": "A5-BUBBLE-THRESHOLDS",
    "version": "TEST-0",
    "status": "PROPOSED",
    "baseline": {"statistic": "median", "window_bars": 20,
                 "min_history_bars": 1},
    "classes": [{"class": "SMALL", "min_multiple": 1.5},
                {"class": "MEDIUM", "min_multiple": 2.5},
                {"class": "LARGE", "min_multiple": 4.0}],
    "borderline": {"band_fraction": 0.10},
}


def _bubbles(records, timeframe=None):
    out = [r for r in records
           if r["provenance"].get("threshold_table_version")]
    if timeframe is not None:
        out = [r for r in out if r["timeframe"] == timeframe]
    return out


def _candles(records):
    return [r for r in records
            if "measurements" in r.get("observation", {})]


# ---------------------------------------------------------------------------
# (a) adapt_bars volume passthrough (OI-2)
# ---------------------------------------------------------------------------

def test_adapt_bars_carries_numeric_volume():
    epoch = datetime(2026, 12, 3, 9, 30, tzinfo=ET).timestamp()
    feed = [{"time": epoch, "open": 100.0, "high": 101.0, "low": 99.0,
             "close": 100.5, "volume": 1234}]
    out = adapt_bars(feed)
    assert len(out) == 1 and out[0]["volume"] == 1234.0
    engine = [{"ts": datetime(2026, 12, 3, 9, 30, tzinfo=ET),
               "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5,
               "volume": 42}]
    out = adapt_bars(engine)
    assert out[0]["volume"] == 42.0


def test_adapt_bars_without_volume_is_pre_stage4_shape():
    bar = {"ts": datetime(2026, 12, 3, 9, 30, tzinfo=ET),
           "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5}
    out = adapt_bars([bar])
    assert set(out[0].keys()) == {"ts", "open", "high", "low", "close"}
    bad = dict(bar, volume="not-a-number")
    out = adapt_bars([bad])
    assert "volume" not in out[0]  # omitted, never fabricated


def test_recognizer_ignores_volume_key(spec):
    bars = _positive_bars(DAY, 27199.50, volume=100)
    bars.append(_bar(DAY, 10, 15, 27205.00, 27212.00, 27203.00, 27210.00,
                     volume=100))
    engine = rec.RecognitionEngine(spec)
    events = engine.run_session(bars, session_date="2026-12-03")
    assert len([e for e in events if e["kind"] == "SETUP_CONFIRMED"]) == 1


# ---------------------------------------------------------------------------
# (b) Bubble classification
# ---------------------------------------------------------------------------

def _bubble_fixture():
    bars = []
    for i in range(25):  # 09:30-09:54 baseline, volume 100
        hh, mm = 9, 30 + i
        if mm >= 60:
            hh, mm = 10, mm - 60
        bars.append(_bar(DAY, hh, mm, 27250.0, 27250.0, 27250.0, 27250.0,
                         volume=100))
    buy = (27250.0, 27260.0, 27249.0, 27259.0)   # close near high
    sell = (27250.0, 27251.0, 27240.0, 27241.0)  # close near low
    bars.append(_bar(DAY, 9, 55, *buy, volume=160))    # 1.6x SMALL buy
    bars.append(_bar(DAY, 9, 56, *sell, volume=260))   # 2.6x MEDIUM sell
    bars.append(_bar(DAY, 9, 57, *buy, volume=450))    # 4.5x LARGE buy
    bars.append(_bar(DAY, 9, 58, *sell, volume=300))   # sell run 1
    bars.append(_bar(DAY, 9, 59, *sell, volume=300))   # sell run 2
    bars.append(_bar(DAY, 10, 0, *sell, volume=300))   # sell run 3
    bars.append(_bar(DAY, 10, 1, *buy, volume=230))    # 2.3x borderline
    return bars


def test_bubble_classes_sides_and_counts(spec):
    records = vc.classify_session(spec, _bubble_fixture(),
                                  session_date="2026-12-03")
    b1 = {r["bar_start_et"][11:16]: r for r in _bubbles(records, "1m")}
    assert b1["09:55"]["classification"] == "SMALL"
    assert b1["09:55"]["observation"]["side"] == "buy"
    assert b1["09:56"]["classification"] == "MEDIUM"
    assert b1["09:56"]["observation"]["side"] == "sell"
    assert b1["09:57"]["classification"] == "LARGE"
    assert b1["09:58"]["observation"]["consecutive_count"] == 1
    assert b1["09:59"]["observation"]["consecutive_count"] == 2
    assert b1["10:00"]["observation"]["consecutive_count"] == 3


def test_bubble_borderline_names_both_classes(spec):
    records = vc.classify_session(spec, _bubble_fixture(),
                                  session_date="2026-12-03")
    b1 = {r["bar_start_et"][11:16]: r for r in _bubbles(records, "1m")}
    rec31 = b1["10:01"]
    assert rec31["classification"] == "SMALL"  # the class it falls in
    assert rec31["observation"]["borderline"] is True
    assert rec31["observation"]["borderline_other_class"] == "MEDIUM"
    assert any("BORDERLINE" in u and "MEDIUM" in u
               for u in rec31["uncertainty"])


def test_bubble_record_envelope_and_proposed_labeling(spec):
    records = vc.classify_session(spec, _bubble_fixture(),
                                  session_date="2026-12-03")
    r = _bubbles(records, "1m")[0]
    assert r["agent_id"] == "A5"
    assert r["data_label"] == "DELAYED-ESTIMATE"
    assert r["status_rung"] == "BUILT"
    assert r["confidence"] == 0.50
    assert r["provenance"]["threshold_table_version"] == "PROPOSED-0.1"
    assert r["provenance"]["estimator"] == "ESTIMATOR_CLOSE_POSITION_V1"
    assert any("E-mini NQ volume" in u for u in r["uncertainty"])
    assert any("PROPOSED" in u for u in r["uncertainty"])
    table = vc.load_threshold_table()
    assert table["status"] == "PROPOSED"
    assert all("PROPOSED" in c["status"] for c in table["classes"])


def test_no_volume_no_bubbles_but_candles_still_classify(spec):
    bars = _positive_bars(DAY, 27199.50)  # no volume anywhere
    records = vc.classify_session(spec, bars, session_date="2026-12-03")
    assert _bubbles(records) == []
    assert len(_candles(records)) == 3


def test_partial_volume_blocks_aggregate_bubble_only(spec):
    bars = []
    for i in range(15):
        bars.append(_bar(DAY, 9, 30 + i, 27250.0, 27250.0, 27250.0,
                         27250.0, volume=100))
    for i in range(15):
        v = 500 if i != 5 else None  # one bar in the block lacks volume
        bars.append(_bar(DAY, 9, 45 + i, 27250.0, 27260.0, 27249.0,
                         27259.0, volume=v))
    records = vc.classify_session(spec, bars, session_date="2026-12-03",
                                  thresholds=TEST_TABLE)
    assert len(_bubbles(records, "1m")) >= 1  # complete timeframe works
    assert _bubbles(records, "15m") == []     # incomplete bucket: none


# ---------------------------------------------------------------------------
# (c) Candle classification
# ---------------------------------------------------------------------------

def test_candle_constructs_measurements_rejection(spec):
    bars = _positive_bars(DAY, 27199.50)
    records = vc.classify_session(spec, bars, session_date="2026-12-03")
    candle = {r["bar_start_et"][11:16]: r for r in _candles(records)}
    c = candle["10:00"]
    assert c["classification"] == "BULLISH_ENGULF"
    obs = c["observation"]
    assert obs["engulfing"] == "BULLISH_ENGULF"
    assert obs["boundary_reach"] == "AT_LOWER"
    assert obs["range"] == {"high": 27300.00, "low": 27200.00,
                            "method": "opening_block"}
    assert obs["bias_5m"] in ("LONG", "SHORT", "NONE")
    rej = obs["rejection"]
    assert rej["side"] == "long" and rej["level"] == 27200.00
    assert rej["closed_back_inside"] is True
    m = obs["measurements"]
    assert m["body"] == 27.00
    assert m["upper_wick"] == 5.00
    assert m["lower_wick"] == 18.50
    assert m["wick_to_body_lower"] == round(18.50 / 27.00, 4)


def test_zero_body_candle_reports_null_wick_ratio(spec):
    bars = []
    for i in range(15):
        bars.append(_bar(DAY, 9, 30 + i, 27250.0, 27250.0, 27250.0,
                         27250.0, volume=100))
    for i in range(15):
        p = 27250.0 - i * 0.5
        bars.append(_bar(DAY, 9, 45 + i, p, p, p, p, volume=100))
    records = vc.classify_session(spec, bars, session_date="2026-12-03")
    candle = {r["bar_start_et"][11:16]: r for r in _candles(records)}
    m = candle["09:30"]["observation"]["measurements"]
    assert m["body"] == 0
    assert m["wick_to_body_lower"] is None
    assert m["wick_to_body_upper"] is None


# ---------------------------------------------------------------------------
# (d) Option 3 tracker — parallelism, Standard vs Conservative, Early
# ---------------------------------------------------------------------------

def _tracker_inputs(spec, engulf_low=27199.50, with_volume=True):
    bars = _positive_bars(DAY, engulf_low,
                          volume=100 if with_volume else None,
                          block3_volume=300 if with_volume else None)
    bars.append(_bar(DAY, 10, 15, 27205.00, 27212.00, 27203.00, 27210.00,
                     volume=100 if with_volume else None))
    for i in range(1, 15):
        p = 27210.00 + i
        bars.append(_bar(DAY, 10, 15 + i, p - 1.0, p + 1.0, p - 2.0, p,
                         volume=100 if with_volume else None))
    bars += _block(DAY, 10, 30, 27230.00, 27240.00, 27220.00, 27232.00,
                   volume=100 if with_volume else None)
    engine = rec.RecognitionEngine(spec)
    events = engine.run_session(bars, session_date="2026-12-03")
    a5 = vc.classify_session(spec, bars, session_date="2026-12-03",
                             thresholds=TEST_TABLE)
    return events, bars, a5


def test_tracker_records_all_three_scenarios_in_parallel(spec):
    events, bars, a5 = _tracker_inputs(spec)
    out = st.track_session(spec, events, bars, a5,
                           session_date="2026-12-03")
    by_scenario = {}
    for r in out:
        by_scenario.setdefault(r["scenario"], []).append(r)
    assert set(by_scenario) == {"CONSERVATIVE", "STANDARD", "EARLY"}
    cons = by_scenario["CONSERVATIVE"][0]["observation"]
    assert cons["entry"] == 27210.00 and cons["target"] == 27300.00
    assert cons["exit_reason"] == "TIME_EXIT"
    assert cons["points"] == 22.00 and cons["net_dollars"] == 39.00
    std = by_scenario["STANDARD"][0]["observation"]
    assert std["entry"] == 27210.00 and std["risk_gate_applied"] is False
    early = by_scenario["EARLY"][0]
    eobs = early["observation"]
    assert eobs["entry"] == 27245.00 and eobs["stop"] == 27199.25
    assert eobs["points"] == -13.00
    assert eobs["label"] == st.EARLY_LABEL
    assert eobs["strategy_b_v1_0"] is False
    assert any(st.EARLY_LABEL in u for u in early["uncertainty"])


def test_standard_enters_where_conservative_cannot(spec):
    events, bars, a5 = _tracker_inputs(spec, engulf_low=26900.00)
    assert [e for e in events if e["kind"] == "SETUP_CONFIRMED"] == []
    out = st.track_session(spec, events, bars, a5,
                           session_date="2026-12-03")
    assert [r for r in out if r["scenario"] == "CONSERVATIVE"] == []
    std = [r for r in out if r["scenario"] == "STANDARD"]
    assert len(std) == 1
    # The 10:15 trigger bar closes at 27210: Standard enters there
    # even though the risk gate kept Conservative out entirely.
    assert std[0]["observation"]["entry"] == 27210.00


def test_early_failure_exit(spec):
    bars = _positive_bars(DAY, 27199.50, volume=100, block3_volume=300)
    # After the 10:00 rejection bar: a 1m bar closing back below the
    # range low (27200) without touching the Early stop (27199.25).
    bars.append(_bar(DAY, 10, 15, 27240.00, 27242.00, 27199.30, 27199.50,
                     volume=100))
    bars.append(_bar(DAY, 10, 16, 27199.50, 27201.00, 27199.30, 27200.50,
                     volume=100))
    engine = rec.RecognitionEngine(spec)
    events = engine.run_session(bars, session_date="2026-12-03")
    a5 = vc.classify_session(spec, bars, session_date="2026-12-03",
                             thresholds=TEST_TABLE)
    out = st.track_session(spec, events, bars, a5,
                           session_date="2026-12-03")
    early = [r for r in out if r["scenario"] == "EARLY"]
    assert len(early) == 1
    obs = early[0]["observation"]
    assert obs["exit_reason"] == "FAILURE_EXIT"
    assert obs["exit"] == 27199.50
    assert obs["points"] == -45.50


def test_tracker_without_a5_records_has_no_early(spec):
    events, bars, _ = _tracker_inputs(spec, with_volume=False)
    out = st.track_session(spec, events, bars, (),
                           session_date="2026-12-03")
    scenarios = {r["scenario"] for r in out}
    assert scenarios == {"CONSERVATIVE", "STANDARD"}


# ---------------------------------------------------------------------------
# (e) Structural safety — no execution path is reachable
# ---------------------------------------------------------------------------

_FORBIDDEN_MODULES = {
    "paper_bridge", "paper_bridge_api", "server", "pipeline_ingest",
    "signal_pipeline", "shadow_api", "shadow_mode", "sqlite3",
    "subprocess", "socket", "requests", "urllib", "os", "io",
}
_FORBIDDEN_ATTRS = {"RecognitionShadowStore", "open_shadow_store",
                    "run_shadow_session", "RecognitionLiveRunner",
                    "place_order", "submit_order", "execute"}


def _module_tree(name):
    path = Path(__file__).resolve().parent.parent / \
        "intelligence_layer" / f"{name}.py"
    return ast.parse(path.read_text()), path.read_text()


def test_new_modules_have_no_execution_path():
    for name in ("volcandle", "scenario_tracker"):
        tree, text = _module_tree(name)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in \
                        _FORBIDDEN_MODULES, (name, alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    # `from .spec import name` -> module is the target;
                    # `from . import recognition` -> the alias is.
                    targets = [node.module] if node.module else \
                        [a.name for a in node.names]
                    for t in targets:
                        assert t in ("recognition", "spec"), (name, t)
                else:
                    assert node.module.split(".")[0] not in \
                        _FORBIDDEN_MODULES, (name, node.module)
            elif isinstance(node, ast.Attribute):
                assert node.attr not in _FORBIDDEN_ATTRS, (name, node.attr)
        assert "paper_bridge" not in text
        assert "sqlite" not in text
