"""Dual-ticket PAPER gate: MNQ + ES, founder ruling Dec 24, 2026.

Same exact dollars as MNQ: $369 max planned risk/trade, -$600 shared
daily max loss across BOTH tickets. Paper only, default OFF (armed flag
required), one position total across MNQ+ES, delayed feed labeled.

Instrument honesty: founder said ES. ES = $50/pt, so $369 caps the stop
at 7.38 points before fees. MES ($5/pt) is a DIFFERENT instrument and is
never silently substituted: it is accepted only when explicitly
requested as symbol="MES" and labeled as MES in every decision.
MNQ = $2/pt. No live/Apex/Tradovate path exists here.
"""
MAX_RISK_USD = 369.0
DAILY_MAX_LOSS_USD = -600.0
POINT_VALUES = {"MNQ": 2.0, "ES": 50.0, "MES": 5.0}
ALIASES = {"MNQ1!": "MNQ", "CME_MINI:MNQ1!": "MNQ",
           "ES1!": "ES", "CME_MINI:ES1!": "ES", "MES1!": "MES"}
MAX_STALE_SECONDS = 180


def normalize_symbol(raw):
    s = str(raw or "").strip().upper()
    return ALIASES.get(s, s)


def planned_risk_usd(symbol, entry, stop, qty=1, fees_usd=0.0):
    pv = POINT_VALUES[normalize_symbol(symbol)]
    return round(abs(float(entry) - float(stop)) * pv * int(qty)
                 + float(fees_usd), 2)


def max_stop_points(symbol, fees_usd=0.0):
    pv = POINT_VALUES[normalize_symbol(symbol)]
    return round((MAX_RISK_USD - float(fees_usd)) / pv, 4)


def evaluate(event, *, armed=False, shared_daily_pnl=0.0, open_positions=(),
             seen_ids=frozenset(), feed_delay_seconds=None):
    """Pure decision. open_positions: iterable of symbols currently open
    across BOTH tickets. Returns dict; never places an order."""
    def deny(reason):
        return {"allowed": False, "reason": reason, "paper_only": True,
                "can_place_orders": False, "canPlaceOrders": False,
                "executed": False}
    if not armed:
        return deny("NOT_ARMED_DEFAULT_OFF")
    symbol = normalize_symbol(event.get("symbol"))
    if symbol not in POINT_VALUES:
        return deny("SYMBOL_NOT_MNQ_ES_MES")
    if event.get("qty", 1) != 1:
        return deny("QTY_MUST_BE_1")
    action = str(event.get("action") or "").upper()
    if action not in ("LONG", "SHORT", "BUY", "SELL"):
        return deny("ACTION_INVALID")
    sid = event.get("signal_id")
    if sid and sid in seen_ids:
        return deny("DUPLICATE_SIGNAL")
    if feed_delay_seconds is None:
        return deny("FEED_FRESHNESS_UNKNOWN")
    if feed_delay_seconds > MAX_STALE_SECONDS:
        return deny("FEED_STALE_DELAYED")
    # Shared daily cap across MNQ + ES combined.
    if float(shared_daily_pnl) <= DAILY_MAX_LOSS_USD:
        return deny("SHARED_DAILY_MAX_LOSS_600")
    # One position total across both tickets.
    if len(list(open_positions)) >= 1:
        return deny("POSITION_ALREADY_OPEN_ONE_TOTAL")
    try:
        entry, stop = float(event["entry"]), float(event["stop"])
        fees = float(event.get("fees_usd") or 0.0)
    except (KeyError, TypeError, ValueError):
        return deny("LEVELS_INVALID")
    if entry == stop:
        return deny("LEVELS_INVALID")
    long_side = action in ("LONG", "BUY")
    if long_side and stop >= entry:
        return deny("STOP_WRONG_SIDE")
    if not long_side and stop <= entry:
        return deny("STOP_WRONG_SIDE")
    risk = planned_risk_usd(symbol, entry, stop, 1, fees)
    if risk > MAX_RISK_USD:
        d = deny("RISK_CAP_369_EXCEEDED")
        d.update({"symbol": symbol, "planned_risk_usd": risk,
                  "max_stop_points": max_stop_points(symbol, fees),
                  "point_value_usd": POINT_VALUES[symbol]})
        return d
    # Worst case today must also respect shared -$600.
    if float(shared_daily_pnl) - risk < DAILY_MAX_LOSS_USD:
        return deny("WOULD_BREACH_SHARED_DAILY_600")
    return {
        "allowed": True, "reason": "QUALIFIED_PAPER", "paper_only": True,
        "executed": False, "can_place_orders": False,
        "canPlaceOrders": False, "symbol": symbol,
        "instrument_label": symbol,  # ES stays ES; MES only if asked
        "qty": 1, "action": "LONG" if long_side else "SHORT",
        "entry": entry, "stop": stop, "tp1": event.get("tp1"),
        "planned_risk_usd": risk, "max_risk_usd": MAX_RISK_USD,
        "shared_daily_pnl": float(shared_daily_pnl),
        "daily_max_loss_usd": DAILY_MAX_LOSS_USD,
        "point_value_usd": POINT_VALUES[symbol],
        "feed_label": f"DELAYED ~{int(feed_delay_seconds)}s NOT LIVE CME",
        "one_position_total": True,
    }


def status(armed=False, shared_daily_pnl=0.0, open_positions=()):
    return {
        "paper_only": True, "armed": bool(armed),
        "default_off": True, "can_place_orders": False,
        "tickets": {s: {"point_value_usd": v,
                        "max_stop_points_at_369": max_stop_points(s)}
                    for s, v in POINT_VALUES.items()},
        "max_risk_usd": MAX_RISK_USD,
        "shared_daily_max_loss_usd": DAILY_MAX_LOSS_USD,
        "shared_daily_pnl": float(shared_daily_pnl),
        "open_positions": list(open_positions),
        "one_position_total": True,
        "note_en": "ES is $50/pt: $369 caps stop at 7.38pt. MES is a "
                   "different instrument, never silently substituted.",
        "note_es": "ES es $50/pt: $369 limita el stop a 7.38pt. MES es "
                   "otro instrumento, nunca sustituido en silencio.",
    }
