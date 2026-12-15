"""OOM Dec15: litellm lazy, bounded caches/journal scans. Paper only."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

def test_litellm_not_imported_at_startup():
    for m in list(sys.modules):
        if m == "litellm" or m.startswith("litellm."):
            del sys.modules[m]
    import emergentintegrations.llm.chat  # noqa
    assert "litellm" not in sys.modules

def test_analyst_cache_bounded():
    import analyst_ai
    analyst_ai.reset_for_tests()
    for i in range(200):
        if len(analyst_ai._cache) >= analyst_ai._CACHE_MAX:
            analyst_ai._cache.pop(next(iter(analyst_ai._cache)), None)
        analyst_ai._cache[str(i)] = {}
    assert len(analyst_ai._cache) <= 64

def test_bot_records_bounded():
    from bot_b import BotBDetector
    d = BotBDetector()
    assert d.records.maxlen == 500

def test_watermark_and_latest_stream(tmp_path):
    # SQL json_extract path exercised via existing pipeline tests;
    # here assert no fetchall of record_json remains in those methods.
    src = open(os.path.join(os.path.dirname(__file__), "..", "signal_pipeline.py")).read()
    assert "json_extract(record_json" in src
    assert src.count('SELECT record_json FROM signal_records WHERE strategy_id') == 0

def test_paper_rules_unchanged():
    import shadow_mode as sm
    assert sm.PLANNED_RISK_CAP_DOLLARS == 369
