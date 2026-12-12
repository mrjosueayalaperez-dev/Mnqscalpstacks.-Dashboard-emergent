"""A2 Market Data Intelligence — behavior + structural tests.

Behavioral fixtures mirror the deployed surface shapes (market_feed
bar cache, /api/operator/candles, /api/signals/receiver-status). The
benchmark case is the spec's own pass bar (eight-agent spec §A2): the
Dec 6-7, 2026 frozen-feed incident, replayed — the feed sat on
Friday's 4:59 PM ET close for the entire Sunday session, and A2 must
flag STALE with zero stale-as-fresh acceptances.

Structural tests mirror the Sentinel's criterion-6 proof: the package
imports only the standard library, contains no write/execution call,
and importing it drags no repo module in with it.
"""
import ast
import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from market_data import evaluate_cycle
from market_data import config as cfg

ET = ZoneInfo("America/New_York")


# ---------------------------------------------------------------------------
# Fixtures — surface-shaped inputs
# ---------------------------------------------------------------------------

def _bar(epoch, close=27000.0):
    return {"time": int(epoch), "open": close, "high": close,
            "low": close, "close": close, "volume": 10}


def _bars(start_et, minutes, skip=()):
    """Consecutive 1m bars from an ET datetime; `skip` holds minute
    offsets to omit (gap fixtures)."""
    start = start_et.timestamp()
    return [_bar(start + 60 * i) for i in range(minutes) if i not in skip]


def _feed(bars, fetched_at=None, tick=None):
    return {"bars": bars, "bars_fetched_at": fetched_at, "tick": tick}


def _snapshot(now, feed=None, candles=None, receiver=None):
    return {"now": now, "feed": feed, "candles": candles,
            "receiver": receiver}


def _by_condition(records):
    return {r["watched_condition"]: r for r in records}


MON_0930 = datetime(2026, 12, 7, 9, 30, tzinfo=ET)   # Monday session
MON_1035 = datetime(2026, 12, 7, 10, 35, tzinfo=ET)


# ---------------------------------------------------------------------------
# Freshness bands
# ---------------------------------------------------------------------------

def test_fresh_within_stated_delay():
    bars = _bars(MON_0930, 60)  # 09:30..10:29
    now = datetime(2026, 12, 7, 10, 34, tzinfo=ET)  # delay 300s
    recs = _by_condition(evaluate_cycle(_snapshot(now, feed=_feed(bars))))
    v = recs["dashboard_feed_freshness"]
    assert v["classification"] == "FRESH"
    assert v["observation"]["measured_delay_seconds"] == 300.0
    assert v["data_label"] == "DELAYED-ESTIMATE"


def test_delayed_within_tolerance():
    bars = _bars(MON_0930, 60)
    now = datetime(2026, 12, 7, 10, 41, 30, tzinfo=ET)  # delay 750s
    recs = _by_condition(evaluate_cycle(_snapshot(now, feed=_feed(bars))))
    assert recs["dashboard_feed_freshness"]["classification"] == \
        "DELAYED-WITHIN-TOLERANCE"


def test_stale_beyond_threshold():
    bars = _bars(MON_0930, 60)
    now = datetime(2026, 12, 7, 11, 29, tzinfo=ET)  # delay 3600s
    recs = _by_condition(evaluate_cycle(_snapshot(now, feed=_feed(bars))))
    assert recs["dashboard_feed_freshness"]["classification"] == "STALE"


def test_source_down_no_bars_no_fetch():
    now = MON_1035
    recs = _by_condition(evaluate_cycle(
        _snapshot(now, feed=_feed([], fetched_at=None))))
    assert recs["dashboard_feed_freshness"]["classification"] == \
        "SOURCE-DOWN"
    assert recs["session_bar_gaps"]["classification"] == "UNVERIFIABLE"


def test_source_down_fetch_returned_zero_bars():
    now = MON_1035
    recs = _by_condition(evaluate_cycle(
        _snapshot(now, feed=_feed([], fetched_at=now.timestamp() - 30))))
    v = recs["dashboard_feed_freshness"]
    assert v["classification"] == "SOURCE-DOWN"
    assert "zero bars" in v["uncertainty"]


def test_feed_absent_is_unverifiable():
    recs = _by_condition(evaluate_cycle(_snapshot(MON_1035, feed=None)))
    assert recs["dashboard_feed_freshness"]["classification"] == \
        "UNVERIFIABLE"
    assert recs["dashboard_feed_freshness"]["confidence"] <= \
        cfg.UNMEASURABLE_CONFIDENCE_CAP


