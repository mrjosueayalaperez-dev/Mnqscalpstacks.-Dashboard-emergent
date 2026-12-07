"""Intelligence Layer Step 3 — live recognition wiring tests.

Covers the Step 3 gate: the recognition engine, shipped in Step 2 as
a batch API with no live consumer, is now wired — a periodic runner
(intelligence_layer/live_runner.py) that recognizes the current
session's recorded bars into the shadow store, and a key-guarded read
surface (shadow_api.build_recognition_router).

The discipline under test:

* flag OFF → runner disabled, no store, no events, no file; the read
  surface reports the disabled state and constructs nothing;
* flag ON with fixture bars → events journaled to the shadow store
  and readable through the new endpoint;
* re-running the same bars adds NO duplicates (the batch engine mints
  a fresh event_id per run; the runner dedups on the deterministic
  decision key);
* a malformed spec still fails closed at construction;
* a failure inside the shadow path is returned as an error summary,
  never raised — and the wiring holds no reference to the paper path.
"""

from __future__ import annotations

import copy
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from intelligence_layer import live_runner, recognition as rec
from intelligence_layer.spec import (STRATEGY_B_SPEC_FILE,
                                     SOURCE_FAITHFUL_PLACEHOLDER_FILE,
                                     SpecError, load_spec)

ET = ZoneInfo("America/New_York")
DAY = date(2026, 12, 3)


@pytest.fixture()
def spec():
    return load_spec(STRATEGY_B_SPEC_FILE)


# ---------------------------------------------------------------------------
# Bar builders (mirrors test_recognition_shadow.py's fixture shapes)
# ---------------------------------------------------------------------------

def _block(day, hh, mm, o, h, l, c):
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


def _positive_bars(day):
    """The Step 2 synthetic positive: arms long at the lower boundary
    and confirms once (entry 27,210.00, stop 27,199.25, risk $26.50)."""
    bars = []
    bars += _block(day, 9, 30, 27250.00, 27300.00, 27200.00, 27240.00)
    bars += _block(day, 9, 45, 27240.00, 27245.00, 27215.00, 27220.00)
    bars += _block(day, 10, 0, 27218.00, 27250.00, 27199.50, 27245.00)
    bars.append(_bar(day, 10, 15, 27205.00, 27212.00, 27203.00, 27210.00))
    for i in range(1, 15):
        p = 27210.00 + i
        bars.append(_bar(day, 10, 15 + i, p - 1.0, p + 1.0, p - 2.0, p))
    bars += _block(day, 10, 30, 27230.00, 27240.00, 27220.00, 27232.00)
    return bars


def _flag_on(tmp_path, monkeypatch):
    db = tmp_path / "recognition_journal.db"
    monkeypatch.setenv("RECOGNITION_SHADOW_ENABLED", "true")
    monkeypatch.setenv("RECOGNITION_JOURNAL_DB", str(db))
    return db


# ---------------------------------------------------------------------------
# Flag discipline
# ---------------------------------------------------------------------------

def test_flag_off_runner_disabled_no_store_no_file(tmp_path, monkeypatch,
                                                   spec):
    db = tmp_path / "recognition_journal.db"
    monkeypatch.delenv("RECOGNITION_SHADOW_ENABLED", raising=False)
    monkeypatch.setenv("RECOGNITION_JOURNAL_DB", str(db))
    runner = live_runner.RecognitionLiveRunner(spec)
    assert runner.enabled is False
    summary = runner.run_once(_positive_bars(DAY),
                              session_date="2026-12-03")
    assert summary["enabled"] is False
    assert summary["events_added"] == 0
    assert not db.exists()


def test_malformed_spec_fails_closed_at_construction(tmp_path, monkeypatch,
                                                     spec):
    _flag_on(tmp_path, monkeypatch)
    broken = copy.deepcopy(spec)
    broken["rules"] = [r for r in broken["rules"]
                       if r["kind"] != "risk_gate"]
    with pytest.raises(SpecError):
        live_runner.RecognitionLiveRunner(broken)
    with pytest.raises(SpecError):
        live_runner.RecognitionLiveRunner(
            load_spec(SOURCE_FAITHFUL_PLACEHOLDER_FILE))


# ---------------------------------------------------------------------------
# Journaling + idempotency
# ---------------------------------------------------------------------------

def test_flag_on_journals_events_and_rerun_adds_no_duplicates(
        tmp_path, monkeypatch, spec):
    db = _flag_on(tmp_path, monkeypatch)
    runner = live_runner.RecognitionLiveRunner(spec)
    assert runner.enabled is True
    bars = _positive_bars(DAY)
    expected = rec.RecognitionEngine(spec).run_session(
        bars, session_date="2026-12-03")
    assert expected  # the fixture must actually produce events

    first = runner.run_once(bars, session_date="2026-12-03")
    assert first["error"] is None
    assert first["events_added"] == len(expected)
    assert first["events_skipped_duplicates"] == 0
    kinds = [e["kind"] for e in runner.store.events("2026-12-03")]
    assert "SETUP_ARMED" in kinds and "SETUP_CONFIRMED" in kinds
    # The auto context rode along as evidence on every event.
    assert all("context" in e
               for e in runner.store.events("2026-12-03"))
    assert db.exists()

    second = runner.run_once(bars, session_date="2026-12-03")
    assert second["events_added"] == 0
    assert second["events_skipped_duplicates"] == len(expected)
    assert runner.store.count() == len(expected)
    runner.close()


