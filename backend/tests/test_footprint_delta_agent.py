"""A4 — Footprint & Delta Intelligence agent tests.

Covers the interface contract (Dec 8, 2026) obligations a branch
build can earn:

- ESTIMATOR_CLOSE_POSITION_V1 parity with the frontend's arithmetic
  (OrderFlowChart.js `buyFrac`/`enrich`, FootprintView cells,
  VolumeProfileView rows) — the JS formulas are transcribed
  independently below and compared value-for-value.
- Session anchoring (contract §2.4, OI-6): cumulative delta starts
  at the 09:30 ET session open and does not depend on which extra
  bars surround the session in the input window.
- Envelope shape (contract §1.1/§5): every record carries the full
  A3 envelope + provenance, confidence within the A4 cap.
- Deterministic identity / dedup (contract §6.4): re-running the
  same bars adds zero records.
- Fail-closed INSUFFICIENT on missing data (SPEC §A4).
- Structural no-authority proof: import-graph allowlist + forbidden
  call scan over the footprint_delta package, plus input purity.
  The agent observes and records only — no bridge write path exists.
"""

import ast
import copy
import math
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from footprint_delta import config as cfg
from footprint_delta.agent import (FootprintDeltaAgent,
                                   FootprintDeltaStore)
from footprint_delta.estimator import buy_fraction, split_bar

ET = ZoneInfo("America/New_York")
SESSION_DATE = "2026-12-08"


# ---------------------------------------------------------------------------
# Fixtures — feed-shape bars ({time: epoch, ...}), as OrderFlowChart.js
# consumes from GET /api/operator/candles
# ---------------------------------------------------------------------------

def feed_bar(hhmm, open_, high, low, close, volume):
    dt = datetime.fromisoformat(f"{SESSION_DATE}T{hhmm}").replace(
        tzinfo=ET)
    return {"time": dt.timestamp(), "open": open_, "high": high,
            "low": low, "close": close, "volume": volume}


def session_bars():
    """Five ordinary in-session bars, 09:30-09:34 ET."""
    return [
        feed_bar("09:30", 100.00, 101.00, 99.50, 100.75, 1200),
        feed_bar("09:31", 100.75, 101.25, 100.00, 100.25, 900),
        feed_bar("09:32", 100.25, 100.50, 99.75, 99.90, 1500),
        feed_bar("09:33", 99.90, 100.60, 99.80, 100.55, 700),
        feed_bar("09:34", 100.55, 100.75, 100.10, 100.20, 1100),
    ]


# ---------------------------------------------------------------------------
# Independent transcriptions of the frontend arithmetic (OrderFlowChart.js)
# ---------------------------------------------------------------------------

def js_round(x):
    """JS Math.round for non-negative x (round half up)."""
    return math.floor(x + 0.5)


def fe_buy_frac(c):
    rng = c["high"] - c["low"]
    if rng <= 0:
        return 1 if c["close"] >= c["open"] else 0
    return (c["close"] - c["low"]) / rng


def fe_enrich(c):
    f = fe_buy_frac(c)
    buy = c["volume"] * f
    sell = c["volume"] - buy
    return {"buy": buy, "sell": sell, "delta": buy - sell}


def fe_footprint_display(c):
    """FootprintView cell display values (rounded), per bar."""
    f = fe_buy_frac(c)
    cells = 5
    step = (c["high"] - c["low"]) / cells or 0.25
    close_cell = max(0, min(cells - 1,
                            math.floor((c["high"] - c["close"]) / step)))
    rows = []
    for i in range(cells):
        cell_top = c["high"] - step * i
        weight = 1 + (1.5 if i == close_cell else 0)
        rows.append({"price": cell_top - step / 2, "weight": weight})
    w_sum = sum(r["weight"] for r in rows)
    out = []
    for r in rows:
        vol = c["volume"] * r["weight"] / w_sum
        buy = js_round(vol * f)
        sell = js_round(vol - buy)
        out.append({"price": r["price"], "buy": buy, "sell": sell})
    return out


def fe_profile(candles):
    """VolumeProfileView rows + POC price."""
    lo = min(c["low"] for c in candles)
    hi = max(c["high"] for c in candles)
    n = 22
    step = (hi - lo) / n or 1
    buckets = [{"price": hi - step * (i + 0.5), "buy": 0.0, "sell": 0.0}
               for i in range(n)]
    for c in candles:
        f = fe_buy_frac(c)
        first = max(0, min(n - 1, math.floor((hi - c["high"]) / step)))
        last = max(0, min(n - 1, math.floor((hi - c["low"]) / step)))
        span = last - first + 1
        for i in range(first, last + 1):
            buckets[i]["buy"] += c["volume"] * f / span
            buckets[i]["sell"] += c["volume"] * (1 - f) / span
    vols = [b["buy"] + b["sell"] for b in buckets]
    poc = buckets[vols.index(max(vols))]["price"]
    return buckets, poc


