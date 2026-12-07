"""Intelligence Layer Step 2 — spec-as-data + recognition engine (shadow).

Covers the Step 2 gate fixtures from the Intelligence-Layer Build Plan
(Dec 5, 2026, §3 Step 2 / §2B):

* the governing spec (MQU-SB-001 v1.0) loads and validates; a malformed
  spec fails closed;
* the source-faithful PLACEHOLDER spec loads through the same code path
  (and the engine refuses to run it — it is not active, not approved);
* Session 1 replay: a fixture faithful to the Session 1 record
  (Dec 2, 2026 — range 27,362.75 / 27,236.50, price inside the band all
  session, NO_QUALIFIED_SETUP) yields zero confirmed setups;
* a synthetic positive confirms exactly once with the $369 risk check
  computed; its over-cap twin WAITs naming the risk rule;
* flag OFF (default): no store, no events, no file.
"""

import os
import random
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from intelligence_layer import recognition as rec
from intelligence_layer.spec import (SOURCE_FAITHFUL_PLACEHOLDER_FILE,
                                     STRATEGY_B_SPEC_FILE, SpecError,
                                     load_spec, rule_id)

ET = ZoneInfo("America/New_York")


@pytest.fixture()
def spec():
    return load_spec(STRATEGY_B_SPEC_FILE)


# ---------------------------------------------------------------------------
# Bar builders
# ---------------------------------------------------------------------------

def _block(day, hh, mm, o, h, l, c):
    """Fifteen 1m bars forming a 15m block with the given OHLC. Closes
    travel linearly open->close; the block high/low land on the bars
    whose open/close extremes are nearest them."""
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
    return raw


def _bar(day, hh, mm, o, h, l, c):
    return {"ts": datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET),
            "open": o, "high": h, "low": l, "close": c}


# ---------------------------------------------------------------------------
# (a) Spec loading / validation
# ---------------------------------------------------------------------------

def test_governing_spec_loads_with_369_cap_and_stable_rule_ids(spec):
    assert spec["spec_id"] == "MQU-SB-001"
    assert spec["version"] == "1.0"
    assert spec["status"] == "FOUNDER_APPROVED"
    assert spec["risk"]["max_planned_risk_dollars"] == 369.00
    ids = [r["id"] for r in spec["rules"]]
    assert len(ids) == 7 and len(set(ids)) == 7
    for r in spec["rules"]:
        assert r["kind"] and isinstance(r["parameters"], dict)


def test_malformed_specs_fail_closed():
    with pytest.raises(SpecError):
        load_spec({})
    with pytest.raises(SpecError):
        load_spec({"spec_id": "X"})  # missing nearly everything
    dup = load_spec(STRATEGY_B_SPEC_FILE)
    dup = dict(dup, rules=[dict(dup["rules"][0]), dict(dup["rules"][0])])
    with pytest.raises(SpecError):
        load_spec(dup)
    with pytest.raises(SpecError):
        load_spec("no_such_spec_file.json")


def test_engine_refuses_spec_missing_a_rule_kind(spec):
    broken = dict(spec, rules=[r for r in spec["rules"]
                               if r["kind"] != "risk_gate"])
    with pytest.raises(SpecError):
        rec.RecognitionEngine(broken)


# ---------------------------------------------------------------------------
# (b) Placeholder variant loads through the same path; engine refuses it
# ---------------------------------------------------------------------------

def test_placeholder_variant_loads_but_engine_refuses():
    ph = load_spec(SOURCE_FAITHFUL_PLACEHOLDER_FILE)
    assert ph["status"] == "PLACEHOLDER_NOT_ACTIVE"
    kinds = {r["kind"] for r in ph["rules"]}
    # A materially different strategy: previous-day line set, sneaky
    # candle, 15m break entry — none of them v1.0's mechanism kinds.
    assert "line_set" in kinds and "sneaky_candle_confirmation" in kinds
    assert "engulfing_confirmation" not in kinds
    with pytest.raises(SpecError):
        rec.RecognitionEngine(ph)


# ---------------------------------------------------------------------------
# (c) Session 1 replay — faithful negative fixture
# ---------------------------------------------------------------------------

def _session1_fixture_bars():
    """1m bars for Dec 2, 2026, 09:30-15:59 ET, built to the Session 1
    record's documented behavior: price stayed INSIDE the founder range
    27,236.50-27,362.75 all session with no boundary touch. This is a
    reconstruction of the record's claims, NOT the original tape (the
    live tape lived in the Render bridge DB and is not in the
    workspace). Deterministic: seeded walk, clamped inside the band."""
    rng = random.Random(20261202)
    bars = []
    price = 27300.00
    t = datetime(2026, 12, 2, 9, 30, tzinfo=ET)
    for _ in range(390):
        step = rng.uniform(-3.0, 3.0)
        close = min(27350.00, max(27250.00, price + step))
        bars.append({"ts": t, "open": price,
                     "high": max(price, close) + 0.75,
                     "low": min(price, close) - 0.75,
                     "close": close})
        price = close
        t += timedelta(minutes=1)
    return bars


