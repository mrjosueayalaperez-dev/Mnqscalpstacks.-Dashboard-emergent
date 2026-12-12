"""ESTIMATOR_CLOSE_POSITION_V1 — the one shared buy/sell estimator.

CONTRACT §3.5: wherever a buy/sell split is derived from bar data, it
is derived by this estimator and no other. The formula is identical to
OrderFlowChart.js `buyFrac` and domLadder.js `buyFraction`:

    range = high - low
    if range <= 0:  buy_fraction = 1 if close >= open else 0
    else:           buy_fraction = (close - low) / range
    buy_volume  = volume * buy_fraction
    sell_volume = volume - buy_volume
    delta       = buy_volume - sell_volume

Its outputs are estimates, never exchange-reported bid/ask.
"""

from typing import Any, Dict


def buy_fraction(bar: Dict[str, Any]) -> float:
    """Close-position buy fraction of one bar (ESTIMATOR_CLOSE_POSITION_V1)."""
    rng = float(bar["high"]) - float(bar["low"])
    if rng <= 0:
        return 1.0 if float(bar["close"]) >= float(bar["open"]) else 0.0
    return (float(bar["close"]) - float(bar["low"])) / rng


def split_bar(bar: Dict[str, Any]) -> Dict[str, float]:
    """Split one bar's volume into buy/sell/delta via the estimator.

    Mirrors OrderFlowChart.js `enrich` exactly: buy = volume * f,
    sell = volume - buy, delta = buy - sell.
    """
    volume = float(bar["volume"])
    buy = volume * buy_fraction(bar)
    sell = volume - buy
    return {"buy": buy, "sell": sell, "delta": buy - sell}
