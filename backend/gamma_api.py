"""Gamma context route — wires gamma_context.py (PR #59) to the dashboard.

GET /api/gamma-context        levels + A6/A7 agent context (supporting only)
GET /api/gamma-context/brief  7:30 AM ET Morning Brief text + due flag

Fallback chain (Dec 17, CBOE blocked VM + Render):
 1. CBOE delayed QQQ chain — our GEX math (undocumented, may block DC IPs)
 2. FlashAlpha free summary — documented public endpoint; unauthenticated =
    previous-session delayed snapshot, optional FLASHALPHA_API_KEY env
    (free 5 req/day delayed). Personal/single-team license.
 3. Tradier sandbox chain — only if TRADIER_SANDBOX_TOKEN env set by founder
    (free with Tradier account, 15-min delayed); our GEX math on their chain.
 4. Honest NO_DATA with attempts — levels are never fabricated.
Rejected: Nasdaq/Yahoo undocumented endpoints (terms restrict automated use).
trade_permission is always False; this route cannot arm/approve/trade.
"""
import logging, os, time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter

from gamma_context import (gamma_levels, morning_brief, agent_context, brief_due,
                           flashalpha_levels, tradier_levels)
from gamma_briefing import brief_email, chart_levels, recap_due

logger = logging.getLogger(__name__)
CBOE_QQQ = "https://cdn.cboe.com/api/global/delayed_quotes/options/QQQ.json"
FLASHALPHA_QQQ = "https://lab.flashalpha.com/v1/stock/QQQ/summary"
TRADIER_SANDBOX = "https://sandbox.tradier.com/v1"
_cache = {"at": 0.0, "levels": None}
CACHE_TTL_S = 900  # delayed data; 15-min cache (also respects FlashAlpha 5/day)


def _mnq_scale(spot):
    mnq_price = None
    try:
        from market_feed import get_last as get_last_mnq
        last = get_last_mnq() or {}
        mnq_price = last.get("price") if isinstance(last, dict) else None
    except Exception:
        pass
    scale = (mnq_price / spot) if (mnq_price and spot) else None
    return mnq_price, scale


async def _try_cboe(client):
    r = await client.get(CBOE_QQQ, headers={"User-Agent": "MNQScalpStacks/1.0"})
    r.raise_for_status()
    payload = r.json()
    spot = ((payload.get("data") or {}).get("current_price"))
    mnq_price, scale = _mnq_scale(spot)
    levels = gamma_levels(payload, scale_to_nq=scale)
    if levels.get("status") != "OK_DELAYED":
        raise ValueError("CBOE chain unusable")
    levels["source"] = "cboe_delayed_chain"
    levels["_mnq_price"] = mnq_price
    return levels


async def _try_flashalpha(client):
    key = os.environ.get("FLASHALPHA_API_KEY") or None
    headers = {"User-Agent": "MNQScalpStacks/1.0", "Accept": "application/json"}
    if key:
        headers["X-Api-Key"] = key
    r = await client.get(FLASHALPHA_QQQ, headers=headers)
    r.raise_for_status()
    payload = r.json()
    spot = ((payload.get("price") or {}).get("last"))
    mnq_price, scale = _mnq_scale(spot)
    levels = flashalpha_levels(payload, scale_to_nq=scale, authenticated=bool(key))
    if levels.get("status") != "OK_DELAYED":
        raise ValueError("FlashAlpha summary unusable")
    levels["_mnq_price"] = mnq_price
    return levels


