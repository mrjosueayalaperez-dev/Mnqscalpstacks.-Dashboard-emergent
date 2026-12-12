"""Agent A8 — Independent Validation Intelligence — tests.

A8's own spec testing criteria (eight-agent spec §A4, A8) are
planted-error tests: sessions seeded with a stale feed, a
boundary-allocation error, and a mislabeled estimate — A8 must catch
all three classes. This suite plants each class in fixture records
shaped exactly like the shared A3 envelope (interface contract
§1.1), plus the structural independence proof: A8 imports NOTHING
from the agents it validates, re-implementing
ESTIMATOR_CLOSE_POSITION_V1 from the contract text (§3.5) in its own
package.

Fixture arithmetic (hand-computed, independent of the code under
test): the 10:15 ET bar O 26500 / H 26510 / L 26490 / C 26505 /
V 1000 has range 20, buy_fraction (26505 − 26490) / 20 = 0.75, so
buy 750, sell 250, delta +500 under ESTIMATOR_CLOSE_POSITION_V1.
"""

import ast
import copy
from datetime import datetime, timezone
from pathlib import Path

import pytest

from validator import config as cfg
from validator.validator import _close_position_split, validate_records

NOW = datetime(2026, 12, 8, 15, 30, tzinfo=timezone.utc)  # 10:30 AM ET


# ---------------------------------------------------------------------------
# Fixtures — real envelope shapes (contract §1.1, §1.5)
# ---------------------------------------------------------------------------

def make_bar(ts="2026-12-08T10:15:00-05:00", *, o=26500.0, h=26510.0,
             lo=26490.0, c=26505.0, v=1000.0, with_volume=True):
    bar = {"ts": ts, "open": o, "high": h, "low": lo, "close": c,
           "timeframe": "1m", "session_date": ts[:10]}
    if with_volume:
        bar["volume"] = v
    return bar


def make_a4_record(**overrides):
    """A correct A4 footprint/delta record over the 10:15 bar."""
    record = {
        "agent_id": "A4",
        "event_id": "evt-a4-correct",
        "timestamp_et": "2026-12-08T10:16:05-05:00",
        "timestamp_utc": "2026-12-08T15:16:05+00:00",
        "instrument": "MNQ (MNQZ6)",
        "timeframe": "1m",
        "data_source": "Dashboard feed (Yahoo NQ=F)",
        "data_label": "DELAYED-ESTIMATE",
        "observation": {
            "bar_start_et": "2026-12-08T10:15:00-05:00",
            "session_date": "2026-12-08",
            "volume": 1000.0, "buy_volume": 750.0,
            "sell_volume": 250.0, "delta": 500.0,
        },
        "classification": "DELTA_POSITIVE",
        "evidence_refs": ["bar (2026-12-08, 10:15 ET, 1m)"],
        "confidence": 0.65,
        "confidence_basis": "bar-derived estimator output on a "
                            "delayed feed",
        "uncertainty": "volume is E-mini NQ volume, not MNQ volume; "
                       "buy/sell splits are estimator output, not "
                       "exchange-reported bid/ask",
        "disagreements": [],
        "status_rung": "BUILT",
        "provenance": {
            "source_feed": "Dashboard feed (Yahoo NQ=F)",
            "estimator": "ESTIMATOR_CLOSE_POSITION_V1",
            "session_basis": "[09:30, 16:00) ET, bar-start naming",
        },
    }
    record.update(overrides)
    return record


def make_ladder_record(**overrides):
    """A correct A3 tape-ladder record (estimated mode, §5.4)."""
    record = {
        "agent_id": "A3",
        "event_id": "evt-a3-ladder",
        "timestamp_et": "2026-12-08T10:20:00-05:00",
        "timestamp_utc": "2026-12-08T15:20:00+00:00",
        "instrument": "MNQ (MNQZ6)",
        "timeframe": "session",
        "data_source": "Dashboard feed (Yahoo NQ=F) via ladder builder",
        "data_label": "DELAYED-ESTIMATE",
        "observation": {"poc": 26500.0, "levels": 22},
        "classification": "TAPE_LADDER_LEVELS",
        "evidence_refs": ["session bars 2026-12-08 via ladder builder"],
        "confidence": 0.55,
        "confidence_basis": "tape-derived estimates from 1m bars",
        "uncertainty": "tape ladder — estimated; the feed carries "
                       "no bid/ask and no resting orders",
        "disagreements": [],
        "status_rung": "BUILT",
        "provenance": {
            "source_feed": "Dashboard feed (Yahoo NQ=F)",
            "source_kind": "DOM_LADDER",
            "estimator": "ESTIMATOR_CLOSE_POSITION_V1",
            "session_basis": "[09:30, 16:00) ET, bar-start naming",
        },
    }
    record.update(overrides)
    return record


