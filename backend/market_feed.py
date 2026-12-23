"""
MNQ market data feed.

Yahoo Finance CME endpoint returns DELAYED NQ futures (typically ~10 minutes).
Never label Yahoo ticks as real-time or live.
NQ (E-mini) and MNQ (Micro) trade at the SAME PRICE — MNQ is 1/10 contract size.
So we fetch NQ=F and broadcast it as the MNQ tick (delayed).

Symbol mapping:
    TradingView      :  CME_MINI:MNQ1!    (continuous front month)
    NinjaTrader      :  MNQ MM-YY         (e.g. MNQ 03-26 = MNQH26)
    Yahoo Finance    :  NQ=F              (continuous front month, same price as MNQ)
    Our backend      :  MNQ
"""
import asyncio
import logging
import os
import time
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)

YAHOO_URL: str = "https://query1.finance.yahoo.com/v8/finance/chart/NQ=F"
# ES (E-mini S&P 500) delayed Yahoo front month; MES trades at same price.
ES_YAHOO_URL: str = "https://query1.finance.yahoo.com/v8/finance/chart/ES=F"
HEADERS: Dict[str, str] = {"User-Agent": "Mozilla/5.0 (MNQScalpStacks/1.0)"}

# Last known good tick (warm cache so first connect is instant)
_last_tick: Dict[str, Any] = {
    "price": 0.0,
    "previous_close": 0.0,
    "change": 0.0,
    "change_percent": 0.0,
    "day_high": 0.0,
    "day_low": 0.0,
    "fetched_at": 0.0,
    "price_as_of": 0.0,
    "stale": True,
}

# Recent candle window for chart-aligned indicators (server-side fallback)
_minute_bars: List[Dict[str, Any]] = []
# Previous-day history for outer swing lines (Mark 2); never fed to
# EMA/VWAP indicator bars.
_history_bars: List[Dict[str, Any]] = []
# ES delayed bars (separate cache; never mixed with MNQ tape)
_es_minute_bars: List[Dict[str, Any]] = []
_es_bars_fetched_at: float = 0.0
_es_last_fetch_attempt: float = 0.0

# Freshness bookkeeping for the bar cache. _bars_fetched_at is the wall-clock
# time of the last SUCCESSFUL Yahoo fetch that replaced _minute_bars;
# _last_fetch_attempt throttles retries so a closed market costs at most one
# Yahoo call per BARS_REFRESH_MIN_INTERVAL_SECONDS across all callers.
_bars_fetched_at: float = 0.0
_last_fetch_attempt: float = 0.0

# A cache whose last successful fetch is older than this is stale and must be
# refreshed before it is served — regardless of whether it is non-empty.
# (Fix for the 2026-12-06 Sunday freeze: the old code refreshed only when the
# cache was completely empty, so Friday's bars were served all Sunday night.)
BARS_FRESH_SECONDS: float = 120.0
BARS_REFRESH_MIN_INTERVAL_SECONDS: float = 30.0
# Display staleness: the newest bar may legitimately lag ~10 minutes (Yahoo
# delay); beyond this the served window is reported stale to the client.
BARS_DISPLAY_STALE_SECONDS: float = 900.0


def _safe_float(v: Any, fallback: float = 0.0) -> float:
    """None-safe float coerce."""
    if v is None:
        return fallback
    try:
        return float(v)
    except (TypeError, ValueError):
        return fallback


def _build_bars(timestamps: List[int], q: Dict[str, List]) -> List[Dict[str, Any]]:
    """Zip Yahoo's parallel OHLCV arrays into bar dicts. Skips bars with no close."""
    opens = q.get("open", []) or []
    highs = q.get("high", []) or []
    lows = q.get("low", []) or []
    closes = q.get("close", []) or []
    volumes = q.get("volume", []) or []

    bars: List[Dict[str, Any]] = []
    for i, ts in enumerate(timestamps):
        if i >= len(closes) or closes[i] is None:
            continue
        close = float(closes[i])
        bars.append({
            "time": int(ts),
            "open": _safe_float(opens[i] if i < len(opens) else None, close),
            "high": _safe_float(highs[i] if i < len(highs) else None, close),
            "low": _safe_float(lows[i] if i < len(lows) else None, close),
            "close": close,
            "volume": int(volumes[i]) if i < len(volumes) and volumes[i] is not None else 0,
        })
    return bars


