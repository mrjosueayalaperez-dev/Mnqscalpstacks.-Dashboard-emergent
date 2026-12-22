"""V4 cross-device memory + gateway evidence (Dec 22, 2026)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import cross_device_memory as cd  # noqa: E402


def test_sanitize_strips_risk_and_secrets():
    p = cd.sanitize_preferences({
        "language": "es", "level": "advanced",
        "topics": {"agents": 3, "risk_cap": 99, "api_key": 1},
        "trade_permission": True, "broker": "x"})
    assert p["language"] == "es" and p["topics"] == {"agents": 3}
    assert "trade_permission" not in p and "broker" not in p


def test_per_user_isolation_and_caps():
    cd.reset_for_tests()
    cd.put_cross_device("u1", {"preferences": {"language": "en"},
                               "history": [{"q": "a", "a": "1"}] * 20})
    cd.put_cross_device("u2", {"preferences": {"language": "es"},
                               "history": []})
    one, two = cd.get_cross_device("u1"), cd.get_cross_device("u2")
    assert one["preferences"]["language"] == "en"
    assert two["preferences"]["language"] == "es"
    assert len(one["history"]) == 12
    assert one["trade_permission"] is False and one["paper_only"] is True


def test_gateway_evidence_and_routes_wired():
    src = open(os.path.join(os.path.dirname(__file__), "..",
                            "trader_intelligence.py")).read()
    assert "intelligence_v4" in src
    assert "gateway_evidence" in src
    assert '"/cross-device"' in src
    assert "scripted_fallback_ai_unavailable" in src
