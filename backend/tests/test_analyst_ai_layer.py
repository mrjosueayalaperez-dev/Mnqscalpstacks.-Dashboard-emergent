"""Analyst AI layer (Stage A, Dec 3, 2026).

Pins:
- flag ANALYST_AI_ENABLED default OFF; OFF or missing key -> provider
  NOT_CONNECTED and behavior byte-identical to pre-AI wiring;
- key read only from env OPENAI_API_KEY; model frozen gpt-6-luna;
- mocked HTTP: success / error / timeout / cap-hit / cache-hit;
- AI called only when a NEW proposal is journaled (dedup first);
- proposal-only proof (wiring-suite style): a qualified event still
  executes on the EVENT's range while the AI-augmented proposal
  carries different content; executions/position unchanged by AI
  passes; provider failure -> deterministic fallback, ingest intact.
No real OpenAI calls: the transport is mocked in every test.
"""

import importlib.util
import json
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import analyst_ai as ai
import analyst_wiring as aw
import pipeline_ingest as pi


def _load(name, filename):
    path = os.path.join(os.path.dirname(__file__), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


acc = _load("pb_acceptance_for_ai", "test_paper_bridge_acceptance.py")
wiring = _load("analyst_wiring_for_ai", "test_analyst_wiring.py")

FAKE_KEY = "sk-test-not-a-real-key"


class FakeTransport:
    def __init__(self, mode="ok"):
        self.mode = mode
        self.calls = []

    def __call__(self, url, headers, payload, timeout):
        self.calls.append((url, headers, payload, timeout))
        assert payload["model"] == "gpt-6-luna"
        assert headers["Authorization"] == f"Bearer {FAKE_KEY}"
        assert "sk-" not in json.dumps(payload)  # key never in body
        if self.mode == "error":
            return 500, {"error": "fixture"}
        if self.mode == "timeout":
            raise TimeoutError("fixture-timeout")
        body = {"choices": [{"message": {"content": json.dumps({
            "explanation": "Range ACTIVE 94-109, two touches each side.",
            "rationale": "Deterministic recommendation WAIT follows "
                         "from the evidence score."})}}]}
        return 200, body


def _on(monkeypatch, transport, cap=None):
    ai.reset_for_tests()
    monkeypatch.setenv("ANALYST_AI_ENABLED", "true")
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    if cap is not None:
        monkeypatch.setenv("ANALYST_AI_DAILY_CAP", str(cap))
    else:
        monkeypatch.delenv("ANALYST_AI_DAILY_CAP", raising=False)
    ai.set_transport(transport)


def _off(monkeypatch):
    ai.reset_for_tests()
    monkeypatch.delenv("ANALYST_AI_ENABLED", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


_ANALYSIS = {
    "range": {"state": "ACTIVE", "high": 109.0, "low": 94.0,
              "touches_high": 2, "touches_low": 2},
    "recommendation": "WAIT",
    "market_structure": {"label": "RANGE"},
    "directional_context": "NEUTRAL",
    "vwap_context": {"vwap": 101.5, "position": "INSIDE",
                     "alignment": "NEUTRAL"},
    "confidence": {"score": 67},
    "reasons_for": ["data quality OK"],
    "reasons_against": [],
}


# -- flag / key / status ---------------------------------------------------


def test_flag_default_off_and_no_key_not_connected(monkeypatch):
    _off(monkeypatch)
    assert ai.ai_enabled() is False
    assert ai.connected() is False
    assert ai.explain_analysis(_ANALYSIS) is None
    assert ai.status_block()["provider_status"] == "NOT_CONNECTED"
    # Flag on but key absent: still not connected, still inert.
    monkeypatch.setenv("ANALYST_AI_ENABLED", "true")
    assert ai.connected() is False
    assert ai.explain_analysis(_ANALYSIS) is None


def test_model_frozen():
    assert ai.MODEL == "gpt-6-luna"
    assert ai.EXPLANATION_SOURCE_AI == "AI_OPENAI_gpt-6-luna"


# -- provider behavior (mocked HTTP) ---------------------------------------


def test_provider_success(monkeypatch):
    t = FakeTransport()
    _on(monkeypatch, t)
    out = ai.explain_analysis(_ANALYSIS)
    assert out["model"] == "gpt-6-luna"
    assert out["source"] == "AI_OPENAI_gpt-6-luna"
    assert "94-109" in out["explanation"]
    assert out["cached"] is False
    assert len(t.calls) == 1
    assert ai.status_block()["provider_status"] == "CONNECTED"


def test_provider_error_falls_back(monkeypatch):
    _on(monkeypatch, FakeTransport("error"))
    assert ai.explain_analysis(_ANALYSIS) is None


def test_provider_timeout_falls_back(monkeypatch):
    _on(monkeypatch, FakeTransport("timeout"))
    assert ai.explain_analysis(_ANALYSIS) is None


def test_cache_hit_no_second_call(monkeypatch):
    t = FakeTransport()
    _on(monkeypatch, t)
    first = ai.explain_analysis(_ANALYSIS)
    second = ai.explain_analysis(dict(_ANALYSIS))
    assert first is not None and second is not None
    assert second["cached"] is True
    assert len(t.calls) == 1


def test_daily_cap_enforced(monkeypatch):
    t = FakeTransport()
    _on(monkeypatch, t, cap=2)
    assert ai.daily_cap() == 2
    a2 = dict(_ANALYSIS, recommendation="OBSERVE")
    a3 = dict(_ANALYSIS, recommendation="PROPOSE_FOR_REVIEW")
    assert ai.explain_analysis(_ANALYSIS) is not None
    assert ai.explain_analysis(a2) is not None
    assert ai.explain_analysis(a3) is None  # cap hit -> fallback
    assert len(t.calls) == 2
    # The code cap can never be raised via env.
    monkeypatch.setenv("ANALYST_AI_DAILY_CAP", "999")
    assert ai.daily_cap() == ai.DAILY_CALL_CAP == 10


# -- wiring integration ------------------------------------------------------


def _scenario(tmp_path, monkeypatch, ai_on, transport=None):
    monkeypatch.setenv("ANALYST_RANGE_WIRING_ENABLED", "true")
    if ai_on:
        _on(monkeypatch, transport or FakeTransport())
    else:
        _off(monkeypatch)
    h = acc.Harness(tmp_path)
    wiring._feed_bars(h.bridge, wiring._RANGE_BARS)
    out = wiring._ingest_b(h)
    return h, out


def test_flag_off_equivalence_no_ai_anywhere(tmp_path, monkeypatch):
    t = FakeTransport()
    # Even WITH a key set and a transport ready, flag OFF = inert.
    ai.reset_for_tests()
    monkeypatch.delenv("ANALYST_AI_ENABLED", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    ai.set_transport(t)
    monkeypatch.setenv("ANALYST_RANGE_WIRING_ENABLED", "true")
    h = acc.Harness(tmp_path)
    try:
        wiring._feed_bars(h.bridge, wiring._RANGE_BARS)
        out = wiring._ingest_b(h)
        assert out["analyst_proposal"]["status"] == "JOURNALED"
        assert "ai_analysis" not in out["analyst_proposal"]
        props = wiring._proposals(h.bridge)
        assert len(props) == 1
        assert "ai_analysis" not in props[0]
        assert "explanation_source" not in props[0]
        assert t.calls == []
        block = h.bridge.status()["analyst"]
        assert block["provider_status"] == "NOT_CONNECTED"
        assert block["explanation_source"].startswith(
            "DETERMINISTIC_FALLBACK")
        assert "ai_model" not in block
    finally:
        h.close()


def test_ai_on_proposal_carries_ai_and_status_connected(
        tmp_path, monkeypatch):
    t = FakeTransport()
    h, out = _scenario(tmp_path, monkeypatch, True, t)
    try:
        assert out["analyst_proposal"]["ai_analysis"] == "AI"
        props = wiring._proposals(h.bridge)
        assert len(props) == 1
        aia = props[0]["ai_analysis"]
        assert aia["model"] == "gpt-6-luna"
        assert props[0]["explanation_source"] == "AI_OPENAI_gpt-6-luna"
        assert props[0]["proposal_only"] is True
        assert props[0]["operative"] is False
        assert len(t.calls) == 1
        block = h.bridge.status()["analyst"]
        assert block["provider_status"] == "CONNECTED"
        assert block["explanation_source"] == "AI_OPENAI_gpt-6-luna"
        assert block["ai_model"] == "gpt-6-luna"
        # Dedup: a second identical pass produces NO new proposal and
        # NO second AI call.
        res = aw.maybe_journal_proposal(h.bridge)
        assert res["status"] == "UNCHANGED"
        assert len(t.calls) == 1
    finally:
        h.close()


def test_ai_failure_falls_back_proposal_still_journaled(
        tmp_path, monkeypatch):
    h, out = _scenario(tmp_path, monkeypatch, True,
                       FakeTransport("timeout"))
    try:
        assert out["status"] == "RECORDED"  # ingest intact
        assert out["analyst_proposal"]["status"] == "JOURNALED"
        assert "ai_analysis" not in out["analyst_proposal"]
        props = wiring._proposals(h.bridge)
        assert len(props) == 1
        assert "ai_analysis" not in props[0]
    finally:
        h.close()


def test_ai_proposal_only_execution_uses_event_range(
        tmp_path, monkeypatch):
    t = FakeTransport()
    monkeypatch.setenv("ANALYST_RANGE_WIRING_ENABLED", "true")
    _on(monkeypatch, t)
    h = acc.Harness(tmp_path)
    try:
        wiring._feed_bars(h.bridge, wiring._RANGE_BARS)
        h.bridge.set_automation_paused(False)
        out = wiring._ingest_b(h)  # fixture event range: 130 / 85
        assert out["bridge_status"] == "EXECUTED"
        rec = h.store.latest_qualified("STRATEGY_B", "MNQ")
        assert rec["market_state"]["range_high"] == 130
        assert rec["market_state"]["range_low"] == 85
        exe = h.bridge.open_execution()
        assert exe["record"]["market_state"]["range_high"] == 130
        props = wiring._proposals(h.bridge)
        assert len(props) == 1
        assert props[0]["range"]["high"] != 130
        assert props[0]["ai_analysis"]["model"] == "gpt-6-luna"
        # A further AI-bearing pass changes no execution / position.
        before = h.bridge._db.execute(
            "SELECT signal_id, status, record FROM bridge_executions"
        ).fetchall()
        pos_before = dict(h.bridge.server._operator_state["position"])
        aw.maybe_journal_proposal(h.bridge)
        after = h.bridge._db.execute(
            "SELECT signal_id, status, record FROM bridge_executions"
        ).fetchall()
        assert [tuple(r) for r in after] == [tuple(r) for r in before]
        assert h.bridge.server._operator_state["position"] == pos_before
    finally:
        h.close()