def _parse_yahoo_response(payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Pull meta + OHLCV out of Yahoo's nested response. Returns None on shape mismatch."""
    try:
        result = payload["chart"]["result"][0]
        meta = result["meta"]
        timestamps = result.get("timestamp", []) or []
        quote = result["indicators"]["quote"][0]
    except (KeyError, IndexError, TypeError) as e:
        logger.warning(f"yahoo response shape invalid: {e}")
        return None

    price = _safe_float(meta.get("regularMarketPrice"))
    return {
        "price": price,
        "previous_close": _safe_float(meta.get("previousClose"), price),
        "day_high": _safe_float(meta.get("regularMarketDayHigh")),
        "day_low": _safe_float(meta.get("regularMarketDayLow")),
        "currency": meta.get("currency", "USD"),
        "exchange": meta.get("exchangeName", "CME"),
        "market_state": meta.get("marketState", "UNKNOWN"),
        # Epoch of the print itself (regularMarketTime), NOT fetch time.
        # Yahoo CME is ~10m delayed, so this lags wall clock by ~600s in
        # session and by days over a weekend — the measured delay.
        "price_as_of": _safe_float(meta.get("regularMarketTime")),
        "bars": _build_bars(timestamps, quote),
    }


async def _fetch_yahoo(url: str = YAHOO_URL) -> Optional[Dict[str, Any]]:
    """Single network call to Yahoo's chart endpoint. Parsing handled by helpers."""
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            # 5d so previous-day swing lines (outer Mark 2) exist at the
            # open; indicator bars stay the last 1d window only.
            r = await client.get(url, params={"range": "5d", "interval": "1m"}, headers=HEADERS)
            r.raise_for_status()
            data = _parse_yahoo_response(r.json())
            if data and data["bars"]:
                cutoff = data["bars"][-1]["time"] - 86400
                data["history_bars"] = data["bars"]
                data["bars"] = [b for b in data["bars"] if b["time"] > cutoff]
            return data
    except Exception as e:
        logger.warning(f"yahoo fetch failed: {e}")
        return None


def _compute_indicators(bars: List[Dict[str, Any]]) -> Dict[str, float]:
    """EMA8, EMA9, EMA21, session VWAP, RSI14 from server-side bars (fallback when frontend chart hides them)."""
    if not bars:
        return {"ema8": 0.0, "ema9": 0.0, "ema21": 0.0, "vwap": 0.0, "rsi": 50.0}

    closes = [b["close"] for b in bars]

    def _ema(period: int) -> float:
        if len(closes) < period:
            return closes[-1]
        k = 2 / (period + 1)
        seed = sum(closes[:period]) / period
        for c in closes[period:]:
            seed = c * k + seed * (1 - k)
        return seed

    # Session VWAP across the entire day window
    cum_pv = cum_v = 0.0
    for b in bars:
        typ = (b["high"] + b["low"] + b["close"]) / 3
        cum_pv += typ * (b["volume"] or 1)
        cum_v += b["volume"] or 1
    vwap = cum_pv / cum_v if cum_v else closes[-1]

    # RSI14
    gains = losses = 0.0
    for i in range(1, min(15, len(closes))):
        diff = closes[i] - closes[i - 1]
        if diff >= 0:
            gains += diff
        else:
            losses -= diff
    avg_g = gains / 14
    avg_l = losses / 14
    rs = avg_g / avg_l if avg_l else 100
    rsi = 100 - (100 / (1 + rs)) if avg_l else 70

    return {
        "ema8": round(_ema(8), 2),
        "ema9": round(_ema(9), 2),
        "ema21": round(_ema(21), 2),
        "vwap": round(vwap, 2),
        "rsi": round(rsi, 1),
    }


def _merge_bars(incoming: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Merge bars by time; newer-source bars win per timestamp.

    A licensed feed (or the paper bridge's supplied tape) can carry bars
    minutes fresher than the delayed Yahoo window. A Yahoo refresh must
    never roll the tape backwards and erase those bars, so cached bars
    newer than Yahoo's last bar survive the refresh."""
    by_time = {int(b["time"]): dict(b) for b in incoming}
    last_incoming = max(by_time) if by_time else 0
    for b in _minute_bars:
        t = int(b["time"])
        if t > last_incoming:
            by_time[t] = dict(b)
    return [by_time[t] for t in sorted(by_time)][-1500:]


async def refresh_once() -> Dict[str, Any]:
    """Pull fresh tick from Yahoo, update cache, return the snapshot."""
    global _bars_fetched_at
    data = await _fetch_yahoo()
    if not data:
        _last_tick["stale"] = True
        return get_last()

    bars = _merge_bars(data["bars"])
    _minute_bars[:] = bars  # bounded cache, OOM guard
    if data.get("history_bars"):
        _history_bars[:] = data["history_bars"][-7500:]
    _bars_fetched_at = time.time()

    indicators = _compute_indicators(bars)
    price = data["price"]
    prev = data["previous_close"]

    _last_tick.update({
        "symbol": "MNQ",
        "price": round(price, 2),
        "close": round(price, 2),
        "previous_close": round(prev, 2),
        "change": round(price - prev, 2),
        "change_percent": round((price - prev) / prev * 100 if prev else 0, 2),
        "day_high": round(data["day_high"], 2),
        "day_low": round(data["day_low"], 2),
        "currency": data["currency"],
        "exchange": data["exchange"],
        "market_state": data["market_state"],
        "source": "yahoo:NQ=F",
        "fetched_at": time.time(),
        "price_as_of": data.get("price_as_of") or (bars[-1]["time"] if bars else 0.0),
        "stale": False,
        **indicators,
    })
    return get_last()


_live_override: Dict[str, Any] = {"price": None, "ts": 0.0, "as_of": 0.0,
                                  "source": "supplied:live"}

# Sources licensed for real-time machine use. TradingView is display-only
# (Terms \u00a73) and is NEVER in this set; its PRICE webhook is disabled
# (410, Dec 20 2026). Only a licensed API feed may label REAL-TIME.
LICENSED_REALTIME_SOURCES = frozenset({"massive:live"})

# A pushed print is trusted as the current tape for this long after
# ARRIVAL, so a stalled feed never presents an old print as current.
LIVE_OVERRIDE_TTL_SECONDS: float = 120.0
# Measured delay beyond this is STALE, not "delayed": Yahoo's expected
# ~600s CME delay plus 300s grace (same bound as notifications.py).
STALE_DELAY_SECONDS: float = 900.0


def tv_data_mode() -> str:
    """Legacy TV_DATA_MODE flag (default delayed), kept for the data-mode
    endpoint. It no longer grants a REAL-TIME label: TradingView data is
    display-only, so only LICENSED_REALTIME_SOURCES can label REAL-TIME.
    Yahoo is ALWAYS delayed."""
    mode = os.environ.get("TV_DATA_MODE", "delayed").strip().lower()
    return "realtime" if mode == "realtime" else "delayed"


def _human_age(seconds: float) -> str:
    if seconds < 3600:
        return f"{max(1, round(seconds / 60))}m"
    if seconds < 86400:
        return f"{seconds / 3600:.1f}h"
    return f"{seconds / 86400:.1f}d"


def _label(snap: Dict[str, Any], now: Optional[float] = None) -> Dict[str, Any]:
    """Measured-delay label. Never hard-code "10m": a Friday print served
    on Saturday is STALE with its real age, and a licensed-feed print
    minutes old is DELAYED, whatever any env flag says."""
    now = time.time() if now is None else now
    as_of = _safe_float(snap.get("price_as_of"))
    delay = (now - as_of) if as_of > 0 else None
    snap["delay_seconds"] = round(delay, 1) if delay is not None else None
    is_licensed = snap.get("source") in LICENSED_REALTIME_SOURCES
    if is_licensed and delay is not None and delay <= 180:
        snap["data_mode"] = "realtime"
        snap["data_label"] = "REAL-TIME"
        snap["stale"] = False
    elif delay is None:
        snap["data_mode"] = "delayed"
        snap["data_label"] = "DELAYED 10m"
    elif delay > STALE_DELAY_SECONDS:
        snap["data_mode"] = "delayed"
        snap["data_label"] = f"STALE · {_human_age(delay)} old"
        snap["stale"] = True
    else:
        snap["data_mode"] = "delayed"
        snap["data_label"] = f"DELAYED ~{_human_age(max(delay, 0.0))}"
        if snap.get("price"):
            snap["stale"] = False
    return snap


def set_live_price(price: float, bar: Optional[Dict[str, Any]] = None,
                   as_of: Optional[float] = None,
                   source: str = "supplied:live") -> None:
    """Price pushed by a licensed feed or the paper bridge's supplied tape.

    `source` names the caller honestly ("massive:live" for the licensed
    feed, "supplied:paper-bridge" for bridge-supplied prices) — never
    "tradingview:live": TradingView PRICE ingestion is disabled
    (display-only, Terms \u00a73). When a 1-minute bar is carried it is
    upserted so chart/indicators/Strategy B see the same tape as the
    price. `as_of` is the print's own epoch so measured delay is honest."""
    fp = round(float(price), 2)
    now = time.time()
    bar_time = 0
    if bar:
        try:
            bar_time = int(float(bar.get("time") or 0))
        except (TypeError, ValueError):
            bar_time = 0
        if bar_time > 10_000_000_000:  # epoch milliseconds from Pine
            bar_time //= 1000
    if bar_time > 0:
        close = _safe_float(bar.get("close"), fp) or fp
        new_bar = {
            "time": bar_time,
            "open": _safe_float(bar.get("open"), close) or close,
            "high": max(_safe_float(bar.get("high"), close) or close, close),
            "low": min(_safe_float(bar.get("low"), close) or close, close),
            "close": close,
            "volume": int(_safe_float(bar.get("volume"))),
        }
        for i, b in enumerate(_minute_bars):
            if int(b["time"]) == bar_time:
                # Same forming bar: widen range, keep earliest open.
                new_bar["open"] = b["open"]
                new_bar["high"] = max(b["high"], new_bar["high"])
                new_bar["low"] = min(b["low"], new_bar["low"])
                new_bar["volume"] = max(int(b.get("volume") or 0), new_bar["volume"])
                _minute_bars[i] = new_bar
                break
        else:
            _minute_bars.append(new_bar)
            _minute_bars.sort(key=lambda b: int(b["time"]))
            del _minute_bars[:-1500]
    _live_override["price"] = fp
    _live_override["ts"] = now
    _live_override["source"] = source
    # Bar-open epoch is the print's own time; without a bar, arrival time
    # is all we know (delay then measures webhook age, labeled by mode).
    _live_override["as_of"] = float(as_of or bar_time or now)


def get_last() -> Dict[str, Any]:
    """Return cached snapshot (does not network). Prefers a fresh pushed price."""
    snap = dict(_last_tick)
    lp, ts = _live_override["price"], _live_override["ts"]
    if lp and time.time() - ts < LIVE_OVERRIDE_TTL_SECONDS:
        prev = snap.get("previous_close") or 0
        snap.update({
            "price": lp, "close": lp,
            "change": round(lp - prev, 2) if prev else snap.get("change"),
            "change_percent": round((lp - prev) / prev * 100, 2) if prev else snap.get("change_percent"),
            "source": _live_override.get("source") or "supplied:live",
            "price_as_of": _live_override.get("as_of") or ts,
            "fetched_at": ts,
            "stale": False,
        })
    return _label(snap)


def exit_monitor_price(snap: Dict[str, Any],
                       now: Optional[float] = None) -> Optional[float]:
    """Price safe to drive paper bracket exits, or None.

    The Yahoo tape is DELAYED (~10m) — a delayed print below a stop
    still proves the stop was crossed, and booking the bracket exit
    late beats never booking it (Dec 15, 2026 stop failure). But a
    failed fetch must not re-drive exits on an ancient cached price:
    require a finite positive price whose PRINT (price_as_of, falling
    back to fetched_at for legacy snapshots) is within the stale bound
    (expected delay + grace) and not flagged stale. Fetch time alone
    proves nothing — Yahoo happily re-serves Friday's print all weekend
    with a fresh fetched_at."""
    try:
        price = float(snap.get("price") or 0)
    except (TypeError, ValueError):
        return None
    if price <= 0 or snap.get("stale"):
        return None
    as_of = snap.get("price_as_of") or snap.get("fetched_at") or 0
    if not as_of:
        return None
    if (now if now is not None else time.time()) - float(as_of) > STALE_DELAY_SECONDS:
        return None
    return price


def get_bars() -> List[Dict[str, Any]]:
    return list(_minute_bars)


def get_history_bars() -> List[Dict[str, Any]]:
    return list(_history_bars)


def bars_fetch_age_seconds() -> Optional[float]:
    """Seconds since the last successful fetch that set the bar cache.
    None when no fetch has ever succeeded in this process."""
    if not _bars_fetched_at:
        return None
    return time.time() - _bars_fetched_at


def last_bar_age_seconds() -> Optional[float]:
    """Age of the newest cached bar relative to now. None when the cache is
    empty. In normal operation this sits near the ~10-minute Yahoo delay."""
    if not _minute_bars:
        return None
    return time.time() - _minute_bars[-1]["time"]


def bars_display_stale() -> bool:
    """True when the served window should be labeled stale to clients: no
    bars at all, or the newest bar is older than the display threshold."""
    age = last_bar_age_seconds()
    return age is None or age > BARS_DISPLAY_STALE_SECONDS


async def refresh_bars_if_stale() -> bool:
    """Refresh the bar cache when its last successful fetch is older than
    BARS_FRESH_SECONDS (or never happened). Throttled by
    BARS_REFRESH_MIN_INTERVAL_SECONDS across attempts, success or failure,
    so polling callers cannot hammer Yahoo while the market is closed.
    Returns True when a refresh was attempted."""
    global _last_fetch_attempt
    age = bars_fetch_age_seconds()
    if age is not None and age <= BARS_FRESH_SECONDS:
        return False
    now = time.time()
    if now - _last_fetch_attempt < BARS_REFRESH_MIN_INTERVAL_SECONDS:
        return False
    _last_fetch_attempt = now
    await refresh_once()
    return True

async def refresh_es_once() -> bool:
    """Pull delayed ES=F bars into the separate ES cache. Never touches MNQ."""
    global _es_bars_fetched_at
    data = await _fetch_yahoo(ES_YAHOO_URL)
    if not data or not data.get("bars"):
        return False
    _es_minute_bars[:] = data["bars"][-1500:]
    _es_bars_fetched_at = time.time()
    return True


def get_es_bars() -> List[Dict[str, Any]]:
    return list(_es_minute_bars)


def es_bars_display_stale() -> bool:
    if not _es_minute_bars:
        return True
    return (time.time() - _es_minute_bars[-1]["time"]) > BARS_DISPLAY_STALE_SECONDS


async def refresh_es_bars_if_stale() -> bool:
    global _es_last_fetch_attempt
    age = (time.time() - _es_bars_fetched_at) if _es_bars_fetched_at else None
    if age is not None and age <= BARS_FRESH_SECONDS:
        return False
    now = time.time()
    if now - _es_last_fetch_attempt < BARS_REFRESH_MIN_INTERVAL_SECONDS:
        return False
    _es_last_fetch_attempt = now
    await refresh_es_once()
    return True


# ---------- WebSocket broadcaster ----------

class TickBroker:
    """Fan-out WebSocket connections. Single fetcher → many subscribers."""

    def __init__(self) -> None:
        self._clients: set = set()
        self._task: Optional[asyncio.Task] = None
        self._poll_seconds: int = 3

    def register(self, ws: Any) -> None:
        self._clients.add(ws)
        if not self._task or self._task.done():
            self._task = asyncio.create_task(self._loop())

    def unregister(self, ws: Any) -> None:
        self._clients.discard(ws)

    async def _loop(self) -> None:
        while self._clients:
            try:
                snap = await refresh_once()
                dead: List[Any] = []
                for c in list(self._clients):
                    try:
                        await c.send_json(snap)
                    except Exception:
                        dead.append(c)
                for d in dead:
                    self._clients.discard(d)
            except Exception as e:
                logger.warning(f"tick loop error: {e}")
            await asyncio.sleep(self._poll_seconds)


broker: TickBroker = TickBroker()