# ---------------------------------------------------------------------------
# Estimator parity
# ---------------------------------------------------------------------------

PARITY_BARS = [
    # ordinary up bar
    {"open": 100.0, "high": 110.0, "low": 95.0, "close": 108.0,
     "volume": 1000},
    # close at the low -> fraction 0
    {"open": 105.0, "high": 110.0, "low": 95.0, "close": 95.0,
     "volume": 500},
    # close at the high -> fraction 1
    {"open": 96.0, "high": 110.0, "low": 95.0, "close": 110.0,
     "volume": 250},
    # zero range, close >= open -> 1
    {"open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0,
     "volume": 100},
    # zero range, close < open -> 0
    {"open": 100.25, "high": 100.25, "low": 100.25, "close": 100.0,
     "volume": 100},
    # fractional volume arithmetic
    {"open": 50.25, "high": 52.75, "low": 49.50, "close": 51.25,
     "volume": 333},
]


@pytest.mark.parametrize("bar", PARITY_BARS)
def test_estimator_parity_with_frontend(bar):
    assert buy_fraction(bar) == fe_buy_frac(bar)
    assert split_bar(bar) == fe_enrich(bar)


def test_footprint_cell_parity_with_frontend():
    agent = FootprintDeltaAgent()
    records = agent.run_session(session_bars())
    bar_records = [r for r in records if r["kind"] == "BAR_PRESSURE"]
    assert len(bar_records) == 5
    for rec, raw in zip(bar_records, session_bars()):
        fe = fe_footprint_display(raw)
        cells = rec["observation"]["footprint_cells"]
        assert len(cells) == len(fe) == 5
        for mine, theirs in zip(cells, fe):
            assert mine["price"] == pytest.approx(theirs["price"])
            # FE display: buy = round(vol*f); sell = round(vol - buy).
            # Backend cells carry the unrounded split of the same vol.
            vol = mine["buy"] + mine["sell"]
            assert js_round(mine["buy"]) == theirs["buy"]
            assert js_round(vol - theirs["buy"]) == theirs["sell"]
        # Conservation: cell volume reconciles to bar volume exactly.
        total = sum(c["buy"] + c["sell"] for c in cells)
        assert total == pytest.approx(raw["volume"])


def test_volume_profile_parity_with_frontend():
    agent = FootprintDeltaAgent()
    records = agent.run_session(session_bars())
    session = [r for r in records if r["kind"] == "SESSION_PRESSURE"]
    assert len(session) == 1
    fe_rows, fe_poc = fe_profile(session_bars())
    rows = session[0]["observation"]["volume_profile"]
    assert len(rows) == len(fe_rows) == 22
    for mine, theirs in zip(rows, fe_rows):
        assert mine["price"] == pytest.approx(theirs["price"])
        assert mine["buy"] == pytest.approx(theirs["buy"])
        assert mine["sell"] == pytest.approx(theirs["sell"])
    assert session[0]["observation"]["poc_price"] == pytest.approx(
        fe_poc)
    # Conservation: profile volume reconciles to total bar volume.
    total = sum(r["buy"] + r["sell"] for r in rows)
    assert total == pytest.approx(
        sum(b["volume"] for b in session_bars()))


# ---------------------------------------------------------------------------
# Session anchoring (contract §2.4; closes the OI-6 window-relativity
# for A4 records)
# ---------------------------------------------------------------------------

def test_cum_delta_anchored_at_session_open():
    pre = [feed_bar("09:28", 90.0, 95.0, 89.0, 94.75, 5000),
           feed_bar("09:29", 94.75, 96.0, 94.0, 95.75, 5000)]
    post = [feed_bar("16:00", 100.0, 101.0, 99.0, 100.9, 5000),
            feed_bar("16:01", 100.9, 102.0, 100.0, 101.9, 5000)]
    agent = FootprintDeltaAgent()
    with_extra = agent.run_session(pre + session_bars() + post)
    clean = agent.run_session(session_bars())

    def bar_view(records):
        return {r["bar_start_et"]: (
            r["record_id"], r["observation"]["cum_delta_session"])
            for r in records if r["kind"] == "BAR_PRESSURE"}

    # Pre-/post-session bars are never evaluated, and the session
    # bars' cumulative delta is identical with or without them: the
    # anchor is the 09:30 open, not the input window's edge.
    assert bar_view(with_extra) == bar_view(clean)
    assert len(bar_view(clean)) == 5
    expected = 0.0
    for raw in session_bars():
        expected += fe_enrich(raw)["delta"]
    final = [r for r in clean if r["kind"] == "BAR_PRESSURE"][-1]
    assert final["observation"]["cum_delta_session"] == \
        pytest.approx(expected)
    session_rec = [r for r in clean
                   if r["kind"] == "SESSION_PRESSURE"][0]
    assert session_rec["observation"]["cum_delta_session"] == \
        pytest.approx(expected)


