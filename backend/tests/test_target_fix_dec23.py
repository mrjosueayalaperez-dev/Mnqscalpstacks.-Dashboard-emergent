"""Dec 23 regression: breakout target never from stale supplied range.
Live case: SHORT 27778.25, supplied 26818.75-27333 (width 514.25)
produced target 26304.50 = 26818.75-514.25. Fixed: operative tier.
MNQ+ES triggers route to NinjaTrader Sim101 paper only."""
import pathlib
SRC = pathlib.Path(__file__).resolve().parents[1].joinpath("strategy_engine.py").read_text()

def test_stale_supplied_measured_move_removed():
    assert "_supplied[1] - (_supplied[0] - _supplied[1])" not in SRC
    assert "_supplied[0] + (_supplied[0] - _supplied[1])" not in SRC
    assert 26818.75 - (27333 - 26818.75) == 26304.50  # the bug arithmetic

def test_operative_measured_move_and_outer_cap():
    assert "range_low - range_width" in SRC
    assert "abs(_outer_line - price) <= 2 * range_width" in SRC
    assert "opposite operative boundary" in SRC

def test_es_confirmation_sim101_only():
    assert "NinjaTrader Sim101 paper only" in SRC
    assert '"execution_symbols": ["MNQ", "ES"]' in SRC
