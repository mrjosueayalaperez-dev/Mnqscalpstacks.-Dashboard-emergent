"""Gamma context route — wires gamma_context.py (PR #59) to the dashboard.

GET /api/gamma-context        levels + A6/A7 agent context (supporting only)
GET /api/gamma-context/brief  7:30 AM ET Morning Brief text + due flag

Honest NO_DATA if CBOE blocks/fails — levels are never fabricated.
trade_permission is always False; this route cannot arm/approve/trade.
"""
import logging, time
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter

from gamma_context import gamma_levels, morning_brief, agent_context, brief_due

logger = logging.getLogger(__name__)
CBOE_QQQ = "https://cdn.cboe.com/api/global/delayed_quotes/options/QQQ.json"
_cache = {"at": 0.0, "levels": None}
CACHE_TTL_S = 900  # delayed data; 15-min cache


async def _fetch_levels():
    now = time.time()
    if _cache["levels"] is not None and now - _cache["at"] < CACHE_TTL_S:
        return _cache["levels"]
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(CBOE_QQQ, headers={"User-Agent": "Mozilla/5.0 (MNQScalpStacks/1.0)"})
            r.raise_for_status()
            payload = r.json()
    except Exception as e:  # blocked / timeout / bad JSON: honest NO_DATA
        logger.warning(f"gamma CBOE fetch failed: {e}")
        levels = {"status": "NO_DATA", "supporting_only": True, "trade_permission": False,
                  "note": f"CBOE delayed chain unavailable ({type(e).__name__}); levels not fabricated."}
        _cache.update(at=now, levels=levels)
        return levels
    spot = ((payload.get("data") or {}).get("current_price"))
    scale = None
    mnq_price = None
    try:
        from market_feed import get_last as get_last_mnq
        last = get_last_mnq() or {}
        mnq_price = last.get("price") if isinstance(last, dict) else None
        if mnq_price and spot:
            scale = mnq_price / spot
    except Exception:
        pass
    levels = gamma_levels(payload, scale_to_nq=scale)
    levels["_mnq_price"] = mnq_price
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
                "supporting_only": True, "trade_permission": False}

    return router