def test_session_membership_by_bar_start():
    bars = [feed_bar("09:29", 100, 101, 99, 100.5, 100),
            feed_bar("09:30", 100, 101, 99, 100.5, 100),
            feed_bar("15:59", 100, 101, 99, 100.5, 100),
            feed_bar("16:00", 100, 101, 99, 100.5, 100)]
    records = FootprintDeltaAgent().run_session(bars)
    starts = {r["bar_start_et"] for r in records
              if r["kind"] == "BAR_PRESSURE"}
    assert len(starts) == 2
    assert any("T09:30" in s for s in starts)
    assert any("T15:59" in s for s in starts)


# ---------------------------------------------------------------------------
# Envelope shape (contract §1.1 + §5 provenance)
# ---------------------------------------------------------------------------

ENVELOPE_FIELDS = {
    "agent_id", "timestamp_et", "timestamp_utc", "instrument",
    "timeframe", "data_source", "data_label", "observation",
    "classification", "evidence_refs", "confidence",
    "confidence_basis", "uncertainty", "disagreements", "status_rung",
    "source_feed", "estimator", "engine_version", "session_basis",
    "bar_start_et", "decision_ts_et", "session_date", "record_id",
    "kind",
}


def test_envelope_shape_and_caps():
    records = FootprintDeltaAgent().run_session(session_bars())
    assert records
    for rec in records:
        assert ENVELOPE_FIELDS <= set(rec)
        assert rec["agent_id"] == "A4"
        assert rec["data_label"] == "DELAYED-ESTIMATE"
        assert rec["uncertainty"]  # stated, never omitted
        assert "E-mini NQ volume, not MNQ volume" in rec["uncertainty"]
        assert "ESTIMATOR_CLOSE_POSITION_V1" in rec["uncertainty"]
        assert rec["estimator"] == "ESTIMATOR_CLOSE_POSITION_V1"
        assert rec["session_basis"] == "SPEC_SESSION"
        assert 0.0 <= rec["confidence"] <= cfg.CONFIDENCE_CAP_A4
        assert rec["confidence_basis"]
        assert rec["status_rung"] == "BUILT"
        # ET/UTC pair describes the same instant (contract §2.3).
        et = datetime.fromisoformat(rec["timestamp_et"])
        utc = datetime.fromisoformat(rec["timestamp_utc"])
        assert et == utc
        assert rec["timestamp_et"] == rec["decision_ts_et"]
        if rec["kind"] != "INSUFFICIENT":
            assert rec["evidence_refs"]  # mandatory, contract §1.1


def test_bar_records_carry_dual_timestamps():
    records = FootprintDeltaAgent().run_session(session_bars())
    for rec in [r for r in records if r["kind"] == "BAR_PRESSURE"]:
        start = datetime.fromisoformat(rec["bar_start_et"])
        decision = datetime.fromisoformat(rec["decision_ts_et"])
        # A bar classification is knowable only at the bar's close.
        assert (decision - start).total_seconds() == 60


# ---------------------------------------------------------------------------
# Deterministic identity / dedup (contract §6.4) + persistence
# ---------------------------------------------------------------------------

def test_rerun_adds_zero_duplicates(tmp_path):
    store = FootprintDeltaStore(str(tmp_path / "a4.db"))
    agent = FootprintDeltaAgent(store=store)
    first = agent.run_session(session_bars())
    n1 = store.count()
    assert n1 == len(first) > 0
    second = agent.run_session(session_bars())
    assert store.count() == n1
    assert {r["record_id"] for r in first} == \
        {r["record_id"] for r in second}
    stored = store.records(SESSION_DATE)
    assert {r["record_id"] for r in stored} == \
        {r["record_id"] for r in first}
    store.close()


# ---------------------------------------------------------------------------
# Fail-closed behaviour (SPEC §A4)
# ---------------------------------------------------------------------------

def test_insufficient_when_no_session_bars():
    records = FootprintDeltaAgent().run_session(
        [feed_bar("08:00", 100, 101, 99, 100.5, 100)],
        session_date=SESSION_DATE)
    assert len(records) == 1
    rec = records[0]
    assert rec["classification"] == "INSUFFICIENT"
    assert rec["confidence"] == 0.0
    assert rec["observation"]["bars_evaluated"] == 0


