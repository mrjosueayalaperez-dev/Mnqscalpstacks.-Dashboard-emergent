"""Massive (formerly Polygon) licensed futures feed — SCAFFOLD, OFF.

Dec 20, 2026 lawful-feed pivot: TradingView data is display-only
(Terms §3), so real-time machine tape must come from a licensed API.
Massive Futures Advanced (individual, ~$199/mo at audit time) is the
candidate; Starter/Developer futures are 10m delayed (no gain over
Yahoo). NOTHING is purchased, no key exists, and this module never
opens a network connection in its current form.

Gates, all required before any live use:
  1. Founder purchase decision + license check (individual =
     non-professional personal use; student display/redistribution
     needs a commercial/display license — separate founder decision).
  2. MASSIVE_API_KEY set by founder hand in Render env only.
  3. MASSIVE_FEED_ENABLED=true explicitly.
  4. WebSocket client implemented + tested against the real API
     (reconnect/backfill, front-month roll, per-print timestamps).
Until then `start()` refuses and `status()` reports disabled.
Paper only; this feed would drive paper tape/labels, never a broker.
"""
import math
import os
from typing import Any, Dict, Optional

SOURCE = "massive:live"  # the only source allowed to label REAL-TIME
# CME quarterly months: H=Mar, M=Jun, U=Sep, Z=Dec.
_QUARTERLY = ((3, "H"), (6, "M"), (9, "U"), (12, "Z"))


def enabled() -> bool:
    return os.environ.get("MASSIVE_FEED_ENABLED", "").strip().lower() == "true"


def _key_configured() -> bool:
    return bool(os.environ.get("MASSIVE_API_KEY", "").strip())


def status() -> Dict[str, Any]:
    """Honest scaffold status. Never includes the key value."""
    return {
        "provider": "massive",
        "source": SOURCE,
        "enabled": enabled(),
        "key_configured": _key_configured(),
        "connected": False,
        "state": ("disabled" if not enabled()
                  else "enabled_but_not_implemented" if _key_configured()
                  else "enabled_no_key"),
        "note": ("Scaffold only: no purchase, no key, no connection. "
                 "Real-time label requires this licensed source; "
                 "TradingView PRICE ingestion is disabled (display-only)."),
    }


def front_month_code(year: int, month: int) -> str:
    """Approximate MNQ front-month code, e.g. (2026, 12) -> 'MNQZ6'.

    Quarterly expiry is the third Friday; roll typically happens the
    week before. This helper is a naming aid for the future client,
    which must confirm the active contract from the provider's
    reference data — never guess-trade a guessed symbol."""
    for m, code in _QUARTERLY:
        if month <= m:
            return f"MNQ{code}{year % 10}"
    return f"MNQZ{year % 10}" if month == 12 else f"MNQH{(year + 1) % 10}"


def normalize_print(payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Normalize one provider trade print to the market_feed seam shape.

    Returns {"price", "as_of", "source"} or None for anything that is
    not a finite positive price with a usable epoch timestamp
    (seconds or milliseconds). Pure function; no network, no state."""
    try:
        price = float(payload.get("price"))
        ts = float(payload.get("timestamp"))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(price) or price <= 0 or not math.isfinite(ts) or ts <= 0:
        return None
    if ts > 10_000_000_000:  # epoch milliseconds
        ts /= 1000.0
    return {"price": round(price, 2), "as_of": ts, "source": SOURCE}


def apply_print(payload: Dict[str, Any]) -> bool:
    """Push a normalized print into market_feed. Refuses unless enabled.

    Even when enabled this only moves the paper tape/labels; bracket
    exits remain the bridge/exit-monitor's job on the labeled tape."""
    if not enabled():
        return False
    print_ = normalize_print(payload)
    if print_ is None:
        return False
    from market_feed import set_live_price
    set_live_price(print_["price"], as_of=print_["as_of"], source=SOURCE)
    return True


def start() -> Dict[str, Any]:
    """Refuse to start: the WebSocket client is not implemented yet.

    Implementing it requires the founder's purchase + key + license
    decisions above; a scaffold must never silently connect."""
    return {"started": False, **status()}