def test_future_dated_bar_is_unverifiable_not_fresh():
    bars = _bars(MON_0930, 60)
    now = datetime(2026, 12, 7, 10, 0, tzinfo=ET)  # newest bar 29m ahead
    recs = _by_condition(evaluate_cycle(_snapshot(now, feed=_feed(bars))))
    assert recs["dashboard_feed_freshness"]["classification"] == \
        "UNVERIFIABLE"


# ---------------------------------------------------------------------------
# Benchmark: the Dec 6-7, 2026 frozen-feed incident (spec §A2 pass bar)
# ---------------------------------------------------------------------------

def _friday_bars():
    # Friday Dec 4, 2026: full RTH session 09:30..15:59 plus the final
    # 16:59 bar the feed froze on.
    bars = _bars(datetime(2026, 12, 4, 9, 30, tzinfo=ET), 390)
    bars.append(_bar(datetime(2026, 12, 4, 16, 59, tzinfo=ET)
                     .timestamp()))
    return bars


@pytest.mark.parametrize("now", [
    datetime(2026, 12, 6, 18, 0, tzinfo=ET),    # Sunday reopen
    datetime(2026, 12, 6, 20, 30, tzinfo=ET),   # Sunday evening
    datetime(2026, 12, 6, 23, 59, tzinfo=ET),   # Sunday night
    datetime(2026, 12, 7, 3, 5, tzinfo=ET),     # Monday pre-dawn check
])
def test_frozen_feed_incident_replay_is_stale_never_fresh(now):
    recs = _by_condition(evaluate_cycle(
        _snapshot(now, feed=_feed(_friday_bars()))))
    v = recs["dashboard_feed_freshness"]
    assert v["classification"] == "STALE"
    assert v["classification"] != "FRESH"
    assert v["observation"]["measured_delay_seconds"] > \
        cfg.STALE_THRESHOLD_SECONDS


# ---------------------------------------------------------------------------
# Session gap detection
# ---------------------------------------------------------------------------

def test_gap_detection_counts_missing_minutes():
    bars = _bars(MON_0930, 60, skip={15, 16, 30})  # 09:45, 09:46, 10:00
    recs = _by_condition(evaluate_cycle(
        _snapshot(MON_1035, feed=_feed(bars))))
    g = recs["session_bar_gaps"]
    assert g["classification"] == "GAP"
    assert g["observation"]["missing_minutes"] == 3
    assert any("09:45" in ref for ref in g["evidence_refs"])
    # GAP outranks the in-tolerance freshness band on the verdict too
    assert recs["dashboard_feed_freshness"]["classification"] == "GAP"


def test_complete_session_interior_has_no_gap():
    bars = _bars(MON_0930, 60)
    recs = _by_condition(evaluate_cycle(
        _snapshot(MON_1035, feed=_feed(bars))))
    g = recs["session_bar_gaps"]
    assert g["classification"] == "FRESH"
    assert g["observation"]["missing_minutes"] == 0


def test_gaps_outside_session_window_are_not_counted():
    # Bars only after 16:00 (Globex evening) — no in-session pair to
    # evaluate; the gap check files UNVERIFIABLE, never a fake GAP.
    bars = _bars(datetime(2026, 12, 7, 18, 0, tzinfo=ET), 30)
    now = datetime(2026, 12, 7, 18, 35, tzinfo=ET)
    recs = _by_condition(evaluate_cycle(_snapshot(now, feed=_feed(bars))))
    assert recs["session_bar_gaps"]["classification"] == "UNVERIFIABLE"


# ---------------------------------------------------------------------------
# Receiver health
# ---------------------------------------------------------------------------

def _receiver(now, age_seconds, ok=True, never=False):
    if never:
        return {"receiver_live": False, "last_inbound": None,
                "last_success": None, "last_failure": None,
                "never_received": True}
    ts = (now - timedelta(seconds=age_seconds)).astimezone(
        timezone.utc).isoformat()
    last = {"ts": ts, "ok": ok, "status": 200 if ok else 500,
            "action": "strategy_b", "source": "TradingView"}
    return {"receiver_live": age_seconds <= 900, "last_inbound": last,
            "last_success": last if ok else None,
            "last_failure": None if ok else last,
            "never_received": False}