def test_feed_shaped_bars_are_adapted(tmp_path, monkeypatch, spec):
    _flag_on(tmp_path, monkeypatch)
    runner = live_runner.RecognitionLiveRunner(spec)
    feed_bars = [{"time": int(b["ts"].timestamp()), "open": b["open"],
                  "high": b["high"], "low": b["low"], "close": b["close"],
                  "volume": 100} for b in _positive_bars(DAY)]
    feed_bars.append({"time": "not-a-time", "open": 1})  # dropped, no crash
    feed_bars.append({"open": 1, "high": 1, "low": 1, "close": 1})
    summary = runner.run_once(feed_bars, session_date="2026-12-03")
    assert summary["error"] is None
    assert summary["events_added"] > 0
    runner.close()


# ---------------------------------------------------------------------------
# Failure isolation — the shadow path can never break the paper path
# ---------------------------------------------------------------------------

def test_store_failure_is_returned_never_raised(tmp_path, monkeypatch, spec):
    _flag_on(tmp_path, monkeypatch)
    runner = live_runner.RecognitionLiveRunner(spec)

    def _boom(event):
        raise RuntimeError("store on fire")

    monkeypatch.setattr(runner.store, "append", _boom)
    summary = runner.run_once(_positive_bars(DAY),
                              session_date="2026-12-03")
    assert summary["error"] is not None
    assert "store on fire" in summary["error"]
    runner.close()


def test_engine_failure_is_returned_never_raised(tmp_path, monkeypatch,
                                                 spec):
    _flag_on(tmp_path, monkeypatch)
    runner = live_runner.RecognitionLiveRunner(spec)

    def _boom(*a, **k):
        raise RuntimeError("engine on fire")

    monkeypatch.setattr(runner._engine, "run_session", _boom)
    summary = runner.run_once(_positive_bars(DAY),
                              session_date="2026-12-03")
    assert summary["error"] is not None
    assert "engine on fire" in summary["error"]
    runner.close()


def test_wiring_holds_no_paper_reference():
    """Separation invariant: the live wiring imports and holds nothing
    from the paper system — no bridge, no journal, no order path."""
    module_vars = vars(live_runner)
    assert not any("paper" in name.lower() for name in module_vars)
    assert not any("bridge" in name.lower() for name in module_vars)


# ---------------------------------------------------------------------------
# Read surface — key guard, disabled state, journaled events
# ---------------------------------------------------------------------------

@pytest.fixture()
def api(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import server
    import shadow_api

    monkeypatch.setattr(server, "RETOOL_API_KEY", "test-key")
    monkeypatch.setattr(shadow_api, "_recognition_store", None)
    app = FastAPI()
    app.include_router(
        shadow_api.build_recognition_router(server.require_write_key),
        prefix="/api")
    return TestClient(app)


def test_api_fails_closed_without_key(api, monkeypatch):
    import server
    assert api.get("/api/recognition-shadow/status").status_code == 401
    assert api.get("/api/recognition-shadow/status",
                   headers={"X-API-Key": "wrong"}).status_code == 401
    monkeypatch.setattr(server, "RETOOL_API_KEY", "")
    assert api.get("/api/recognition-shadow/status").status_code == 503


def test_api_disabled_state_constructs_no_store(api, tmp_path, monkeypatch):
    import shadow_api
    db = tmp_path / "recognition_journal.db"
    monkeypatch.delenv("RECOGNITION_SHADOW_ENABLED", raising=False)
    monkeypatch.setenv("RECOGNITION_JOURNAL_DB", str(db))
    headers = {"X-API-Key": "test-key"}
    body = api.get("/api/recognition-shadow/status",
                   headers=headers).json()
    assert body["enabled"] is False
    assert body["event_counts"] == {}
    assert body["total_events"] == 0
    events = api.get("/api/recognition-shadow/events",
                     headers=headers).json()
    assert events["journal"]["entries"] == []
    assert events["journal"]["total"] == 0
    assert shadow_api.get_recognition_store() is None
    assert not db.exists()


def test_api_serves_journaled_events(api, tmp_path, monkeypatch, spec):
    import shadow_api
    db = _flag_on(tmp_path, monkeypatch)
    store = rec.RecognitionShadowStore(str(db))
    monkeypatch.setattr(shadow_api, "_recognition_store", store)
    runner = live_runner.RecognitionLiveRunner(spec, store=store)
    runner.run_once(_positive_bars(DAY), session_date="2026-12-03",
                    context=None)
    headers = {"X-API-Key": "test-key"}

    status = api.get("/api/recognition-shadow/status",
                     headers=headers).json()
    assert status["enabled"] is True
    assert status["total_events"] == store.count()
    assert sum(status["event_counts"].values()) == store.count()
    assert status["event_counts"].get("SETUP_CONFIRMED") == 1

    body = api.get("/api/recognition-shadow/events",
                   headers=headers).json()
    entries = body["journal"]["entries"]
    assert body["journal"]["total"] == store.count()
    assert [e["kind"] for e in entries] == \
        [e["kind"] for e in store.events()]

    only = api.get("/api/recognition-shadow/events",
                   params={"kind": "SETUP_CONFIRMED"},
                   headers=headers).json()
    assert only["journal"]["total"] == 1
    assert only["journal"]["entries"][0]["kind"] == "SETUP_CONFIRMED"
    assert only["journal"]["entries"][0]["origin"] == "RECOGNITION"
    store.close()