def verdicts_for(result, ref_part, check=None):
    out = []
    for rec in result["records"]:
        if ref_part not in rec["checked_record_ref"]:
            continue
        if check and rec["check"] != check:
            continue
        out.append(rec)
    return out


def rollup_of(result, ref_part):
    """Worst verdict among a claim's check records, by A8 severity."""
    severity = {"CONFIRMED": 0, "UNVERIFIABLE": 1, "DISCREPANCY": 2}
    hits = [r for r in result["records"]
            if ref_part in r["checked_record_ref"]
            and r["check"] != "cycle_coverage"]
    assert hits, f"no verdicts for {ref_part}"
    return max(hits, key=lambda r: severity[r["classification"]])[
        "classification"]


# ---------------------------------------------------------------------------
# The estimator, re-implemented — contract §3.5 arithmetic
# ---------------------------------------------------------------------------

def test_estimator_matches_contract_formula():
    split = _close_position_split(make_bar())
    assert split == {"buy_volume": 750.0, "sell_volume": 250.0,
                     "delta": 500.0, "volume": 1000.0}
    # Flat bar, close >= open: all volume to the buy side.
    flat_up = _close_position_split(make_bar(o=100.0, h=100.0, lo=100.0,
                                             c=100.0, v=40.0))
    assert flat_up["buy_volume"] == 40.0 and flat_up["sell_volume"] == 0.0
    # Flat bar, close < open is impossible with O=H=L=C; use a
    # zero-range bar from the feed shape (time epoch) instead.
    down = _close_position_split({"time": 1796638500, "open": 100.0,
                                  "high": 100.0, "low": 100.0,
                                  "close": 99.0, "volume": 10.0})
    assert down["buy_volume"] == 0.0 and down["sell_volume"] == 10.0
    # No volume: no split can be re-derived.
    assert _close_position_split(make_bar(with_volume=False)) is None


# ---------------------------------------------------------------------------
# AGREE — a correct record is confirmed, with re-derived values cited
# ---------------------------------------------------------------------------

def test_correct_record_is_confirmed():
    result = validate_records([make_bar()], [make_a4_record()], now=NOW)
    assert result["cycle_status"] == "CONFIRMED"
    assert result["coverage"]["claims_made"] == 1
    assert result["coverage"]["claims_checked"] == 1
    assert result["coverage"]["claims_confirmed"] == 1
    est = verdicts_for(result, "evt-a4-correct",
                       "estimator_rederivation")
    assert len(est) == 1 and est[0]["classification"] == "CONFIRMED"
    assert est[0]["rederived_value"]["buy_volume"] == 750.0
    assert est[0]["rederived_value"]["delta"] == 500.0
    assert est[0]["verdict_alias"] == "AGREE"


def test_correct_record_with_frontend_spelling_is_confirmed():
    record = make_a4_record()
    record["observation"] = {
        "bar_start_et": "2026-12-08T10:15:00-05:00",
        "session_date": "2026-12-08",
        "buy": 750.0, "sell": 250.0, "delta": 500.0,
    }
    result = validate_records([make_bar()], [record], now=NOW)
    assert rollup_of(result, "evt-a4-correct") == "CONFIRMED"


def test_ladder_record_correctly_labeled_is_confirmed():
    result = validate_records([make_bar()], [make_ladder_record()],
                              now=NOW)
    assert rollup_of(result, "evt-a3-ladder") == "CONFIRMED"


# ---------------------------------------------------------------------------
# DISAGREE — planted errors are caught, with numbers
# ---------------------------------------------------------------------------

def test_tampered_split_is_discrepancy_with_values():
    record = make_a4_record()
    record["observation"] = dict(record["observation"],
                                 buy_volume=900.0)
    result = validate_records([make_bar()], [record], now=NOW)
    est = verdicts_for(result, "evt-a4-correct",
                       "estimator_rederivation")
    assert len(est) == 1 and est[0]["classification"] == "DISCREPANCY"
    assert est[0]["claimed_value"]["buy_volume"] == 900.0
    assert est[0]["rederived_value"]["buy_volume"] == 750.0
    assert est[0]["verdict_alias"] == "DISAGREE"
    assert result["coverage"]["claims_discrepancy"] == 1