def test_receiver_live_and_ok_is_fresh():
    recs = _by_condition(evaluate_cycle(_snapshot(
        MON_1035, receiver=_receiver(MON_1035, 120))))
    r = recs["signals_receiver_health"]
    assert r["classification"] == "FRESH"
    assert r["data_label"] == "PAPER"


def test_receiver_quiet_beyond_cutoff_is_stale():
    recs = _by_condition(evaluate_cycle(_snapshot(
        MON_1035, receiver=_receiver(MON_1035, 2000))))
    assert recs["signals_receiver_health"]["classification"] == "STALE"


def test_receiver_never_received_is_source_down():
    recs = _by_condition(evaluate_cycle(_snapshot(
        MON_1035, receiver=_receiver(MON_1035, 0, never=True))))
    assert recs["signals_receiver_health"]["classification"] == \
        "SOURCE-DOWN"


def test_receiver_last_inbound_failed_is_degraded():
    recs = _by_condition(evaluate_cycle(_snapshot(
        MON_1035, receiver=_receiver(MON_1035, 120, ok=False))))
    assert recs["signals_receiver_health"]["classification"] == \
        "DELAYED-WITHIN-TOLERANCE"


def test_receiver_absent_is_unverifiable():
    recs = _by_condition(evaluate_cycle(_snapshot(MON_1035,
                                                  receiver=None)))
    assert recs["signals_receiver_health"]["classification"] == \
        "UNVERIFIABLE"


# ---------------------------------------------------------------------------
# TradingView leg + label honesty
# ---------------------------------------------------------------------------

def test_tradingview_leg_is_unverifiable_with_reason():
    recs = _by_condition(evaluate_cycle(_snapshot(MON_1035)))
    tv = recs["tradingview_live_cme_leg"]
    assert tv["classification"] == "UNVERIFIABLE"
    assert tv["confidence"] <= cfg.UNMEASURABLE_CONFIDENCE_CAP
    assert "signed-in" in tv["uncertainty"]


def test_no_record_upgrades_delayed_data_to_live():
    bars = _bars(MON_0930, 60)
    records = evaluate_cycle(_snapshot(
        MON_1035, feed=_feed(bars),
        receiver=_receiver(MON_1035, 60)))
    for r in records:
        if r["data_label"] == "LIVE-CME":
            # The only LIVE-CME-labeled record is the TradingView leg,
            # and it must be UNVERIFIABLE — never a live claim.
            assert r["classification"] == "UNVERIFIABLE"
        if r["watched_condition"].startswith("dashboard_feed"):
            assert r["data_label"] == "DELAYED-ESTIMATE"


# ---------------------------------------------------------------------------
# Cross-check disagreements
# ---------------------------------------------------------------------------

def test_candles_surface_disagreement_is_recorded_not_resolved():
    bars = _bars(MON_0930, 60)
    now = datetime(2026, 12, 7, 11, 29, tzinfo=ET)  # delay 3600 -> STALE
    candles = {"last_bar_time": int(bars[-1]["time"]), "stale": False,
               "source": "yahoo:NQ=F", "candles": bars}
    recs = _by_condition(evaluate_cycle(
        _snapshot(now, feed=_feed(bars), candles=candles)))
    v = recs["dashboard_feed_freshness"]
    assert v["classification"] == "STALE"
    assert any("candles surface" in d for d in v["disagreements"])


# ---------------------------------------------------------------------------
# Envelope shape + purity
# ---------------------------------------------------------------------------

_REQUIRED = {"agent_id", "timestamp_et", "timestamp_utc", "instrument",
             "timeframe", "data_source", "data_label", "observation",
             "classification", "evidence_refs", "confidence",
             "confidence_basis", "uncertainty", "disagreements",
             "status_rung", "watched_condition", "source_feed",
             "engine_version", "session_basis"}


def test_every_record_carries_the_required_fields():
    bars = _bars(MON_0930, 60)
    records = evaluate_cycle(_snapshot(
        MON_1035, feed=_feed(bars),
        receiver=_receiver(MON_1035, 60)))
    assert len(records) == 4
    for r in records:
        assert _REQUIRED <= set(r), r["watched_condition"]
        assert r["agent_id"] == "A2"
        assert r["data_label"]            # spec A3: never missing
        assert r["evidence_refs"]         # spec A3: never missing
        assert r["uncertainty"]           # spec A3: never omitted
        assert 0.0 <= r["confidence"] <= 1.0


