"""Agent A7 — Cross-Market Intelligence tests.

Covers the stage-6 acceptance conditions (Zelator, Dec 8, 2026):
same-timestamp, same-label comparison and the ten-to-one
instrument-family rule, implemented and tested before any divergence
conclusion is relied on. Plus the founder's Gate 5 pattern: divergence
is a WARNING requiring extra confirmation, never an auto-rejection.

Fixtures mirror the REAL feed bar shape of live main (efdfa59a):
``market_feed._build_bars`` dicts ``{time (epoch, bucket start),
open, high, low, close, volume}``, and the parsed news-calendar shape
of ``intelligence_layer.news_calendar.load_calendar`` (``date`` as a
date, ``time_et`` as a time). No live ES/MES feed exists in the
codebase — every bar here is a fixture in the real shape, and the
evidence note says so.
"""

import ast
import copy
from datetime import date, datetime, time as dt_time
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from cross_market import config as cfg
from cross_market.cross_market import (
    CrossFamilyComparisonRefused, compare_pair, family_of, validate_pair)

ET = ZoneInfo("America/New_York")

# Monday Dec 7, 2026, 09:30 ET — a session inside the seeded
# news-calendar coverage window, so news fixtures stay honest.
T0 = int(datetime(2026, 12, 7, 9, 30, tzinfo=ET).timestamp())


# ---------------------------------------------------------------------------
# Fixture builders — real feed shape
# ---------------------------------------------------------------------------

def make_bars(start_epoch, closes, *, open0=None, volume=100):
    """Feed-shaped bars: consecutive 1m buckets from ``start_epoch``."""
    bars = []
    prev = open0 if open0 is not None else closes[0]
    for i, close in enumerate(closes):
        o = prev
        bars.append({"time": start_epoch + 60 * i,
                     "open": o, "high": max(o, close) + 0.25,
                     "low": min(o, close) - 0.25, "close": close,
                     "volume": volume})
        prev = close
    return bars


def make_leg(instrument, bars, *, source="dashboard feed (Yahoo NQ=F)",
             label="DELAYED-ESTIMATE"):
    return {"instrument": instrument, "bars": bars,
            "data_source": source, "data_label": label}


def nq_mnq_pair(*, mnq_closes=(100.75, 101.50), nq_closes=(100.50, 101.25)):
    """Both legs rising over the same two matched timestamps."""
    nq = make_leg("NQ", make_bars(T0, list(nq_closes), open0=100.00),
                  source="TradingView (CME)", label="LIVE-CME")
    mnq = make_leg("MNQ", make_bars(T0, list(mnq_closes), open0=100.00),
                   source="TradingView (CME)", label="LIVE-CME")
    return nq, mnq


# ---------------------------------------------------------------------------
# Family rule — the structural refusal
# ---------------------------------------------------------------------------

def test_family_registry():
    assert family_of("NQ") == "NQ" and family_of("MNQ") == "NQ"
    assert family_of("ES") == "ES" and family_of("MES") == "ES"
    assert family_of("CL") is None


@pytest.mark.parametrize("a,b", [("ES", "MNQ"), ("MNQ", "ES"),
                                 ("ES", "NQ"), ("NQ", "MES"),
                                 ("MNQ", "MES"), ("CL", "MNQ")])
def test_cross_family_comparison_is_refused(a, b):
    with pytest.raises(CrossFamilyComparisonRefused):
        validate_pair(a, b)
    leg_a = make_leg(a, make_bars(T0, [100.0, 101.0], open0=99.0))
    leg_b = make_leg(b, make_bars(T0, [100.0, 101.0], open0=99.0))
    with pytest.raises(CrossFamilyComparisonRefused):
        compare_pair(leg_a, leg_b)


def test_same_instrument_is_not_a_pair():
    with pytest.raises(ValueError):
        validate_pair("MNQ", "MNQ")


@pytest.mark.parametrize("a,b", [("NQ", "MNQ"), ("MNQ", "NQ"),
                                 ("ES", "MES"), ("MES", "ES")])
def test_family_pairs_are_accepted(a, b):
    assert validate_pair(a, b) in ("NQ", "ES")


# ---------------------------------------------------------------------------
# Matched-timestamp comparison
# ---------------------------------------------------------------------------

def test_matched_timestamp_aligned_comparison():
    nq, mnq = nq_mnq_pair()
    rec = compare_pair(nq, mnq)
    assert rec["classification"] == cfg.DIVERGENCE_ALIGNED
    obs = rec["observation"]
    assert obs["matched_bars"] == 2
    assert obs["legs"]["NQ"]["window_move_points"] == pytest.approx(1.25)
    assert obs["legs"]["MNQ"]["window_move_points"] == pytest.approx(1.50)
    assert obs["spread_points_at_last_matched"] == pytest.approx(-0.25)
    # Both evidence refs cite the SAME bar-start instant (contract §2.2).
    starts = {r["bar_start_et"] for r in rec["evidence_refs"]}
    assert len(starts) == 1
    assert rec["warning"]["active"] is False


