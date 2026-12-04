"""Analyst AI layer — OpenAI explanation provider (proposal-only).

Stage A (Dec 3, 2026 evening). Adds an OPTIONAL AI explanation layer
on top of the deterministic Analyst (``analyst_intelligence.core``):

- **Model frozen Nov 19:** ``gpt-6-luna``. Do not substitute.
- **Flag:** ``ANALYST_AI_ENABLED``, default OFF. OFF (or no key) ->
  this module is inert and every surface behaves exactly as before:
  ``provider_status`` stays ``NOT_CONNECTED`` and explanations stay
  ``DETERMINISTIC_FALLBACK``.
- **Key:** read ONLY from env ``OPENAI_API_KEY``. Never stored, never
  logged, never in code/tests/fixtures. Absent -> NOT_CONNECTED.
- **Proposal-only:** this module returns TEXT (an explanation +
  rationale) for an already-produced deterministic proposal. It has
  no reference to the bridge, Bot B, the risk gate, approval state,
  or execution, and no write path into any of them. Its only caller
  (``analyst_wiring``) attaches the text to the proposal journal
  entry, which is itself ``proposal_only: True, operative: False``.
- **Cost discipline** (founder ceiling $10/mo; current credit $5):
  * Called ONLY when a new proposal is actually journaled (the
    wiring dedup decides that first) — never per-event, never
    per-minute, never on a status read.
  * Results are cached by proposal fingerprint; an identical
    proposal never triggers a second call.
  * Hard daily cap: ``DAILY_CALL_CAP = 10`` provider calls per UTC
    day (overridable DOWN or up only via ``ANALYST_AI_DAILY_CAP``
    within 1..10 — the env can never raise it past the code cap).
    Rationale: proposals are deduped by range/recommendation change,
    so a normal session produces a handful at most; 10/day bounds the
    worst month at ~300 short calls (prompt is a compact digest,
    ``max_tokens`` 400), which stays inside the $5 credit at the
    frozen model's short-completion pricing, while any runaway is
    stopped the same day. Cap exhaustion -> deterministic fallback.
  * Provider error / timeout / malformed reply -> deterministic
    fallback (``None``); an AI failure never breaks or delays
    ingest beyond one bounded-timeout attempt on a journaled
    proposal pass.
- **No real calls in tests:** the HTTP transport is injectable
  (``set_transport``); tests mock it. The default transport is the
  only code that can touch the network, and it is reached only when
  flag ON + key present + cache miss + under cap.
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional

MODEL = "gpt-6-luna"
PROVIDER = "OPENAI"
#: explanation_source value surfaced when AI text is in use.
EXPLANATION_SOURCE_AI = f"AI_OPENAI_{MODEL}"
API_URL = "https://api.openai.com/v1/chat/completions"
TIMEOUT_SECONDS = 10
DAILY_CALL_CAP = 10

_SYSTEM = (
    "You are the M&Q Analyst explainer for a PAPER/SIMULATED MNQ "
    "dashboard. Explain ONLY the deterministic analysis digest given: "
    "the range state and boundaries, swing/touch evidence, VWAP "
    "context, market structure, and why the deterministic "
    "recommendation follows. Never invent numbers, never suggest "
    "executing, approving, or changing any range or parameter — the "
    "proposal is advisory only. Reply with strict JSON: "
    "{\"explanation\": str, \"rationale\": str}."
)

# --- mutable runtime state (process-local; reset in tests) ---------
_cache: Dict[str, Dict[str, Any]] = {}
_day: Optional[str] = None
_calls_today: int = 0
_transport: Optional[Callable[..., Any]] = None


def ai_enabled() -> bool:
    return os.environ.get("ANALYST_AI_ENABLED", "").strip().lower() in (
        "1", "true", "yes", "on")


def has_key() -> bool:
    return bool(os.environ.get("OPENAI_API_KEY"))


def connected() -> bool:
    return ai_enabled() and has_key()


def daily_cap() -> int:
    raw = os.environ.get("ANALYST_AI_DAILY_CAP", "")
    try:
        val = int(raw) if raw.strip() else DAILY_CALL_CAP
    except ValueError:
        val = DAILY_CALL_CAP
    return max(1, min(val, DAILY_CALL_CAP))


def status_block() -> Dict[str, Any]:
    """Status-body analyst provider fields. When not connected this
    returns exactly the pre-AI values (NOT_CONNECTED / fallback)."""
    if connected():
        return {"provider_status": "CONNECTED",
                "explanation_source": EXPLANATION_SOURCE_AI,
                "ai_model": MODEL, "ai_provider": PROVIDER}
    return {"provider_status": "NOT_CONNECTED",
            "explanation_source": None}  # caller substitutes fallback


def set_transport(fn) -> None:
    global _transport
    _transport = fn


def reset_for_tests() -> None:
    global _day, _calls_today, _transport
    _cache.clear()
    _day = None
    _calls_today = 0
    _transport = None


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _fingerprint(digest: Dict[str, Any]) -> str:
    blob = json.dumps(digest, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _default_transport(url, headers, payload, timeout):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return resp.status, json.loads(resp.read().decode("utf-8"))


def _digest(analysis: Dict[str, Any]) -> Dict[str, Any]:
    rng = analysis.get("range") or {}
    vwap = analysis.get("vwap_context") or {}
    conf = analysis.get("confidence") or {}
    return {
        "range": {k: rng.get(k) for k in (
            "state", "high", "low", "touches_high", "touches_low")},
        "recommendation": analysis.get("recommendation"),
        "market_structure": (analysis.get("market_structure") or {}).get("label"),
        "directional_context": analysis.get("directional_context"),
        "vwap": {k: vwap.get(k) for k in ("vwap", "position", "alignment")},
        "confidence_score": conf.get("score"),
        "reasons_for": analysis.get("reasons_for"),
        "reasons_against": analysis.get("reasons_against"),
    }


def explain_analysis(analysis: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Return AI explanation for one NEW deterministic analysis, or
    None (deterministic fallback) on any non-connected / error / cap
    condition. Never raises."""
    global _day, _calls_today
    if not connected():
        return None
    digest = _digest(analysis)
    fp = _fingerprint(digest)
    if fp in _cache:
        return dict(_cache[fp], cached=True)
    today = _today()
    if _day != today:
        _day, _calls_today = today, 0
    if _calls_today >= daily_cap():
        return None
    _calls_today += 1
    try:
        transport = _transport or _default_transport
        payload = {
            "model": MODEL,
            "messages": [
                {"role": "system", "content": _SYSTEM},
                {"role": "user", "content": json.dumps(digest)},
            ],
            "max_tokens": 400,
            "temperature": 0.2,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}",
        }
        status, body = transport(API_URL, headers, payload,
                                 TIMEOUT_SECONDS)
        if status != 200:
            return None
        content = body["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        explanation = str(parsed["explanation"]).strip()
        rationale = str(parsed["rationale"]).strip()
        if not explanation or not rationale:
            return None
    except Exception:
        return None
    out = {"explanation": explanation, "rationale": rationale,
           "source": EXPLANATION_SOURCE_AI, "model": MODEL,
           "provider": PROVIDER, "fingerprint": fp, "cached": False}
    _cache[fp] = out
    return dict(out)