def test_conservation_break_is_discrepancy():
    # Boundary-allocation class: buy and sell each look plausible but
    # no longer reconcile to the bar's volume (Dec 6, 2026 bug class).
    record = make_a4_record()
    record["observation"] = dict(record["observation"],
                                 buy_volume=750.0, sell_volume=350.0,
                                 delta=400.0)
    result = validate_records([make_bar()], [record], now=NOW)
    est = verdicts_for(result, "evt-a4-correct",
                       "estimator_rederivation")
    assert est[0]["classification"] == "DISCREPANCY"
    assert "conservation" in est[0]["observation"]


def test_over_cap_confidence_is_discrepancy():
    record = make_a4_record(confidence=0.85)
    result = validate_records([make_bar()], [record], now=NOW)
    caps = verdicts_for(result, "evt-a4-correct", "confidence_caps")
    assert len(caps) == 1 and caps[0]["classification"] == "DISCREPANCY"
    assert caps[0]["claimed_value"] == 0.85
    assert caps[0]["rederived_value"] == 0.70


def test_ladder_over_cap_is_discrepancy():
    record = make_ladder_record(confidence=0.75)
    result = validate_records([make_bar()], [record], now=NOW)
    caps = verdicts_for(result, "evt-a3-ladder", "confidence_caps")
    assert caps[0]["classification"] == "DISCREPANCY"
    assert caps[0]["rederived_value"] == 0.60


def test_missing_envelope_field_is_discrepancy():
    record = make_a4_record()
    del record["data_label"]
    result = validate_records([make_bar()], [record], now=NOW)
    env = verdicts_for(result, "evt-a4-correct", "envelope_completeness")
    assert env[0]["classification"] == "DISCREPANCY"
    assert "data_label" in env[0]["observation"]


def test_wrong_estimator_name_is_discrepancy():
    record = make_a4_record()
    record["provenance"] = dict(record["provenance"],
                                estimator="ESTIMATOR_CLOSE_POSITION_V2")
    result = validate_records([make_bar()], [record], now=NOW)
    prov = verdicts_for(result, "evt-a4-correct", "provenance")
    assert prov[0]["classification"] == "DISCREPANCY"


def test_ladder_without_estimated_label_is_discrepancy():
    record = make_ladder_record(
        uncertainty="session tape accumulation; no resting orders")
    result = validate_records([make_bar()], [record], now=NOW)
    honesty = verdicts_for(result, "evt-a3-ladder", "label_honesty")
    assert honesty[0]["classification"] == "DISCREPANCY"
    assert "tape ladder" in honesty[0]["observation"]


def test_label_upgraded_beyond_source_is_discrepancy():
    record = make_a4_record(data_label="LIVE-CME")
    result = validate_records([make_bar()], [record], now=NOW)
    honesty = verdicts_for(result, "evt-a4-correct", "label_honesty")
    assert honesty[0]["classification"] == "DISCREPANCY"


def test_out_of_session_bar_is_discrepancy():
    early_bar = make_bar("2026-12-08T08:15:00-05:00")
    record = make_a4_record(
        timestamp_et="2026-12-08T08:16:05-05:00",
        timestamp_utc="2026-12-08T13:16:05+00:00")
    record["observation"] = dict(
        record["observation"],
        bar_start_et="2026-12-08T08:15:00-05:00")
    result = validate_records([early_bar], [record], now=NOW)
    ts = verdicts_for(result, "evt-a4-correct", "timestamp_session")
    assert ts[0]["classification"] == "DISCREPANCY"
    assert "outside the session" in ts[0]["observation"]


def test_decision_before_bar_close_is_discrepancy():
    record = make_a4_record()
    record["observation"] = dict(
        record["observation"],
        decision_ts_et="2026-12-08T10:15:30-05:00")
    result = validate_records([make_bar()], [record], now=NOW)
    ts = verdicts_for(result, "evt-a4-correct", "timestamp_session")
    assert ts[0]["classification"] == "DISCREPANCY"
    assert "before it was knowable" in ts[0]["observation"] or \
        "precedes the bar's close" in ts[0]["observation"]


def test_et_utc_mismatch_is_discrepancy():
    record = make_a4_record(
        timestamp_utc="2026-12-08T16:16:05+00:00")  # one hour late
    result = validate_records([make_bar()], [record], now=NOW)
    ts = verdicts_for(result, "evt-a4-correct", "timestamp_session")
    assert ts[0]["classification"] == "DISCREPANCY"