def test_session1_replay_zero_confirmed(spec):
    engine = rec.RecognitionEngine(spec)
    events = engine.run_session(
        _session1_fixture_bars(),
        supplied_range={"high": 27362.75, "low": 27236.50},
        session_date="2026-12-02")
    kinds = [e["kind"] for e in events]
    assert "SETUP_CONFIRMED" not in kinds
    assert "SETUP_ARMED" not in kinds
    # Every reviewed 15m window (25 after the first, which has no prior
    # bar to judge engulfing against) determines NO_SETUP at location.
    assert kinds == ["NO_SETUP"] * 25
    loc_id = rule_id(spec, "boundary_location")
    assert all(e["failed_rule_id"] == loc_id for e in events)
    assert all(e["spec_id"] == "MQU-SB-001" for e in events)


# ---------------------------------------------------------------------------
# (d) Synthetic positive + over-cap twin
# ---------------------------------------------------------------------------

def _positive_bars(day, engulf_low):
    bars = []
    bars += _block(day, 9, 30, 27250.00, 27300.00, 27200.00, 27240.00)
    bars += _block(day, 9, 45, 27240.00, 27245.00, 27215.00, 27220.00)
    bars += _block(day, 10, 0, 27218.00, 27250.00, engulf_low, 27245.00)
    return bars


def test_synthetic_positive_confirms_once_with_risk_computed(spec):
    from datetime import date
    day = date(2026, 12, 3)
    bars = _positive_bars(day, 27199.50)
    bars.append(_bar(day, 10, 15, 27205.00, 27212.00, 27203.00, 27210.00))
    for i in range(1, 15):  # rest of the 10:15 block, calm rise
        p = 27210.00 + i
        bars.append(_bar(day, 10, 15 + i, p - 1.0, p + 1.0, p - 2.0, p))
    bars += _block(day, 10, 30, 27230.00, 27240.00, 27220.00, 27232.00)
    engine = rec.RecognitionEngine(spec)
    events = engine.run_session(bars, session_date="2026-12-03")
    confirmed = [e for e in events if e["kind"] == "SETUP_CONFIRMED"]
    armed = [e for e in events if e["kind"] == "SETUP_ARMED"]
    assert len(armed) == 1 and armed[0]["side"] == "long"
    assert armed[0]["stop"] == 27199.25
    assert len(confirmed) == 1
    ev = confirmed[0]
    assert ev["side"] == "long"
    assert ev["entry"] == 27210.00
    assert ev["stop"] == 27199.25
    assert ev["target"] == 27300.00
    # 43 ticks x $0.50 + $4.00 fees + $1.00 slippage = $26.50 <= $369.
    assert ev["planned_risk"]["stop_ticks"] == 43
    assert ev["planned_risk"]["total"] == 26.50
    assert ev["planned_risk"]["cap_dollars"] == 369.00


def test_over_cap_twin_waits_naming_the_risk_rule(spec):
    from datetime import date
    day = date(2026, 12, 3)
    bars = _positive_bars(day, 26900.00)  # stop 300+ points away
    bars.append(_bar(day, 10, 15, 27150.00, 27210.00, 27145.00, 27205.00))
    for i in range(1, 15):
        p = 27205.00 + i
        bars.append(_bar(day, 10, 15 + i, p - 1.0, p + 1.0, p - 2.0, p))
    bars += _block(day, 10, 30, 27220.00, 27230.00, 27210.00, 27222.00)
    engine = rec.RecognitionEngine(spec)
    events = engine.run_session(bars, session_date="2026-12-03")
    assert [e for e in events if e["kind"] == "SETUP_CONFIRMED"] == []
    waits = [e for e in events
             if e["kind"] == "WAIT"
             and e["failed_rule_id"] == rule_id(spec, "risk_gate")]
    assert len(waits) == 1
    # 1221 ticks x $0.50 + $4.00 + $1.00 = $615.50 > $369 cap.
    assert waits[0]["planned_risk"]["total"] == 615.50


# ---------------------------------------------------------------------------
# (e) Flag discipline + shadow journal separation
# ---------------------------------------------------------------------------

def test_flag_off_no_store_no_events(tmp_path, monkeypatch, spec):
    monkeypatch.delenv("RECOGNITION_SHADOW_ENABLED", raising=False)
    assert rec.recognition_enabled() is False
    assert rec.open_shadow_store(str(tmp_path / "rec.db")) is None
    out = rec.run_shadow_session(spec, _session1_fixture_bars(),
                                 supplied_range={"high": 27362.75,
                                                 "low": 27236.50},
                                 store_path=str(tmp_path / "rec.db"))
    assert out == []
    assert not (tmp_path / "rec.db").exists()


def test_flag_on_journals_to_shadow_store_only(tmp_path, monkeypatch, spec):
    monkeypatch.setenv("RECOGNITION_SHADOW_ENABLED", "true")
    db = str(tmp_path / "recognition_journal.db")
    store = rec.open_shadow_store(db)
    assert store is not None
    runner = rec.ShadowRecognitionRunner(spec, store)
    events = runner.run_session(
        _session1_fixture_bars(),
        supplied_range={"high": 27362.75, "low": 27236.50},
        session_date="2026-12-02")
    assert len(events) == 25
    assert store.count() == 25
    back = store.events(session_date="2026-12-02")
    assert [e["event_id"] for e in back] == [e["event_id"] for e in events]
    assert all(e["origin"] == "RECOGNITION" for e in back)
    store.close()
