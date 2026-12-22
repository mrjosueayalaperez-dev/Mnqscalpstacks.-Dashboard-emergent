"""Dec 22 2026 founder ruling: TradingView display-only, no auto-exec."""
import pathlib
SRC = pathlib.Path(__file__).resolve().parents[1].joinpath("server.py").read_text()
def test_primary_guard_before_pipeline():
    assert SRC.index('action in ("BUY", "SELL", "CLOSE")') < SRC.index("Phase 2 pipeline ingest")
def test_legacy_guard():
    assert "TradingView alert auto-execution disabled" in SRC
def test_defense_in_depth():
    assert SRC.count("tradingview_display_only") >= 2
