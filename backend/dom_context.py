"""A3 DOM context — ESTIMATED tape ladder, never true depth (Dec 17, 2026).

A3 was FORMAT_ONLY. This wires it to the dashboard's own bar cache as
an honest tape ladder: traded volume at price with the buy/sell split
ESTIMATED from each 1m bar's close position inside its range — the
same estimator the frontend domLadder.js / footprint modes use, so
surfaces cannot disagree.

The feed carries NO bid/ask and NO resting-order book. Therefore:
  * is_true_depth is always False; depth_available is always False.
  * The label is ESTIMATED_TAPE_NOT_DEPTH in EN and ES, never "DOM
    depth", "Level 2", or "order book" without the estimated qualifier.
  * Empty/invalid bars fail closed: NO_DATA, zero rows, nothing invented.
  * Supporting only: trade_permission is always False.
"""
import math
from typing import Any, Dict, List, Optional

TICK_SIZE = 0.25
MAX_ROWS = 25


def _buy_fraction(bar: Dict[str, Any]) -> float:
    rng = float(bar["high"]) - float(bar["low"])
    if rng <= 0:
        return 1.0 if float(bar["close"]) >= float(bar["open"]) else 0.0
    return min(1.0, max(0.0, (float(bar["close"]) - float(bar["low"])) / rng))


def _valid(bar: Any) -> bool:
    if not isinstance(bar, dict):
        return False
    try:
        vals = [float(bar[k]) for k in ("open", "high", "low", "close")]
    except (KeyError, TypeError, ValueError):
        return False
    return all(math.isfinite(v) for v in vals) and vals[1] >= vals[2]


def build_dom_context(bars: Optional[List[Dict[str, Any]]] = None,
                      row_count: int = MAX_ROWS) -> Dict[str, Any]:
    """Aggregate bars into estimated tape rows. Pure: no IO."""
    clean = [b for b in (bars or []) if _valid(b)]
    base = {
        "classification": "DOM_ESTIMATED_TAPE",
        "label": "ESTIMATED_TAPE_NOT_DEPTH",
        "label_en": "DOM — ESTIMATED tape ladder (not true depth / no order book)",
        "label_es": "DOM — escalera de cinta ESTIMADA (no es profundidad real / sin libro de órdenes)",
        "is_true_depth": False,
        "depth_available": False,
        "supporting_only": True,
        "trade_permission": False,
        "paper_only": True,
        "estimator": "buy/sell split estimated from 1m bar close position in range",
        "bars_supplied": len(clean),
    }
    if not clean:
        return {**base, "cycle_status": "NO_DATA", "rows": [],
                "poc_price": None, "total_volume": 0.0, "last_close": None,
                "note_en": "No bars supplied; no DOM rows fabricated.",
                "note_es": "Sin velas suministradas; no se fabrican filas DOM."}

    lo = min(float(b["low"]) for b in clean)
    hi = max(float(b["high"]) for b in clean)
    raw_step = (hi - lo) / max(1, row_count)
    step = max(TICK_SIZE, math.ceil(raw_step / TICK_SIZE) * TICK_SIZE)
    top = math.ceil(hi / step) * step
    n_rows = max(1, math.ceil((top - lo) / step))
    rows = [{"price": round(top - step * (i + 0.5), 2),
             "buy_est": 0.0, "sell_est": 0.0} for i in range(n_rows)]

    def idx(price: float) -> int:
        return max(0, min(n_rows - 1, int(math.floor((top - price) / step))))

    total_volume = 0.0
    for bar in clean:
        vol = float(bar.get("volume") or 0)
        if not math.isfinite(vol) or vol < 0:
            vol = 0.0
        total_volume += vol
        frac = _buy_fraction(bar)
        first, last = idx(float(bar["high"])), idx(float(bar["low"]))
        if last < first:
            first, last = last, first
        span = last - first + 1
        for i in range(first, last + 1):
            rows[i]["buy_est"] += vol * frac / span
            rows[i]["sell_est"] += vol * (1.0 - frac) / span

    poc_price, poc_total = None, -1.0
    for r in rows:
        r["buy_est"] = round(r["buy_est"], 2)
        r["sell_est"] = round(r["sell_est"], 2)
        r["total_est"] = round(r["buy_est"] + r["sell_est"], 2)
        r["delta_est"] = round(r["buy_est"] - r["sell_est"], 2)
        if r["total_est"] > poc_total:
            poc_total, poc_price = r["total_est"], r["price"]

    return {**base, "cycle_status": "ESTIMATED", "rows": rows,
            "row_step_points": step, "poc_price": poc_price,
            "total_volume": round(total_volume, 2),
            "last_close": float(clean[-1]["close"]),
            "note_en": "Estimated from delayed 1m bars; no resting orders, "
                       "queue, or Level 2 depth exists in this feed.",
            "note_es": "Estimado desde velas 1m retrasadas; no hay órdenes "
                       "en reposo, cola ni profundidad Nivel 2 en este feed."}