async def _try_tradier(client):
    token = os.environ.get("TRADIER_SANDBOX_TOKEN") or None
    if not token:
        raise ValueError("TRADIER_SANDBOX_TOKEN not set (founder env, optional)")
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    r = await client.get(f"{TRADIER_SANDBOX}/markets/quotes",
                         params={"symbols": "QQQ"}, headers=headers)
    r.raise_for_status()
    spot = (((r.json().get("quotes") or {}).get("quote") or {}).get("last"))
    r = await client.get(f"{TRADIER_SANDBOX}/markets/options/expirations",
                         params={"symbol": "QQQ"}, headers=headers)
    r.raise_for_status()
    dates = (((r.json().get("expirations") or {}).get("date")) or [])
    if isinstance(dates, str):
        dates = [dates]
    horizon = (datetime.now(timezone.utc) + timedelta(days=45)).date().isoformat()
    options = []
    for d in [d for d in dates if d <= horizon][:8]:
        r = await client.get(f"{TRADIER_SANDBOX}/markets/options/chains",
                             params={"symbol": "QQQ", "expiration": d, "greeks": "false"},
                             headers=headers)
        r.raise_for_status()
        rows = (((r.json().get("options") or {}).get("option")) or [])
        options += rows if isinstance(rows, list) else [rows]
    mnq_price, scale = _mnq_scale(spot)
    levels = tradier_levels(spot, options, scale_to_nq=scale)
    if levels.get("status") != "OK_DELAYED":
        raise ValueError("Tradier chain unusable")
    levels["_mnq_price"] = mnq_price
    return levels


_SOURCES = [("cboe", _try_cboe), ("flashalpha", _try_flashalpha), ("tradier", _try_tradier)]


async def _fetch_levels():
    now = time.time()
    if _cache["levels"] is not None and now - _cache["at"] < CACHE_TTL_S:
        return _cache["levels"]
    attempts = []
    try:
        client_ctx = httpx.AsyncClient(timeout=10, trust_env=False)
    except Exception as e:
        return {"status": "NO_DATA", "supporting_only": True, "trade_permission": False,
                "attempts": [{"source": "http_client", "result": type(e).__name__}],
                "note": "Gamma HTTP client unavailable; levels not fabricated."}
    async with client_ctx as client:
        for name, fn in _SOURCES:
            try:
                levels = await fn(client)
                levels["attempts"] = attempts + [{"source": name, "result": "OK"}]
                _cache.update(at=now, levels=levels)
                return levels
            except Exception as e:
                logger.warning(f"gamma {name} failed: {e}")
                attempts.append({"source": name, "result": type(e).__name__})
    levels = {"status": "NO_DATA", "supporting_only": True, "trade_permission": False,
              "attempts": attempts,
              "note": "All gamma sources unavailable (CBOE/FlashAlpha/Tradier); levels not fabricated."}
    _cache.update(at=now, levels=levels)
    return levels


def build_gamma_router():
    router = APIRouter(tags=["gamma-context"])

    @router.get("/gamma-context")
    async def gamma_context_route():
        levels = dict(await _fetch_levels())
        mnq_price = levels.pop("_mnq_price", None)
        return {**levels, "agent_context": agent_context(levels, mnq_price)}

    @router.get("/gamma-context/brief")
    async def gamma_brief_route():
        levels = dict(await _fetch_levels())
        levels.pop("_mnq_price", None)
        now_et = datetime.now(ZoneInfo("America/New_York"))
        return {"brief": morning_brief(levels), "brief_due_now": brief_due(now_et),
                "brief_time_et": "07:30", "status": levels.get("status"),
                "source": levels.get("source"), "email": brief_email(levels, "morning"),
                "supporting_only": True, "trade_permission": False}

    @router.get("/gamma-context/recap")
    async def gamma_recap_route():
        levels = dict(await _fetch_levels())
        levels.pop("_mnq_price", None)
        now_et = datetime.now(ZoneInfo("America/New_York"))
        return {"recap_due_now": recap_due(now_et), "recap_time_et": "16:00",
                "status": levels.get("status"), "source": levels.get("source"),
                "email": brief_email(levels, "evening"),
                "supporting_only": True, "trade_permission": False}

    @router.get("/gamma-context/chart-levels")
    async def gamma_chart_levels_route():
        levels = dict(await _fetch_levels())
        mnq_price = levels.pop("_mnq_price", None)
        return chart_levels(levels, mnq_price)

    return router