def test_insufficient_when_volume_missing():
    bars = session_bars()
    for b in bars:
        b.pop("volume")
    records = FootprintDeltaAgent().run_session(bars)
    assert [r["classification"] for r in records] == ["INSUFFICIENT"]
    assert "no volume" in records[0]["uncertainty"]


def test_volumeless_bars_excluded_never_interpolated():
    bars = session_bars()
    bars[2].pop("volume")
    records = FootprintDeltaAgent().run_session(bars)
    session = [r for r in records if r["kind"] == "SESSION_PRESSURE"][0]
    assert session["observation"]["bars_evaluated"] == 4
    assert session["observation"]["bars_without_volume"] == 1
    assert "never interpolated" in session["uncertainty"]


# ---------------------------------------------------------------------------
# Absorption (SPEC §A4; parameters are declared engineering defaults)
# ---------------------------------------------------------------------------

def _flat_strong_bars(close, n=3):
    return [feed_bar(f"09:3{i}", 100.0, 100.5, 99.5, close, 1000)
            for i in range(n)]


def test_absorption_candidate_fires_on_effort_without_progress():
    # Every bar closes at its high (all estimated buy volume), yet
    # price ends only 2 ticks above the window open: effort, no
    # progress.
    records = FootprintDeltaAgent().run_session(
        _flat_strong_bars(100.5))
    cands = [r for r in records if r["kind"] == "ABSORPTION"]
    assert len(cands) == 1
    obs = cands[0]["observation"]
    assert obs["side"] == "BUY_EFFORT"
    assert obs["level_price"] == 100.5
    assert obs["effort_delta"] == pytest.approx(3000.0)
    assert obs["price_progress_ticks"] == pytest.approx(2.0)
    assert obs["absorption_params_version"] == \
        cfg.ABSORPTION_PARAMS_VERSION
    assert "unpinned" in cands[0]["uncertainty"]
    assert cands[0]["confidence"] <= 0.50
    # Evidence requirement (SPEC A4): level, effort, progress cited.
    assert len(cands[0]["evidence_refs"]) == 3


def test_absorption_does_not_fire_when_price_progresses():
    bars = [feed_bar("09:30", 100.0, 101.0, 99.75, 101.0, 1000),
            feed_bar("09:31", 101.0, 102.0, 100.75, 102.0, 1000),
            feed_bar("09:32", 102.0, 103.0, 101.75, 103.0, 1000)]
    records = FootprintDeltaAgent().run_session(bars)
    assert not [r for r in records if r["kind"] == "ABSORPTION"]


# ---------------------------------------------------------------------------
# Structural no-authority proof + input purity
# ---------------------------------------------------------------------------

PACKAGE_DIR = Path(__file__).resolve().parent.parent / "footprint_delta"

FORBIDDEN_MODULE_TOKENS = (
    "paper_bridge", "bridge", "server", "shadow", "signal", "strategy",
    "ati", "bot_b", "order", "execution", "broker",
)
FORBIDDEN_CALL_NAMES = {
    "place_order", "submit_order", "send_order", "create_order",
    "cancel_order", "modify_order", "execute_order", "fill_order",
}


def _package_sources():
    return {p.name: p.read_text() for p in PACKAGE_DIR.glob("*.py")}


def test_structural_import_allowlist():
    stdlib = sys.stdlib_module_names
    for name, src in _package_sources().items():
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top in stdlib, (name, alias.name)
                    assert not any(tok in alias.name
                                   for tok in FORBIDDEN_MODULE_TOKENS)
            elif isinstance(node, ast.ImportFrom):
                if node.level and node.level > 0:
                    continue  # relative import inside the package
                top = (node.module or "").split(".")[0]
                assert top in stdlib, (name, node.module)
                assert not any(tok in (node.module or "")
                               for tok in FORBIDDEN_MODULE_TOKENS)


def test_structural_no_execution_calls():
    for name, src in _package_sources().items():
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                assert node.attr not in FORBIDDEN_CALL_NAMES, (
                    name, node.attr)
            if isinstance(node, ast.Name):
                assert node.id not in FORBIDDEN_CALL_NAMES, (
                    name, node.id)
        # The package never even names the bridge module.
        assert "paper_bridge" not in src, name


def test_input_bars_are_never_mutated():
    bars = session_bars()
    snapshot = copy.deepcopy(bars)
    FootprintDeltaAgent().run_session(bars)
    assert bars == snapshot