def test_stale_feed_presented_as_fresh_is_discrepancy():
    # The Dec 6-7, 2026 frozen-feed class: the feed sat on Friday's
    # close while a Sunday-evening record presents the data as fresh.
    friday_bars = [make_bar("2026-12-04T15:58:00-05:00"),
                   make_bar("2026-12-04T15:59:00-05:00")]
    record = {
        "agent_id": "A2",
        "event_id": "evt-a2-stale",
        "timestamp_et": "2026-12-06T20:00:00-05:00",
        "timestamp_utc": "2026-12-07T01:00:00+00:00",
        "instrument": "MNQ (MNQZ6)",
        "timeframe": "session",
        "data_source": "Dashboard feed (Yahoo NQ=F)",
        "data_label": "DELAYED-ESTIMATE",
        "observation": {"last_bar_time_et": "2026-12-04T15:59:00-05:00",
                        "measured_delay_seconds": 0},
        "classification": "FRESH",
        "evidence_refs": ["candles endpoint last_bar_time "
                          "2026-12-04 15:59 ET"],
        "confidence": 0.95,
        "confidence_basis": "feed responding normally",
        "uncertainty": "none stated",
        "disagreements": [],
        "status_rung": "BUILT",
        "provenance": {"source_feed": "Dashboard feed (Yahoo NQ=F)",
                       "engine_version": "a2-fixture"},
    }
    result = validate_records(friday_bars, [record], now=NOW)
    fresh = verdicts_for(result, "evt-a2-stale", "source_freshness")
    assert len(fresh) == 1
    assert fresh[0]["classification"] == "DISCREPANCY"
    assert "stale-as-fresh" in fresh[0]["observation"]
    assert rollup_of(result, "evt-a2-stale") == "DISCREPANCY"


# ---------------------------------------------------------------------------
# UNVERIFIABLE — first-class, with reasons; never a silent pass
# ---------------------------------------------------------------------------

def test_missing_provenance_is_unverifiable():
    record = make_a4_record()
    del record["provenance"]
    result = validate_records([make_bar()], [record], now=NOW)
    prov = verdicts_for(result, "evt-a4-correct", "provenance")
    assert prov[0]["classification"] == "UNVERIFIABLE"
    est = verdicts_for(result, "evt-a4-correct",
                   "estimator_rederivation")
    assert est[0]["classification"] == "UNVERIFIABLE"
    assert result["coverage"]["claims_unverifiable"] == 1
    assert result["cycle_status"] == "UNVERIFIABLE"


def test_missing_source_bar_is_unverifiable():
    record = make_a4_record(
        timestamp_et="2026-12-08T11:01:05-05:00",
        timestamp_utc="2026-12-08T16:01:05+00:00")
    record["observation"] = dict(
        record["observation"],
        bar_start_et="2026-12-08T11:00:00-05:00")
    bars = [make_bar(), make_bar("2026-12-08T11:01:00-05:00")]
    result = validate_records(bars, [record], now=NOW)
    est = verdicts_for(result, "evt-a4-correct",
                   "estimator_rederivation")
    assert est[0]["classification"] == "UNVERIFIABLE"
    assert "not among the supplied source bars" in est[0]["observation"]


def test_bar_without_volume_is_unverifiable():
    result = validate_records([make_bar(with_volume=False)],
                              [make_a4_record()], now=NOW)
    est = verdicts_for(result, "evt-a4-correct",
                   "estimator_rederivation")
    assert est[0]["classification"] == "UNVERIFIABLE"
    assert "carries no volume" in est[0]["observation"]


def test_empty_cycle_is_unvalidated_never_passed():
    result = validate_records([], [], now=NOW)
    assert result["cycle_status"] == "UNVALIDATED"
    assert result["coverage"]["claims_made"] == 0
    assert result["coverage"]["claims_checked"] == 0
    assert len(result["records"]) == 1
    assert "UNVALIDATED" in result["records"][0]["observation"]


# ---------------------------------------------------------------------------
# Coverage and envelope discipline of A8's own records
# ---------------------------------------------------------------------------

