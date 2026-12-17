"""A1 Director + A3 DOM + performance honesty tests (Dec 17, 2026).

Pins: Director supporting-only EN/ES brief with no trade permission
and no directional call; DOM is ESTIMATED tape, never true depth,
fails closed empty; seeded/fabricated backtests excluded publicly.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from director import build_director_brief  # noqa: E402
from dom_context import build_dom_context  # noqa: E402
from performance_honesty import is_seeded_backtest, public_backtests  # noqa: E402

BARS = [{"time": 1000 + i * 60, "open": 26800.0 + i, "high": 26802.0 + i,
         "low": 26799.0 + i, "close": 26801.0 + i, "volume": 100}
        for i in range(30)]


def test_director_brief_supporting_en_es_no_permission():
    brief = build_director_brief([
        {"agent_id": "A2", "status": "OK", "record_count": 3},
        {"agent_id": "A7", "status": "UNVERIFIABLE", "record_count": 1},
        {"agent_id": "A1", "status": "OK", "record_count": 99},
    ], bars_supplied=30)
    assert brief["trade_permission"] is False
    assert brief["supporting_only"] is True
    assert brief["cycle_status"] == "ATTENTION"
    assert brief["agents_ok"] == ["A2"]
    assert brief["total_records"] == 4  # A1 never counts itself
    assert "paper" in brief["summary"]["en"]
    assert "paper" in brief["summary"]["es"]
    assert "$369" in " ".join(brief["next_steps"]["en"])
    assert "$369" in " ".join(brief["next_steps"]["es"])


def test_director_empty_is_no_data_not_fabricated():
    brief = build_director_brief([], bars_supplied=0)
    assert brief["cycle_status"] == "NO_DATA"
    assert brief["trade_permission"] is False
    assert brief["agents_ok"] == []


def test_dom_estimated_never_true_depth():
    dom = build_dom_context(BARS)
    assert dom["cycle_status"] == "ESTIMATED"
    assert dom["is_true_depth"] is False
    assert dom["depth_available"] is False
    assert dom["trade_permission"] is False
    assert "ESTIMATED" in dom["label_en"]
    assert "ESTIMADA" in dom["label_es"]
    assert dom["rows"] and dom["poc_price"] is not None
    assert abs(sum(r["total_est"] for r in dom["rows"])
               - dom["total_volume"]) < 1.0


def test_dom_empty_fails_closed():
    dom = build_dom_context([])
    assert dom["cycle_status"] == "NO_DATA"
    assert dom["rows"] == [] and dom["poc_price"] is None
    assert build_dom_context([{"open": "x"}])["cycle_status"] == "NO_DATA"


def test_seeded_backtests_excluded_publicly():
    seeded = {"strategy_name": "DEMO · HYPOTHETICAL — MNQ Scalp Stack v2",
              "win_rate": 69.9, "notes": "DEMO placeholder — not a real backtest"}
    real = {"strategy_name": "Strategy B range extremes replay",
            "win_rate": 41.0, "notes": "Replay over recorded bars"}
    assert is_seeded_backtest(seeded) is True
    assert is_seeded_backtest(real) is False
    kept, excluded = public_backtests([seeded, real])
    assert excluded == 1 and len(kept) == 1
    assert kept[0]["is_live"] is False
    assert kept[0]["data_mode"] == "HYPOTHETICAL_BACKTEST"
    assert kept[0]["disclaimer_en"] and kept[0]["disclaimer_es"]