def test_divergent_pair_is_a_warning_never_a_rejection():
    nq = make_leg("NQ", make_bars(T0, [101.0, 102.0], open0=100.0),
                  source="TradingView (CME)", label="LIVE-CME")
    mnq = make_leg("MNQ", make_bars(T0, [99.0, 98.0], open0=100.0),
                   source="TradingView (CME)", label="LIVE-CME")
    rec = compare_pair(nq, mnq)
    assert rec["classification"] == cfg.DIVERGENCE_DIVERGENT
    w = rec["warning"]
    assert w["active"] is True
    assert w["semantics"] == "WARNING_ONLY"
    assert w["auto_reject"] is False
    assert w["feeds_execution"] is False
    # No key anywhere in the record is an execution or rejection
    # field — the only reject-shaped key is the warning block's own
    # auto_reject flag, asserted False above.
    def keys(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                yield k
                yield from keys(v)
        elif isinstance(obj, list):
            for v in obj:
                yield from keys(v)
    bad = {k for k in keys(rec)
           if any(s in k for s in ("order", "execute", "trade_signal",
                                   "decision_gate", "block"))}
    assert bad == set()


def test_es_mes_family_pair_compares():
    es = make_leg("ES", make_bars(T0, [6001.0, 6002.0], open0=6000.0),
                  source="TradingView (CME)", label="LIVE-CME")
    mes = make_leg("MES", make_bars(T0, [6001.25, 6002.25], open0=6000.0),
                   source="TradingView (CME)", label="LIVE-CME")
    rec = compare_pair(es, mes)
    assert rec["observation"]["family"] == "ES"
    assert rec["classification"] == cfg.DIVERGENCE_ALIGNED


def test_one_sided_when_one_leg_is_flat():
    nq = make_leg("NQ", make_bars(T0, [101.0], open0=100.0),
                  source="TradingView (CME)", label="LIVE-CME")
    mnq = make_leg("MNQ", make_bars(T0, [100.0], open0=100.0),
                   source="TradingView (CME)", label="LIVE-CME")
    rec = compare_pair(nq, mnq)
    assert rec["classification"] == cfg.DIVERGENCE_ONE_SIDED


# ---------------------------------------------------------------------------
# Same timestamp — mismatches are UNVERIFIABLE, never compared
# ---------------------------------------------------------------------------

def test_mismatched_comparison_instant_is_unverifiable():
    nq, mnq = nq_mnq_pair()
    mnq["bars"] = mnq["bars"][1:]  # MNQ lacks the T0 bar
    rec = compare_pair(nq, mnq, at_epoch=T0)
    assert rec["classification"] == cfg.CLASSIFICATION_UNVERIFIABLE
    assert "TIMESTAMP_MISMATCH" in rec["observation"]["reason"]
    assert "MNQ" in rec["observation"]["reason"]
    assert "divergence_state" not in rec["observation"]
    assert rec["confidence"] == 0.0
    assert rec["evidence_refs"] == []


def test_no_timestamp_overlap_is_unverifiable():
    nq = make_leg("NQ", make_bars(T0, [101.0], open0=100.0))
    mnq = make_leg("MNQ", make_bars(T0 + 3600, [101.0], open0=100.0))
    rec = compare_pair(nq, mnq)
    assert rec["classification"] == cfg.CLASSIFICATION_UNVERIFIABLE
    assert "NO_MATCHED_TIMESTAMPS" in rec["observation"]["reason"]


def test_partial_overlap_compares_only_matched_bars():
    nq = make_leg("NQ", make_bars(T0, [101.0, 102.0, 103.0], open0=100.0),
                  source="TradingView (CME)", label="LIVE-CME")
    mnq = make_leg("MNQ", make_bars(T0 + 60, [102.0, 103.0], open0=101.0),
                   source="TradingView (CME)", label="LIVE-CME")
    rec = compare_pair(nq, mnq)
    assert rec["observation"]["matched_bars"] == 2
    assert rec["classification"] == cfg.DIVERGENCE_ALIGNED


# ---------------------------------------------------------------------------
# Same label — reliance grade
# ---------------------------------------------------------------------------

def test_same_label_comparison_is_reliance_grade():
    nq, mnq = nq_mnq_pair()
    rec = compare_pair(nq, mnq)
    assert rec["provenance"]["label_match"] is True
    assert rec["provenance"]["reliance"] == "RELIANCE_GRADE"
    assert rec["confidence"] == pytest.approx(
        cfg.CONFIDENCE_SAME_LABEL["LIVE-CME"])


def test_mixed_labels_reduced_confidence_and_named():
    nq = make_leg("NQ", make_bars(T0, [101.0], open0=100.0),
                  source="TradingView (CME)", label="LIVE-CME")
    mnq = make_leg("MNQ", make_bars(T0, [101.0], open0=100.0))
    rec = compare_pair(nq, mnq)
    assert rec["data_label"] == "MIXED"
    assert rec["confidence"] == pytest.approx(cfg.CONFIDENCE_MIXED_LABEL)
    assert rec["confidence"] <= 0.50
    assert rec["provenance"]["reliance"] == "NOT_RELIANCE_GRADE"
    assert "mismatch" in rec["uncertainty"]


# ---------------------------------------------------------------------------
# News proximity — approved calendar shape only
# ---------------------------------------------------------------------------

def _calendar_event(day, hh, mm, name="CPI", tier=1):
    # Parsed shape of intelligence_layer.news_calendar.load_calendar.
    return {"date": day, "time_et": dt_time(hh, mm), "name": name,
            "tier": tier, "source": "fixture (approved-calendar shape)"}


def test_news_event_window():
    nq, mnq = nq_mnq_pair()
    # Decision instant is the close of the last matched bar: 09:32 ET.
    events = [_calendar_event(date(2026, 12, 7), 9, 45,
                              name="Employment Trends Index")]
    rec = compare_pair(nq, mnq, news_events=events)
    assert rec["news_proximity"]["state"] == cfg.NEWS_EVENT_WINDOW
    assert rec["news_proximity"]["event"]["name"] == \
        "Employment Trends Index"


def test_news_clear_when_calendar_supplied_and_nothing_near():
    nq, mnq = nq_mnq_pair()
    events = [_calendar_event(date(2026, 12, 7), 14, 0, name="FOMC")]
    rec = compare_pair(nq, mnq, news_events=events)
    assert rec["news_proximity"]["state"] == cfg.NEWS_CLEAR


def test_news_uncovered_when_no_calendar_supplied():
    nq, mnq = nq_mnq_pair()
    rec = compare_pair(nq, mnq)
    assert rec["news_proximity"]["state"] == cfg.NEWS_UNCOVERED
    assert "UNCOVERED" in rec["uncertainty"]


# ---------------------------------------------------------------------------
# Envelope shape (interface contract §1.1)
# ---------------------------------------------------------------------------

def test_envelope_shape():
    nq, mnq = nq_mnq_pair()
    rec = compare_pair(nq, mnq)
    for field in ("agent_id", "timestamp_et", "timestamp_utc",
                  "instrument", "timeframe", "data_source", "data_label",
                  "observation", "classification", "evidence_refs",
                  "confidence", "confidence_basis", "uncertainty",
                  "disagreements", "status_rung", "provenance"):
        assert field in rec, field
    assert rec["agent_id"] == "A7"
    assert rec["data_label"]  # never empty — malformed without it (§1.1)
    assert rec["uncertainty"]  # stated, never omitted
    assert rec["status_rung"] == "BUILT"  # never higher than evidence
    prov = rec["provenance"]
    assert prov["engine_version"] == cfg.ENGINE_VERSION
    assert prov["session_basis"] == "SPEC_SESSION"
    assert set(prov["source_feed"]) == {"NQ", "MNQ"}


def test_input_purity():
    nq, mnq = nq_mnq_pair()
    before = copy.deepcopy((nq, mnq))
    compare_pair(nq, mnq)
    assert (nq, mnq) == before


# ---------------------------------------------------------------------------
# Structural no-execution-path proof (mirrors the Sentinel's pattern)
# ---------------------------------------------------------------------------

_PACKAGE_DIR = Path(__file__).resolve().parent.parent / "cross_market"

_ALLOWED_IMPORT_ROOTS = {"__future__", "copy", "datetime", "typing",
                         "zoneinfo", "cross_market"}

_FORBIDDEN_MODULES = {
    "paper_bridge", "paper_bridge_api", "server", "signal_pipeline",
    "signal_contract", "strategy_engine", "strategy_rules",
    "pipeline_ingest", "ati", "bot_b", "requests", "urllib",
    "http", "socket", "sqlite3", "os", "sys", "subprocess",
    "intelligence_layer", "market_feed",
}

_FORBIDDEN_CALLABLES = {
    "place_order", "submit_order", "execute", "execute_trade", "buy",
    "sell", "open", "write", "insert", "update", "delete", "commit",
    "post", "send", "emit_signal", "journal_write",
}


def _package_trees():
    files = sorted(_PACKAGE_DIR.glob("*.py"))
    assert files, "cross_market package not found"
    return {f.name: ast.parse(f.read_text()) for f in files}


def test_no_forbidden_imports():
    for name, tree in _package_trees().items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    assert root in _ALLOWED_IMPORT_ROOTS, (name, alias.name)
                    assert root not in _FORBIDDEN_MODULES
            elif isinstance(node, ast.ImportFrom):
                if node.level:  # relative import — inside the package
                    continue
                root = (node.module or "").split(".")[0]
                assert root in _ALLOWED_IMPORT_ROOTS, (name, node.module)
                assert root not in _FORBIDDEN_MODULES


def test_no_forbidden_calls_or_attributes():
    for name, tree in _package_trees().items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                called = None
                if isinstance(func, ast.Name):
                    called = func.id
                elif isinstance(func, ast.Attribute):
                    called = func.attr
                assert called not in _FORBIDDEN_CALLABLES, (name, called)
            if isinstance(node, ast.Attribute):
                assert node.attr not in _FORBIDDEN_CALLABLES, \
                    (name, node.attr)