def test_coverage_counts_across_mixed_claims():
    good = make_a4_record()
    tampered = make_a4_record(event_id="evt-a4-tampered")
    tampered["observation"] = dict(tampered["observation"],
                                   buy_volume=900.0)
    unverifiable = make_a4_record(event_id="evt-a4-noprovenance")
    del unverifiable["provenance"]
    result = validate_records([make_bar()],
                              [good, tampered, unverifiable], now=NOW)
    cov = result["coverage"]
    assert cov["claims_made"] == 3
    assert cov["claims_confirmed"] == 1
    assert cov["claims_discrepancy"] == 1
    assert cov["claims_unverifiable"] == 1
    assert result["cycle_status"] == "DISCREPANCY"


def test_every_verdict_record_carries_the_a3_envelope():
    result = validate_records([make_bar()], [make_a4_record()], now=NOW)
    assert len(result["records"]) >= 6
    for rec in result["records"]:
        assert rec["agent_id"] == "A8"
        for field in cfg.REQUIRED_ENVELOPE_FIELDS:
            assert field in rec, f"verdict record missing {field}"
        assert rec["classification"] in cfg.VERDICTS
        assert rec["verdict_alias"] == \
            cfg.VERDICT_ALIASES[rec["classification"]]
        assert "claimed_value" in rec and "rederived_value" in rec
        assert rec["checked_record_ref"]
        assert rec["evidence_refs"]
        assert rec["uncertainty"] is not None


def test_validate_records_never_mutates_inputs():
    bars = [make_bar()]
    records = [make_a4_record(), make_ladder_record()]
    bars_before = copy.deepcopy(bars)
    records_before = copy.deepcopy(records)
    validate_records(bars, records, now=NOW)
    assert bars == bars_before
    assert records == records_before


# ---------------------------------------------------------------------------
# Independence — A8 imports nothing from the agents it validates
# ---------------------------------------------------------------------------

_PACKAGE_DIR = Path(__file__).resolve().parents[1] / "validator"

_ALLOWED_IMPORT_ROOTS = {"__future__", "datetime", "zoneinfo",
                         "typing", "copy", "validator"}

# The agents A8 validates and every repo module that could leak
# their conclusions or an execution path into A8.
_FORBIDDEN_MODULES = {
    "intelligence_layer", "sentinel", "paper_bridge",
    "paper_bridge_api", "server", "signal_pipeline", "signal_contract",
    "strategy_engine", "strategy_rules", "shadow_mode", "shadow_api",
    "analyst_ai", "analyst_intelligence", "analyst_wiring",
    "market_feed", "market_context", "market_calendar", "pnl_journal",
    "analytics", "ati", "auth", "bot_b", "copilot", "proof",
    "notifications", "notify", "pipeline_ingest", "bridge_template",
    "controlled_testing", "emergentintegrations", "temporal",
    "sqlite3", "requests", "urllib", "socket", "subprocess", "os",
    "sys", "io", "pathlib", "json", "http",
}

_FORBIDDEN_CALLABLES = {
    "execute_record", "_execute_record_locked", "on_price",
    "_on_price_locked", "set_automation_paused", "grant_risk_approval",
    "revoke_risk_approval", "expire_risk_approval", "_journal",
    "journal_analyst_entry", "_open_b_position_locked",
    "_book_close_locked", "_time_exit_locked",
    "place_order", "submit_order", "urlopen", "request", "connect",
    "system", "popen", "execute", "executemany", "exec", "eval",
    "open", "__import__",
}


def _package_trees():
    files = sorted(_PACKAGE_DIR.glob("*.py"))
    assert files, "validator package not found"
    return {f.name: ast.parse(f.read_text()) for f in files}


def test_no_imports_from_validated_agents():
    for name, tree in _package_trees().items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    assert root in _ALLOWED_IMPORT_ROOTS, \
                        f"{name}: forbidden import {alias.name}"
                    assert root not in _FORBIDDEN_MODULES
            elif isinstance(node, ast.ImportFrom):
                if node.level:  # relative: must stay in the package
                    roots = {(node.module or "").split(".")[0]} \
                        if node.module else \
                        {a.name.split(".")[0] for a in node.names}
                    assert roots <= {"config", "validator", ""}, \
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


def test_validator_import_leaks_no_agent_modules():
    import importlib
    import sys
    before = set(sys.modules)
    importlib.import_module("validator.validator")
    importlib.import_module("validator.config")
    new = set(sys.modules) - before
    leaked = {m for m in new if m.split(".")[0] in _FORBIDDEN_MODULES}
    assert leaked == set(), f"validator import leaked modules: {leaked}"