def test_evaluate_cycle_never_mutates_its_input():
    bars = _bars(MON_0930, 60, skip={15})
    snap = _snapshot(MON_1035, feed=_feed(bars),
                     receiver=_receiver(MON_1035, 60))
    before = copy.deepcopy(snap)
    evaluate_cycle(snap)
    assert snap == before


def test_missing_now_files_unverifiable_not_a_guess():
    records = evaluate_cycle({"feed": _feed(_bars(MON_0930, 60))})
    assert all(r["classification"] == "UNVERIFIABLE" for r in records)


def test_config_thresholds_are_ordered_and_sourced():
    assert 0 < cfg.STATED_DELAY_SECONDS < cfg.STALE_THRESHOLD_SECONDS
    assert cfg.UNMEASURABLE_CONFIDENCE_CAP <= 0.50
    assert cfg.RECEIVER_LIVE_CUTOFF_SECONDS == 900.0


# ---------------------------------------------------------------------------
# Structural proof — no authority, no I/O, no repo imports
# ---------------------------------------------------------------------------

_PACKAGE_DIR = Path(__file__).resolve().parents[1] / "market_data"

_ALLOWED_IMPORT_ROOTS = {"__future__", "datetime", "zoneinfo",
                         "typing", "market_data"}

_FORBIDDEN_CALLABLES = {
    # bridge / engine write & execution paths (live main, efdfa59a)
    "execute_record", "_execute_record_locked", "on_price",
    "_on_price_locked", "set_automation_paused", "grant_risk_approval",
    "revoke_risk_approval", "expire_risk_approval", "_journal",
    "journal_analyst_entry", "_open_b_position_locked",
    "_book_close_locked", "_time_exit_locked",
    # generic write / process / network capabilities
    "place_order", "submit_order", "urlopen", "request", "connect",
    "system", "popen", "execute", "executemany", "exec", "eval",
    "open", "__import__",
}

_FORBIDDEN_MODULES = {
    "paper_bridge", "paper_bridge_api", "server", "signal_pipeline",
    "signal_contract", "strategy_engine", "strategy_rules",
    "shadow_mode", "shadow_api", "analyst_ai", "analyst_intelligence",
    "analyst_wiring", "market_feed", "sqlite3", "requests", "urllib",
    "socket", "subprocess", "os", "sys", "io", "pathlib", "json",
    "http", "httpx",
}


def _package_trees():
    files = sorted(_PACKAGE_DIR.glob("*.py"))
    assert files, "market_data package not found"
    return {f.name: ast.parse(f.read_text()) for f in files}


def test_no_forbidden_imports():
    for name, tree in _package_trees().items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    assert root in _ALLOWED_IMPORT_ROOTS, \
                        f"{name}: forbidden import {alias.name}"
                    assert root not in _FORBIDDEN_MODULES
            elif isinstance(node, ast.ImportFrom):
                if node.level:  # relative import: stays in the package
                    roots = {(node.module or "").split(".")[0]} \
                        if node.module else \
                        {a.name.split(".")[0] for a in node.names}
                    assert roots <= {"config", "market_data", ""}, \
                        f"{name}: relative import escapes the package"
                else:
                    root = (node.module or "").split(".")[0]
                    assert root in _ALLOWED_IMPORT_ROOTS, \
                        f"{name}: forbidden import from {node.module}"
                    assert root not in _FORBIDDEN_MODULES


def test_no_execution_or_write_calls():
    for name, tree in _package_trees().items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                called = None
                if isinstance(func, ast.Name):
                    called = func.id
                elif isinstance(func, ast.Attribute):
                    called = func.attr
                assert called not in _FORBIDDEN_CALLABLES, \
                    f"{name}: forbidden call {called}"
            if isinstance(node, ast.Attribute):
                assert node.attr not in _FORBIDDEN_CALLABLES, \
                    f"{name}: forbidden attribute {node.attr}"


def test_market_data_imports_nothing_from_the_repo():
    import sys
    before = set(sys.modules)
    import importlib
    importlib.import_module("market_data.market_data")
    importlib.import_module("market_data.config")
    new = set(sys.modules) - before
    leaked = {m for m in new
              if m.split(".")[0] in _FORBIDDEN_MODULES}
    assert leaked == set(), \
        f"market_data import leaked repo modules: {leaked}"
