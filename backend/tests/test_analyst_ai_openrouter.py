"""Analyst AI layer — OpenRouter provider selection (Dec 5, 2026).

Pins:
- default configuration (ANALYST_PROVIDER unset) is byte-identical
  to the pre-OpenRouter layer: OpenAI URL, frozen model gpt-6-luna,
  OPENAI_API_KEY bearer, AI_OPENAI_ source labels;
- ANALYST_PROVIDER=openrouter routes to the OpenRouter base URL
  with the OPENROUTER_API_KEY bearer and the ANALYST_MODEL model
  (or the code default when ANALYST_MODEL is unset);
- openrouter selected but OPENROUTER_API_KEY missing -> layer is
  unconfigured (deterministic fallback), even when OPENAI_API_KEY
  IS set — never a silent fall back to the OpenAI key;
- the hard daily cap is one shared counter across providers.
No real network calls: the transport is mocked in every test.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import analyst_ai as ai

OPENAI_KEY = "sk-test-openai-not-real"
ROUTER_KEY = "sk-or-test-openrouter-not-real"
ROUTER_MODEL = "test-vendor/test-model-x"


class RecordingTransport:
    """Records every call; asserts the key never appears in the body."""

    def __init__(self):
        self.calls = []

    def __call__(self, url, headers, payload, timeout):
        self.calls.append((url, headers, payload, timeout))
        assert OPENAI_KEY not in json.dumps(payload)
        assert ROUTER_KEY not in json.dumps(payload)
        body = {"choices": [{"message": {"content": json.dumps({
            "explanation": "Range ACTIVE 94-109, two touches each side.",
            "rationale": "Deterministic recommendation WAIT follows "
                         "from the evidence score."})}}]}
        return 200, body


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


def _clean(monkeypatch):
    ai.reset_for_tests()
    for name in ("ANALYST_PROVIDER", "ANALYST_MODEL",
                 "OPENROUTER_API_KEY", "OPENAI_API_KEY",
                 "ANALYST_AI_DAILY_CAP"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANALYST_AI_ENABLED", "true")


# -- (a) default configuration = today's behavior --------------------------


def test_default_provider_is_openai_unchanged(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", OPENAI_KEY)
    t = RecordingTransport()
    ai.set_transport(t)
    assert ai.provider_name() == "openai"
    out = ai.explain_analysis(_ANALYSIS)
    assert out is not None
    url, headers, payload, _timeout = t.calls[0]
    assert url == ai.API_URL == "https://api.openai.com/v1/chat/completions"
    assert headers["Authorization"] == f"Bearer {OPENAI_KEY}"
    assert payload["model"] == "gpt-6-luna"
    assert out["model"] == "gpt-6-luna"
    assert out["provider"] == "OPENAI"
    assert out["source"] == "AI_OPENAI_gpt-6-luna"
    block = ai.status_block()
    assert block == {"provider_status": "CONNECTED",
                     "explanation_source": "AI_OPENAI_gpt-6-luna",
                     "ai_model": "gpt-6-luna", "ai_provider": "OPENAI"}


def test_unknown_provider_value_is_default_openai(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("ANALYST_PROVIDER", "something-else")
    monkeypatch.setenv("OPENAI_API_KEY", OPENAI_KEY)
    assert ai.provider_name() == "openai"
    assert ai.connected() is True


# -- (b) openrouter selection routes correctly ------------------------------


def test_openrouter_routes_with_its_own_key_and_model(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("ANALYST_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", ROUTER_KEY)
    monkeypatch.setenv("ANALYST_MODEL", ROUTER_MODEL)
    # Even with an OpenAI key also present, the OpenRouter key is used.
    monkeypatch.setenv("OPENAI_API_KEY", OPENAI_KEY)
    t = RecordingTransport()
    ai.set_transport(t)
    assert ai.provider_name() == "openrouter"
    out = ai.explain_analysis(_ANALYSIS)
    assert out is not None
    url, headers, payload, _timeout = t.calls[0]
    assert url == ai.OPENROUTER_API_URL
    assert url == "https://openrouter.ai/api/v1/chat/completions"
    assert headers["Authorization"] == f"Bearer {ROUTER_KEY}"
    assert payload["model"] == ROUTER_MODEL
    assert out["model"] == ROUTER_MODEL
    assert out["provider"] == "OPENROUTER"
    assert out["source"] == f"AI_OPENROUTER_{ROUTER_MODEL}"
    block = ai.status_block()
    assert block == {"provider_status": "CONNECTED",
                     "explanation_source": f"AI_OPENROUTER_{ROUTER_MODEL}",
                     "ai_model": ROUTER_MODEL,
                     "ai_provider": "OPENROUTER"}


def test_openrouter_default_model_when_analyst_model_unset(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("ANALYST_PROVIDER", "OpenRouter")  # case-insensitive
    monkeypatch.setenv("OPENROUTER_API_KEY", ROUTER_KEY)
    t = RecordingTransport()
    ai.set_transport(t)
    out = ai.explain_analysis(_ANALYSIS)
    assert out is not None
    assert t.calls[0][2]["model"] == ai.OPENROUTER_DEFAULT_MODEL
    assert out["model"] == ai.OPENROUTER_DEFAULT_MODEL


# -- (c) openrouter selected, key missing -> fallback, never OpenAI ---------


def test_openrouter_missing_key_is_unconfigured(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("ANALYST_PROVIDER", "openrouter")
    # OpenAI key present on purpose: the layer must NOT use it.
    monkeypatch.setenv("OPENAI_API_KEY", OPENAI_KEY)
    t = RecordingTransport()
    ai.set_transport(t)
    assert ai.has_key() is False
    assert ai.connected() is False
    assert ai.explain_analysis(_ANALYSIS) is None
    assert t.calls == []  # no call attempted on either provider
    assert ai.status_block()["provider_status"] == "NOT_CONNECTED"


def test_openrouter_flag_off_is_inert(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.delenv("ANALYST_AI_ENABLED", raising=False)
    monkeypatch.setenv("ANALYST_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", ROUTER_KEY)
    t = RecordingTransport()
    ai.set_transport(t)
    assert ai.connected() is False
    assert ai.explain_analysis(_ANALYSIS) is None
    assert t.calls == []


# -- (d) daily cap is one shared counter across providers -------------------


def test_daily_cap_enforced_on_openrouter(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("ANALYST_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", ROUTER_KEY)
    monkeypatch.setenv("ANALYST_AI_DAILY_CAP", "2")
    t = RecordingTransport()
    ai.set_transport(t)
    a2 = dict(_ANALYSIS, recommendation="OBSERVE")
    a3 = dict(_ANALYSIS, recommendation="PROPOSE_FOR_REVIEW")
    assert ai.explain_analysis(_ANALYSIS) is not None
    assert ai.explain_analysis(a2) is not None
    assert ai.explain_analysis(a3) is None  # cap hit -> fallback
    assert len(t.calls) == 2


def test_daily_cap_shared_across_providers(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("ANALYST_AI_DAILY_CAP", "2")
    monkeypatch.setenv("OPENAI_API_KEY", OPENAI_KEY)
    monkeypatch.setenv("OPENROUTER_API_KEY", ROUTER_KEY)
    t = RecordingTransport()
    ai.set_transport(t)
    # Call 1 via the default OpenAI provider.
    assert ai.explain_analysis(_ANALYSIS) is not None
    # Switch providers mid-day: the same counter keeps counting.
    monkeypatch.setenv("ANALYST_PROVIDER", "openrouter")
    a2 = dict(_ANALYSIS, recommendation="OBSERVE")
    a3 = dict(_ANALYSIS, recommendation="PROPOSE_FOR_REVIEW")
    assert ai.explain_analysis(a2) is not None
    assert ai.explain_analysis(a3) is None  # shared cap hit
    assert len(t.calls) == 2
    assert t.calls[0][0] == ai.API_URL
    assert t.calls[1][0] == ai.OPENROUTER_API_URL
