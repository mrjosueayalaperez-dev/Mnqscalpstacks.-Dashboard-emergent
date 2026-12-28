from fastapi import FastAPI, APIRouter, HTTPException, BackgroundTasks, Request, WebSocket, WebSocketDisconnect, Depends, Header
from fastapi.responses import RedirectResponse, JSONResponse
from market_feed import broker as tick_broker, refresh_once as refresh_mnq, get_last as get_last_mnq, set_live_price as market_feed_set_live_price, tv_data_mode
from market_context import get_market_context
import ati
import proof
import auth as auth_module
import pnl_journal
import analytics
import notify
import notifications
import strategy_engine
import market_calendar
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import math
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any
import uuid
import re
import json
from datetime import datetime, timezone, timedelta
import httpx
import secrets
import hashlib
import hmac
from pydantic import ValidationError
from temporal import ingest_client as tv_ingest_client  # Temporal hook; OFF unless TEMPORAL_ENABLED=true
from emergentintegrations.llm.chat import LlmChat, UserMessage, is_llm_configured
from copilot import UsageChunk, build_copilot_router, build_provider_dispatch, copilot_enabled, with_disclaimer, METHOD_PROMPT

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
client = AsyncIOMotorClient(mongo_url, serverSelectionTimeoutMS=5000)
db = client[os.environ.get('DB_NAME', 'test_database')]

# API Keys
ALPHA_VANTAGE_KEY = os.environ.get('ALPHA_VANTAGE_KEY', 'demo')
EMERGENT_LLM_KEY = os.environ.get('EMERGENT_LLM_KEY')
DISCORD_WEBHOOK_URL = os.environ.get('DISCORD_WEBHOOK_URL', '')
STRIPE_API_KEY = os.environ.get('STRIPE_API_KEY', '')

# Subscription tiers
SUBSCRIPTION_TIERS = {
    "free": {"name": "Free", "price": 0.0, "discord_env": "DISCORD_INVITE_FREE"},
    "pro": {"name": "Pro", "price": 49.00, "discord_env": "DISCORD_INVITE_PRO"},
    "premium": {"name": "Premium", "price": 99.99, "discord_env": "DISCORD_INVITE_PRO"},
    "elite": {"name": "Elite", "price": 149.00, "discord_env": "DISCORD_INVITE_ELITE"},
}

# Discord invite links
DISCORD_INVITES = {
    "free": os.environ.get("DISCORD_INVITE_FREE", ""),
    "pro": os.environ.get("DISCORD_INVITE_PRO", ""),
    "premium": os.environ.get("DISCORD_INVITE_PRO", ""),
    "elite": os.environ.get("DISCORD_INVITE_ELITE", ""),
}

# Affiliate / partner outbound URLs (revenue tracking)
AFFILIATE_URLS = {
    "ninjatrader": os.environ.get("AFFILIATE_URL_NINJATRADER", "https://ninjatrader.com/"),
    "tradingview": os.environ.get("AFFILIATE_URL_TRADINGVIEW", "https://www.tradingview.com/"),
    "gpay": os.environ.get("AFFILIATE_URL_GPAY", "https://pay.google.com/"),
    "discord": os.environ.get("AFFILIATE_URL_DISCORD", "https://discord.com/"),
}

# Signal Engine State (in-memory for fast access)
signal_engine_state = {
    "kill_switch": False,
    "started_at": datetime.now(timezone.utc).isoformat(),
    "total_signals": 0,
    "errors": 0,
    "last_signal_time": None,
    "last_error": None,
    "session_filter": True,
    "globex": True,
    "aggressive": True,
    "cooldown_min": 3,
    "last_eval": None,
}

# Create the main app with a proper title (drives the OpenAPI spec Retool consumes)
app = FastAPI(
    title="MNQ Scalp Stacks API",
    description="Operator cockpit + subscriber/admin/market backend. Retool-ready.",
    version="1.5.0",
    openapi_url="/api/openapi.json",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_tags=[
        {"name": "operator", "description": "Personal trading cockpit (orders, state, journal, controls)."},
        {"name": "market",   "description": "Live MNQ feed + multi-day context."},
        {"name": "signals",  "description": "Signal engine, TradingView webhooks, Pine script."},
        {"name": "admin",    "description": "Subscriber management + affiliate revenue."},
        {"name": "public",   "description": "Public performance / leaderboard / referrals."},
        {"name": "ati",      "description": "NinjaTrader ATI bridge (Phase 2 real order routing)."},
    ],
)
api_router = APIRouter(prefix="/api")

# ---- Retool integration guard ----
# Retool + any other write client must present X-API-Key on state-mutating endpoints.
# Reads (GET) stay open so the public site / Retool dashboards can display data
# without needing keys. Configure via env: RETOOL_API_KEY=<any long random string>.
RETOOL_API_KEY = os.environ.get("RETOOL_API_KEY", "")
SIGNAL_WEBHOOK_SECRET = os.environ.get("SIGNAL_WEBHOOK_SECRET", "")


def require_write_key(x_api_key: Optional[str] = Header(default=None, alias="X-API-Key")) -> None:
    """FastAPI dependency on mutating endpoints. FAILS CLOSED: 503 when RETOOL_API_KEY
    is unset, 401 on missing/wrong key (constant-time compare)."""
    if not RETOOL_API_KEY:
        raise HTTPException(status_code=503, detail="Write access disabled: server key not configured")
    if not x_api_key or not hmac.compare_digest(x_api_key.encode(), RETOOL_API_KEY.encode()):
        raise HTTPException(status_code=401, detail="Missing or invalid X-API-Key header")


# ---- KPI hygiene (CFTC 4.41): demo/test/generated rows never feed KPIs ----
KPI_EXCLUDED_SOURCES = ["demo", "test", "seed", "random"]
KPI_SIGNAL_FILTER: Dict[str, Any] = {"source": {"$nin": KPI_EXCLUDED_SOURCES}, "is_test": {"$ne": True}, "is_demo": {"$ne": True}}


def _kpi_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """In-Python twin of KPI_SIGNAL_FILTER (for paths that already loaded rows)."""
    return [r for r in rows if r.get("source") not in KPI_EXCLUDED_SOURCES
            and not r.get("is_test") and not r.get("is_demo")]

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ============== Models ==============

class WatchlistItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    symbol: str
    name: str
    target_price: Optional[float] = None
    stop_loss: Optional[float] = None
    notes: Optional[str] = None
    category: str = "stock"  # stock, futures
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class WatchlistItemCreate(BaseModel):
    symbol: str
    name: str
    target_price: Optional[float] = None
    stop_loss: Optional[float] = None
    notes: Optional[str] = None
    category: str = "stock"

class TradeEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    symbol: str
    entry_price: float
    exit_price: Optional[float] = None
    quantity: int
    side: str  # long, short
    status: str = "open"  # open, closed
    entry_date: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    exit_date: Optional[datetime] = None
    pnl: Optional[float] = None
    notes: Optional[str] = None

class TradeEntryCreate(BaseModel):
    symbol: str
    entry_price: float
    quantity: int
    side: str
    notes: Optional[str] = None

class TradeEntryUpdate(BaseModel):
    exit_price: Optional[float] = None
    status: Optional[str] = None
    notes: Optional[str] = None

class ChecklistItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    text: str
    completed: bool = False
    category: str = "premarket"  # premarket, rules, postmarket
    order: int = 0

class ChecklistItemCreate(BaseModel):
    text: str
    category: str = "premarket"
    order: int = 0

class Alert(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    symbol: str
    alert_type: str  # breakout, vwap_cross, price_target, stop_loss
    condition: str
    target_value: float
    triggered: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class AlertCreate(BaseModel):
    symbol: str
    alert_type: str
    condition: str
    target_value: float

class AIAnalysisRequest(BaseModel):
    symbol: str
    context: Optional[str] = None
    analysis_type: str = "general"  # general, entry, exit, sentiment

class PositionSizeRequest(BaseModel):
    entry_price: float
    stop_loss: float
    risk_amount: float = 30.0  # Default $30 risk (middle of $20-$40 range)
    account_balance: Optional[float] = None

class PositionSizeResponse(BaseModel):
    entry_price: float
    stop_loss: float
    risk_amount: float
    risk_per_share: float
    position_size: int
    total_position_value: float
    target_1r: float  # 1:1 risk-reward
    target_2r: float  # 1:2 risk-reward
    max_loss: float
    potential_profit_1r: float
    potential_profit_2r: float

# ============== Signal Engine Models ==============

class TradingViewWebhook(BaseModel):
    type: Optional[str] = None  # buy, sell
    symbol: Optional[str] = "MNQ"
    price: Optional[str] = None
    time: Optional[str] = None

class Signal(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    symbol: str = "MNQ"
    side: str  # long, short
    entry_price: float
    stop_loss: float
    tp1: float
    tp2: float
    confluence_score: int = 0
    components: Dict[str, bool] = {}
    trend_direction: str = "neutral"
    status: str = "active"  # active, hit_tp1, hit_tp2, stopped, expired
    outcome: Optional[str] = None  # win, loss, breakeven
    pnl_points: Optional[float] = None
    discord_sent: bool = False
    source: str = "engine"  # engine, webhook, test
    data_label: str = "PAPER"  # every signal is a paper/educational signal
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class KillSwitchRequest(BaseModel):
    enabled: bool
    reason: Optional[str] = None

class SubscriberCreate(BaseModel):
    email: str
    name: Optional[str] = None
    tier: str = "free"  # free, pro, elite
    referral_code: Optional[str] = None  # Code used during signup

class CheckoutRequest(BaseModel):
    tier: str  # pro, elite
    origin_url: str
    email: str = ""  # logged-in user's email for auto tier upgrade

class BacktestResult(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    strategy_name: str = "MNQ Scalp Stack v2"
    timeframe: str = "1m"
    symbol: str = "MNQ"
    period_start: str = ""
    period_end: str = ""
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    net_profit: float = 0.0
    max_drawdown: float = 0.0
    max_drawdown_pct: float = 0.0
    sharpe_ratio: float = 0.0
    avg_trade: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    largest_win: float = 0.0
    largest_loss: float = 0.0
    max_consecutive_wins: int = 0
    max_consecutive_losses: int = 0
    notes: Optional[str] = None
    is_verified: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class BacktestCreate(BaseModel):
    strategy_name: str = "MNQ Scalp Stack v2"
    timeframe: str = "1m"
    symbol: str = "MNQ"
    period_start: str = ""
    period_end: str = ""
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    profit_factor: float = 0.0
    net_profit: float = 0.0
    max_drawdown: float = 0.0
    max_drawdown_pct: float = 0.0
    sharpe_ratio: float = 0.0
    avg_trade: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    largest_win: float = 0.0
    largest_loss: float = 0.0
    max_consecutive_wins: int = 0
    max_consecutive_losses: int = 0
    notes: Optional[str] = None

# ============== Signal Engine Functions ==============

def _discord_webhook_configured() -> bool:
    """True when a real webhook is set. Never returns the URL."""
    return notifications.discord_webhook_configured(DISCORD_WEBHOOK_URL)


def _format_signal_pillars(components: dict) -> str:
    pillars = []
    if components.get("ema21_cross"):
        pillars.append("EMA21 Cross")
    if components.get("vwap_filter"):
        pillars.append("VWAP")
    if not pillars:
        pillars = ["EMA21", "VWAP"]
    return " + ".join(pillars) + " Confirmed"


def _rr_ratio(entry: float, stop: float, tp1: float) -> str:
    risk = abs(entry - stop)
    if risk <= 0:
        return "N/A"
    return f"{abs(tp1 - entry) / risk:.1f}:1"


def _build_discord_payload(signal: dict) -> dict:
    is_long = signal.get("side") == "long"
    side_label = "LONG" if is_long else ("SHORT" if signal.get("side") == "short" else "WAIT")

    pillar_status = _format_signal_pillars(signal.get("components", {}))
    score = signal.get("confluence_score", 0)

    entry = signal.get("entry_price", 0)
    stop = signal.get("stop_loss", 0)
    tp1 = signal.get("tp1", 0)
    rr = _rr_ratio(entry, stop, tp1)

    source = str(signal.get("source") or "")
    body = notifications.format_alert_message({
        "strategy": signal.get("strategy_name") or f"Scalp Punch (legacy path — not Strategy A/B) ({score}/2)",
        "instrument": signal.get("symbol") or "MNQ",
        "timeframe": signal.get("interval") or signal.get("timeframe") or "1m",
        "direction": side_label,
        "trigger": (
            f"{pillar_status}; entry {entry:.2f}, stop {stop:.2f}, TP1 {tp1:.2f}, "
            f"TP2 {signal.get('tp2', 0):.2f}, R:R {rr}, trend {signal.get('trend_direction', 'neutral')}"
        ),
        "data_label": notifications.signal_feed_label(signal),
        "data_source": source,
        "timestamp_et": None,
    })
    return {"username": body["username"], "embeds": body["embeds"]}


async def send_discord_signal(signal: dict) -> bool:
    """Send a practice Discord alert (retry, dedup, stale guard). Never implies an order was placed."""
    source = str(signal.get("source") or "")
    created = signal.get("created_at")
    payload = {
        "strategy": signal.get("strategy_name") or "Scalp Punch (legacy path — not Strategy A/B)",
        "instrument": signal.get("symbol") or "MNQ",
        "timeframe": signal.get("interval") or signal.get("timeframe") or "1m",
        "direction": "LONG" if signal.get("side") == "long" else ("SHORT" if signal.get("side") == "short" else "WAIT"),
        "trigger": signal.get("note") or signal.get("reason") or "",
        "data_label": notifications.signal_feed_label(signal),
        "data_source": source,
        "as_of": created,
        "timestamp_et": None,
    }
    # Prefer an explicit trigger from components, without claiming order flow.
    comps = signal.get("components") or {}
    if not signal.get("note") and not signal.get("reason"):
        bits = []
        if comps.get("ema21_cross"):
            bits.append("EMA 21 condition")
        if comps.get("vwap_filter"):
            bits.append("VWAP condition")
        if comps.get("ema9_cross"):
            bits.append("EMA 9 condition")
        payload["trigger"] = ", ".join(bits) if bits else "legacy scalp-punch path (see dashboard card)"
    result = await notifications.deliver_discord(
        payload,
        store=notifications.MongoDeliveryStore(db),
    )
    return result.get("status") == "delivered"


async def check_duplicate_signal(symbol: str, side: str, minutes: int = 5) -> bool:
    """Check if a similar signal was already sent recently"""
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
    existing = await db.signals.find_one({
        "symbol": symbol,
        "side": side,
        "created_at": {"$gte": cutoff},
        "status": "active"
    })
    return existing is not None


def compute_confluence(price: float, prev_high: float, prev_low: float,
                       open_price: float, close_price: float,
                       high_price: float, low_price: float,
                       ema20: float, ema50: float) -> dict:
    """Compute MNQ Scalp Punch confluence
    BUY Punch: Price crosses above EMA21 + Price > VWAP
    SELL Punch: Price crosses below EMA21 + Price < VWAP
    """
    ema21 = ema20  # Using ema20 as proxy for EMA21
    vwap = ema50   # Using ema50 as proxy for VWAP

    # EMA21 crossover detection
    ema21_cross_above = close_price > ema21 and open_price <= ema21
    ema21_cross_below = close_price < ema21 and open_price >= ema21

    # VWAP filter
    above_vwap = close_price > vwap
    below_vwap = close_price < vwap

    # Scalp Punch signals
    buy_punch = ema21_cross_above and above_vwap
    sell_punch = ema21_cross_below and below_vwap

    # Score: EMA21 cross + VWAP confirmation
    long_score = int(ema21_cross_above) + int(above_vwap)
    short_score = int(ema21_cross_below) + int(below_vwap)

    return {
        "ema21_cross_above": ema21_cross_above,
        "ema21_cross_below": ema21_cross_below,
        "above_vwap": above_vwap,
        "below_vwap": below_vwap,
        "long_score": long_score,
        "short_score": short_score,
        "long_signal": buy_punch,
        "short_signal": sell_punch,
        "trend_direction": "bullish" if above_vwap else ("bearish" if below_vwap else "neutral"),
    }

# ============== Stock Data Functions ==============

async def fetch_stock_quote(symbol: str) -> Dict[str, Any]:
    """Fetch real-time stock quote from Alpha Vantage"""
    async with httpx.AsyncClient() as client:
        try:
            url = f"https://www.alphavantage.co/query?function=GLOBAL_QUOTE&symbol={symbol}&apikey={ALPHA_VANTAGE_KEY}"
            response = await client.get(url, timeout=10.0)
            data = response.json()
            
            if "Global Quote" in data and data["Global Quote"]:
                quote = data["Global Quote"]
                return {
                    "symbol": quote.get("01. symbol", symbol),
                    "price": float(quote.get("05. price", 0)),
                    "change": float(quote.get("09. change", 0)),
                    "change_percent": quote.get("10. change percent", "0%").replace("%", ""),
                    "volume": int(quote.get("06. volume", 0)),
                    "high": float(quote.get("03. high", 0)),
                    "low": float(quote.get("04. low", 0)),
                    "open": float(quote.get("02. open", 0)),
                    "previous_close": float(quote.get("08. previous close", 0)),
                }
            return None
        except Exception as e:
            logger.error(f"Error fetching quote for {symbol}: {e}")
            return None

async def fetch_intraday_data(symbol: str) -> List[Dict]:
    """Fetch intraday data for charts"""
    async with httpx.AsyncClient() as client:
        try:
            url = f"https://www.alphavantage.co/query?function=TIME_SERIES_INTRADAY&symbol={symbol}&interval=5min&apikey={ALPHA_VANTAGE_KEY}"
            response = await client.get(url, timeout=10.0)
            data = response.json()
            
            if "Time Series (5min)" in data:
                series = data["Time Series (5min)"]
                result = []
                for timestamp, values in list(series.items())[:50]:
                    result.append({
                        "time": timestamp,
                        "open": float(values["1. open"]),
                        "high": float(values["2. high"]),
                        "low": float(values["3. low"]),
                        "close": float(values["4. close"]),
                        "volume": int(values["5. volume"])
                    })
                return list(reversed(result))
            return []
        except Exception as e:
            logger.error(f"Error fetching intraday for {symbol}: {e}")
            return []

async def fetch_technical_indicators(symbol: str) -> Dict[str, Any]:
    """Fetch technical indicators - EMA, RSI"""
    indicators = {}
    async with httpx.AsyncClient() as client:
        try:
            # EMA 9
            url = f"https://www.alphavantage.co/query?function=EMA&symbol={symbol}&interval=5min&time_period=9&series_type=close&apikey={ALPHA_VANTAGE_KEY}"
            response = await client.get(url, timeout=10.0)
            data = response.json()
            if "Technical Analysis: EMA" in data:
                ema_data = list(data["Technical Analysis: EMA"].values())[:1]
                if ema_data:
                    indicators["ema9"] = float(ema_data[0]["EMA"])
            
            # EMA 21
            url = f"https://www.alphavantage.co/query?function=EMA&symbol={symbol}&interval=5min&time_period=21&series_type=close&apikey={ALPHA_VANTAGE_KEY}"
            response = await client.get(url, timeout=10.0)
            data = response.json()
            if "Technical Analysis: EMA" in data:
                ema_data = list(data["Technical Analysis: EMA"].values())[:1]
                if ema_data:
                    indicators["ema21"] = float(ema_data[0]["EMA"])
            
            # RSI
            url = f"https://www.alphavantage.co/query?function=RSI&symbol={symbol}&interval=5min&time_period=14&series_type=close&apikey={ALPHA_VANTAGE_KEY}"
            response = await client.get(url, timeout=10.0)
            data = response.json()
            if "Technical Analysis: RSI" in data:
                rsi_data = list(data["Technical Analysis: RSI"].values())[:1]
                if rsi_data:
                    indicators["rsi"] = float(rsi_data[0]["RSI"])
                    
        except Exception as e:
            logger.error(f"Error fetching indicators for {symbol}: {e}")
    
    return indicators

# ============== API Routes ==============

@api_router.get("/")
async def root():
    return {"message": "Trading Command Center API"}

# Stock Data Routes
def _data_unavailable(what: str, symbol: str = "") -> None:
    """No generated/mock market data is ever returned (CFTC 4.41)."""
    raise HTTPException(status_code=503, detail={"status": "data_unavailable", "what": what, "symbol": symbol,
                                                 "message": "Data unavailable — no synthetic data is served."})


@api_router.get("/stocks/quote/{symbol}")
async def get_stock_quote(symbol: str):
    """Quote from Alpha Vantage; 503 data_unavailable if the provider returns nothing."""
    quote = await fetch_stock_quote(symbol.upper())
    if not quote:
        _data_unavailable("quote", symbol.upper())
    return quote

@api_router.get("/stocks/intraday/{symbol}")
async def get_intraday(symbol: str):
    """Intraday candles from Alpha Vantage; never generated."""
    data = await fetch_intraday_data(symbol.upper())
    if not data:
        _data_unavailable("intraday", symbol.upper())
    return {"data": data}

@api_router.get("/stocks/indicators/{symbol}")
async def get_indicators(symbol: str):
    """Provider indicators only. VWAP is not approximated (was ema9*0.995)."""
    indicators = await fetch_technical_indicators(symbol.upper())
    if not indicators:
        _data_unavailable("indicators", symbol.upper())
    indicators["vwap"] = None
    indicators["vwap_note"] = "VWAP unavailable from provider"
    return indicators

@api_router.get("/stocks/scanner")
async def scan_stocks(min_change: float = 3.0):
    """Scan for stocks with unusual activity (real quotes only, no random fill-ins)."""
    symbols = ["AMD", "PLTR", "NIO", "RKLB", "PLUG", "SNAP", "F", "OPEN", "RIVN"]
    results = []
    for symbol in symbols[:5]:  # Limit to conserve API calls
        quote = await fetch_stock_quote(symbol)
        if quote:
            change_pct = float(quote.get("change_percent", "0").replace("%", ""))
            if abs(change_pct) >= min_change:
                results.append({**quote, "alert_type": "breakout" if change_pct > 0 else "breakdown"})
    return {"scanners": results, "status": "ok" if results else "data_unavailable"}

# MNQ Futures Routes — paper tape (CME via Yahoo NQ=F delayed ~10m, or the
# a licensed feed (Massive scaffold, env-gated OFF) when enabled; NQ/MNQ same price.
# TradingView PRICE webhook tape ingestion is DISABLED (Terms §3 display-only).
@api_router.get("/market/data-mode", tags=["market"])
async def market_data_mode() -> Dict[str, Any]:
    """Drives UI feed labels. Env TV_DATA_MODE=delayed|realtime (default delayed)."""
    mode = tv_data_mode()
    snap = get_last_mnq()
    return {"tv_data_mode": mode, "tv_label": "REAL-TIME" if mode == "realtime" else "DELAYED 10m",
            "yahoo_label": "DELAYED 10m", "ingest": "/api/signals/tradingview (secret in JSON body or X-Webhook-Secret header; PRICE tape ingestion disabled — TradingView display-only)",
            "price_tape_ingestion": "disabled",
            # Measured, not assumed: seconds between the print's own
            # timestamp and now (None until the first print lands).
            "measured_delay_seconds": snap.get("delay_seconds"),
            "price_as_of": snap.get("price_as_of") or None,
            "data_source": snap.get("source"), "data_label": snap.get("data_label"),
            "stale": snap.get("stale", True)}


@api_router.get("/futures/mnq", tags=["market"])
async def get_mnq_data() -> Dict[str, Any]:
    """MNQ paper-tape snapshot with measured delay. Cached tick on errors."""
    snap = await refresh_mnq()
    if not snap.get("price"):
        # Empty cache + fetch failed — return last known good or hard fallback
        snap = get_last_mnq()
    return {
        "symbol": "MNQ",
        "price": snap.get("price", 0),
        "close": snap.get("close", snap.get("price", 0)),
        "previous_close": snap.get("previous_close", 0),
        "change": snap.get("change", 0),
        "change_percent": str(snap.get("change_percent", 0)),
        "high": snap.get("day_high", 0),
        "low": snap.get("day_low", 0),
        "vwap": snap.get("vwap", 0),
        "ema8": snap.get("ema8", 0),
        "ema9": snap.get("ema9", 0),
        "ema21": snap.get("ema21", 0),
        "rsi": snap.get("rsi", 50),
        "data_source": snap.get("source", "yahoo:NQ=F"),
        "data_mode": snap.get("data_mode", "delayed"),
        "data_label": snap.get("data_label", "DELAYED 10m"),
        "market_state": snap.get("market_state", "UNKNOWN"),
        "exchange": snap.get("exchange", "CME"),
        "stale": snap.get("stale", False),
        "fetched_at": snap.get("fetched_at", 0),
        "price_as_of": snap.get("price_as_of") or None,
        "delay_seconds": snap.get("delay_seconds"),
        "is_mock": False,
        "wave_valid": True,
    }


@app.websocket("/api/ws/mnq")
async def mnq_socket(ws: WebSocket):
    """Live MNQ tick stream (~3s cadence, server-side fan-out)."""
    await ws.accept()
    # Immediately send the cached snapshot so client gets instant data
    snap = get_last_mnq()
    if snap.get("price"):
        try:
            await ws.send_json(snap)
        except Exception:
            return
    tick_broker.register(ws)
    try:
        while True:
            # Keep the socket alive; we only need to listen for client disconnect
            msg = await ws.receive_text()
            if msg == "ping":
                await ws.send_text("pong")
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning(f"ws error: {e}")
    finally:
        tick_broker.unregister(ws)


# Multi-day market context (PDH/PDL, ADR, range expansion, trend)
@api_router.get("/market/context", tags=["market"])
async def market_context() -> Dict[str, Any]:
    ctx = await get_market_context()
    if not ctx:
        raise HTTPException(status_code=503, detail="Market context unavailable")
    return ctx


# Public minimal health probe (Dec 19, 2026): exactly five fields, no
# secrets, balances, positions detail, or other internals. Paper only;
# automation_paused defaults True (fail-closed) if operator state is
# somehow absent, and position_flat is derived only from side/qty.
@api_router.get("/health", tags=["public"])
async def public_health() -> Dict[str, Any]:
    state = globals().get("_operator_state") or {}
    position = state.get("position") or {}
    try:
        qty = float(position.get("qty") or 0)
    except (TypeError, ValueError):
        qty = 0.0
    return {
        "status": "ok",
        "environment": "PAPER",
        "paper_only": True,
        "automation_paused": bool(state.get("automation_paused", True)),
        "position_flat": position.get("side") is None and qty == 0,
    }

@api_router.get("/deployment", tags=["public"])
async def deployment_info() -> Dict[str, Any]:
    """Version visibility: commit from Render env, never secrets."""
    import os as _os
    return {"service":"mnq-scalp-stacks-backend","environment":"PAPER","paper_only":True,
      "git_commit":_os.environ.get("RENDER_GIT_COMMIT") or _os.environ.get("GIT_COMMIT") or "unknown",
      "git_branch":_os.environ.get("RENDER_GIT_BRANCH") or "unknown",
      "app_version":"1.5.0","data_source":"supplied:paper-bridge","data_label":"DELAYED ~1m",
      "live_cme":False,"proxy_label":"SPX500 CFD proxy - not ES/MES futures",
      "risk":{"qty":1,"symbol":"MNQ","per_trade_cap":369,"daily_max_loss":-600},
      "ninjatrader":{"account":"Sim101","compiled":False,"connected":False,"live_orders":False}}


# Watchlist Routes
@api_router.get("/watchlist", response_model=List[WatchlistItem])
async def get_watchlist():
    """Get all watchlist items"""
    items = await db.watchlist.find({}, {"_id": 0}).to_list(100)
    for item in items:
        if isinstance(item.get('created_at'), str):
            item['created_at'] = datetime.fromisoformat(item['created_at'])
    return items

@api_router.post("/watchlist", response_model=WatchlistItem)
async def add_to_watchlist(item: WatchlistItemCreate):
    """Add item to watchlist"""
    watchlist_item = WatchlistItem(**item.model_dump())
    doc = watchlist_item.model_dump()
    doc['created_at'] = doc['created_at'].isoformat()
    await db.watchlist.insert_one(doc)
    return watchlist_item

@api_router.delete("/watchlist/{item_id}")
async def remove_from_watchlist(item_id: str):
    """Remove item from watchlist"""
    result = await db.watchlist.delete_one({"id": item_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Item not found")
    return {"message": "Deleted"}

# Trade Journal Routes
@api_router.get("/trades", response_model=List[TradeEntry])
async def get_trades(status: Optional[str] = None):
    """Get all trades, optionally filtered by status"""
    query = {}
    if status:
        query["status"] = status
    trades = await db.trades.find(query, {"_id": 0}).to_list(100)
    for trade in trades:
        if isinstance(trade.get('entry_date'), str):
            trade['entry_date'] = datetime.fromisoformat(trade['entry_date'])
        if isinstance(trade.get('exit_date'), str):
            trade['exit_date'] = datetime.fromisoformat(trade['exit_date'])
    return trades

@api_router.post("/trades", response_model=TradeEntry)
async def create_trade(trade: TradeEntryCreate):
    """Create a new trade entry"""
    trade_entry = TradeEntry(**trade.model_dump())
    doc = trade_entry.model_dump()
    doc['entry_date'] = doc['entry_date'].isoformat()
    if doc['exit_date']:
        doc['exit_date'] = doc['exit_date'].isoformat()
    await db.trades.insert_one(doc)
    return trade_entry

@api_router.patch("/trades/{trade_id}", response_model=TradeEntry)
async def update_trade(trade_id: str, update: TradeEntryUpdate):
    """Update a trade (close it, add notes)"""
    existing = await db.trades.find_one({"id": trade_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Trade not found")
    
    update_data = update.model_dump(exclude_unset=True)
    
    if update_data.get("exit_price") and update_data.get("status") == "closed":
        entry_price = existing["entry_price"]
        quantity = existing["quantity"]
        side = existing["side"]
        exit_price = update_data["exit_price"]
        
        if side == "long":
            pnl = (exit_price - entry_price) * quantity
        else:
            pnl = (entry_price - exit_price) * quantity
        
        update_data["pnl"] = round(pnl, 2)
        update_data["exit_date"] = datetime.now(timezone.utc).isoformat()
    
    await db.trades.update_one({"id": trade_id}, {"$set": update_data})
    updated = await db.trades.find_one({"id": trade_id}, {"_id": 0})
    if isinstance(updated.get('entry_date'), str):
        updated['entry_date'] = datetime.fromisoformat(updated['entry_date'])
    if isinstance(updated.get('exit_date'), str):
        updated['exit_date'] = datetime.fromisoformat(updated['exit_date'])
    return updated

def _session_trade_stats(trades, now=None):
    """Single source of truth for 'session' (today, America/New_York) paper
    stats. Dec 14, 2026: Safety Sentinel/Performance showed all-time
    total_pnl labeled Session/Daily (+$22.50, 2 old trades) while Execution
    Hub computed today-only locally ($0.00, 0) — panels disagreed. All
    panels now read these session_* fields; total_* remains all-time."""
    from zoneinfo import ZoneInfo
    et = ZoneInfo("America/New_York")
    today = (now or datetime.now(timezone.utc)).astimezone(et).date()
    def trade_day(t):
        raw = t.get("exit_date") or t.get("entry_date")
        if isinstance(raw, str):
            try:
                raw = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except ValueError:
                return None
        if not isinstance(raw, datetime):
            return None
        if raw.tzinfo is None:
            raw = raw.replace(tzinfo=timezone.utc)
        return raw.astimezone(et).date()
    session = [t for t in trades if trade_day(t) == today]
    return {
        "session_date": today.isoformat(),
        "session_trades": len(session),
        "session_closed_trades": len(session),
        "session_total_pnl": round(sum(t.get("pnl", 0) or 0 for t in session), 2),
        "session_win_rate": (round(len([t for t in session if (t.get("pnl", 0) or 0) > 0]) / len(session) * 100, 1)
                             if session else None),
    }

@api_router.get("/trades/stats")
async def get_trade_stats():
    """Get trading statistics (total_* = all-time; session_* = today ET)."""
    trades = await db.trades.find({"status": "closed", **KPI_SIGNAL_FILTER}, {"_id": 0}).to_list(1000)
    session = _session_trade_stats(trades)
    if not trades:
        return {
            "total_trades": 0,
            "winning_trades": 0,
            "losing_trades": 0,
            "win_rate": None,
            "total_pnl": None,
            "avg_win": None,
            "avg_loss": None,
            "note": "n/a — no reviewed closed trades",
            **session,
        }
    total = len(trades)
    winners = [t for t in trades if t.get("pnl", 0) > 0]
    losers = [t for t in trades if t.get("pnl", 0) < 0]
    total_pnl = sum(t.get("pnl", 0) for t in trades)
    return {
        "total_trades": total,
        "winning_trades": len(winners),
        "losing_trades": len(losers),
        "win_rate": round(len(winners) / total * 100, 1) if total > 0 else 0,
        "total_pnl": round(total_pnl, 2),
        "avg_win": round(sum(t["pnl"] for t in winners) / len(winners), 2) if winners else 0,
        "avg_loss": round(sum(t["pnl"] for t in losers) / len(losers), 2) if losers else 0,
        **session,
    }

# Checklist Routes — per-user: every route requires auth (same resolver as /api/auth/me)
# and every query/write is scoped by user_id. Legacy global docs (no user_id) are never exposed.
DEFAULT_CHECKLIST = [
    {"text": "Check pre-market futures direction", "category": "premarket", "order": 1},
    {"text": "Review overnight news/earnings", "category": "premarket", "order": 2},
    {"text": "Mark key support/resistance levels", "category": "premarket", "order": 3},
    {"text": "Set daily max loss limit ($40)", "category": "premarket", "order": 4},
    {"text": "Price above VWAP for longs", "category": "rules", "order": 5},
    {"text": "9 EMA crosses 21 EMA", "category": "rules", "order": 6},
    {"text": "RSI confirms (>50 long, <50 short)", "category": "rules", "order": 7},
    {"text": "Max 2-3 trades per session", "category": "rules", "order": 8},
    {"text": "Stop if 2 consecutive losses", "category": "rules", "order": 9},
    {"text": "Journal all trades with notes", "category": "postmarket", "order": 10},
    {"text": "Review wins and losses", "category": "postmarket", "order": 11},
]
_CHECKLIST_PROJECTION = {"_id": 0, "user_id": 0}
_LEGACY_CHECKLIST = {"user_id": {"$exists": False}}


async def _checklist_user(request: Request) -> Dict[str, Any]:
    """Auth dependency for checklist routes (401 when unauthenticated)."""
    return await auth_module.get_current_user(request, db)


@api_router.get("/checklist")
async def get_checklist(user: Dict[str, Any] = Depends(_checklist_user)):
    """Get the current user's checklist items (seeded from defaults on first use)"""
    uid = user["user_id"]
    items = await db.checklist.find({"user_id": uid}, _CHECKLIST_PROJECTION).to_list(100)
    if not items:
        await db.checklist.insert_many(
            [{**ChecklistItem(**d).model_dump(), "user_id": uid} for d in DEFAULT_CHECKLIST])
        items = await db.checklist.find({"user_id": uid}, _CHECKLIST_PROJECTION).to_list(100)
    return items

@api_router.post("/checklist", response_model=ChecklistItem)
async def add_checklist_item(item: ChecklistItemCreate, user: Dict[str, Any] = Depends(_checklist_user)):
    """Add checklist item"""
    checklist_item = ChecklistItem(**item.model_dump())
    doc = {**checklist_item.model_dump(), "user_id": user["user_id"]}
    await db.checklist.insert_one(doc)
    return checklist_item

@api_router.patch("/checklist/{item_id}")
async def toggle_checklist(item_id: str, completed: bool, user: Dict[str, Any] = Depends(_checklist_user)):
    """Toggle checklist item completion"""
    result = await db.checklist.update_one(
        {"id": item_id, "user_id": user["user_id"]},
        {"$set": {"completed": completed}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Item not found")
    return {"message": "Updated"}

@api_router.delete("/checklist/{item_id}")
async def delete_checklist_item(item_id: str, user: Dict[str, Any] = Depends(_checklist_user)):
    """Delete checklist item"""
    result = await db.checklist.delete_one({"id": item_id, "user_id": user["user_id"]})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Item not found")
    return {"message": "Deleted"}

@api_router.post("/checklist/reset")
async def reset_checklist(user: Dict[str, Any] = Depends(_checklist_user)):
    """Reset the current user's checklist items to uncompleted"""
    await db.checklist.update_many({"user_id": user["user_id"]}, {"$set": {"completed": False}})
    return {"message": "Reset complete"}

# Alerts Routes
@api_router.get("/alerts", response_model=List[Alert])
async def get_alerts():
    """Get all alerts"""
    alerts = await db.alerts.find({}, {"_id": 0}).to_list(100)
    for alert in alerts:
        if isinstance(alert.get('created_at'), str):
            alert['created_at'] = datetime.fromisoformat(alert['created_at'])
    return alerts

@api_router.post("/alerts", response_model=Alert)
async def create_alert(alert: AlertCreate):
    """Create a new alert"""
    alert_obj = Alert(**alert.model_dump())
    doc = alert_obj.model_dump()
    doc['created_at'] = doc['created_at'].isoformat()
    await db.alerts.insert_one(doc)
    return alert_obj

@api_router.delete("/alerts/{alert_id}")
async def delete_alert(alert_id: str):
    """Delete an alert"""
    result = await db.alerts.delete_one({"id": alert_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"message": "Deleted"}

# Position Sizing Calculator
@api_router.post("/calculator/position-size", response_model=PositionSizeResponse)
async def calculate_position_size(request: PositionSizeRequest):
    """Calculate optimal position size based on risk parameters"""
    entry = request.entry_price
    stop = request.stop_loss
    risk = request.risk_amount
    
    # Calculate risk per share (distance to stop loss)
    risk_per_share = abs(entry - stop)
    
    if risk_per_share == 0:
        raise HTTPException(status_code=400, detail="Stop loss cannot equal entry price")
    
    # Calculate position size (shares you can buy within risk tolerance)
    position_size = int(risk / risk_per_share)
    
    if position_size < 1:
        position_size = 1
    
    # Total position value
    total_value = position_size * entry
    
    # Calculate targets (1:1 and 1:2 risk-reward)
    is_long = entry > stop
    if is_long:
        target_1r = entry + risk_per_share
        target_2r = entry + (risk_per_share * 2)
    else:
        target_1r = entry - risk_per_share
        target_2r = entry - (risk_per_share * 2)
    
    # Calculate potential profits
    max_loss = position_size * risk_per_share
    potential_profit_1r = position_size * risk_per_share
    potential_profit_2r = position_size * risk_per_share * 2
    
    return PositionSizeResponse(
        entry_price=entry,
        stop_loss=stop,
        risk_amount=risk,
        risk_per_share=round(risk_per_share, 4),
        position_size=position_size,
        total_position_value=round(total_value, 2),
        target_1r=round(target_1r, 4),
        target_2r=round(target_2r, 4),
        max_loss=round(max_loss, 2),
        potential_profit_1r=round(potential_profit_1r, 2),
        potential_profit_2r=round(potential_profit_2r, 2)
    )

# MNQ Position Size (futures specific - $2 per point per contract)
@api_router.post("/calculator/mnq-position")
async def calculate_mnq_position(stop_points: int = 15, risk_amount: float = 30.0):
    """Calculate MNQ contracts based on stop loss points and risk"""
    # MNQ = $2 per point per contract
    dollar_per_point = 2.0
    risk_per_contract = stop_points * dollar_per_point
    
    contracts = int(risk_amount / risk_per_contract)
    if contracts < 1:
        contracts = 1
    
    actual_risk = contracts * risk_per_contract
    target_1r_profit = actual_risk
    target_2r_profit = actual_risk * 2
    
    return {
        "stop_points": stop_points,
        "risk_amount": risk_amount,
        "contracts": contracts,
        "actual_risk": round(actual_risk, 2),
        "target_points_1r": stop_points,
        "target_points_2r": stop_points * 2,
        "potential_profit_1r": round(target_1r_profit, 2),
        "potential_profit_2r": round(target_2r_profit, 2),
        "dollar_per_point": dollar_per_point
    }

# AI Analysis Routes
@api_router.post("/ai/analyze")
async def ai_analyze(payload: AIAnalysisRequest, request: Request):
    """Legacy AI analysis — login-required; gated behind COPILOT_ENABLED (404 when off)."""
    if not copilot_enabled():
        raise HTTPException(status_code=404, detail="Not Found")
    await auth_module.get_current_user(request, db)  # 401 when unauthenticated
    if not is_llm_configured():
        raise HTTPException(status_code=500, detail="AI service not configured")

    # Fetch current data for the symbol
    quote = await fetch_stock_quote(payload.symbol)
    indicators = await fetch_technical_indicators(payload.symbol)
    
    # Handle None values safely
    price = quote.get('price', 'N/A') if quote else 'N/A'
    change_pct = quote.get('change_percent', 'N/A') if quote else 'N/A'
    volume = quote.get('volume', 'N/A') if quote else 'N/A'
    ema9 = indicators.get('ema9', 'N/A') if indicators else 'N/A'
    ema21 = indicators.get('ema21', 'N/A') if indicators else 'N/A'
    rsi = indicators.get('rsi', 'N/A') if indicators else 'N/A'
    
    system_message = METHOD_PROMPT

    context_data = f"""
    Symbol: {payload.symbol}
    Current Price: ${price}
    Change: {change_pct}%
    Volume: {volume}
    EMA 9: {ema9}
    EMA 21: {ema21}
    RSI (14): {rsi}
    """
    
    prompts = {
        "general": f"Analyze {payload.symbol} for potential trading opportunity. {context_data}",
        "entry": f"Walk through the five-step stack for {payload.symbol} as an educational review. {context_data}",
        "exit": f"Review the open practice position on {payload.symbol} against the stack, educationally. {context_data}",
        "sentiment": f"What's the market sentiment for {payload.symbol}? {context_data}"
    }

    user_prompt = prompts.get(payload.analysis_type, prompts["general"])
    if payload.context:
        user_prompt += f"\nAdditional context: {payload.context}"

    try:
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"trade-analysis-{payload.symbol}-{uuid.uuid4()}",
            system_message=system_message
        ).with_model("openai", "gpt-4o")

        response = await chat.send_message(UserMessage(text=user_prompt))

        return {
            "symbol": payload.symbol,
            "analysis_type": payload.analysis_type,
            "analysis": with_disclaimer(response),
            "data_used": {
                "quote": quote,
                "indicators": indicators
            }
        }
    except Exception as e:
        logger.error(f"AI analysis error: {e}")
        raise HTTPException(status_code=500, detail="AI analysis failed")

# ============== Signal Engine Routes ==============

# TradingView Webhook Receiver
@api_router.post("/webhook/tradingview")
async def receive_tradingview_webhook(request: Request, background_tasks: BackgroundTasks):
    """Legacy TradingView webhook. Secret required (X-Webhook-Secret header or JSON body `secret`)."""
    raw = await request.body()
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        data = None
    body_secret = data.get("secret") if isinstance(data, dict) else None
    _verify_webhook_secret(request.headers.get("X-Webhook-Secret", ""), body_secret)
    # Founder ruling Dec 22, 2026: TradingView is display-only reference.
    # BUY/SELL/CLOSE alerts never auto-execute/auto-close (Terms \u00a73).
    raise HTTPException(status_code=410, detail="TradingView alert auto-execution disabled: display-only reference, human-read only")
    try:
        payload = TradingViewWebhook(**data) if isinstance(data, dict) else None
    except ValidationError:
        payload = None
    if payload is None:
        raise HTTPException(status_code=422, detail="Invalid webhook payload")
    if signal_engine_state["kill_switch"]:
        return {"status": "blocked", "reason": "Kill switch active"}

    # Check duplicate
    side = "long" if payload.type and payload.type.lower() == "buy" else "short"
    symbol = payload.symbol or "MNQ"
    if tv_ingest_client.temporal_enabled():
        return await _ingest_via_temporal({
            "route": "legacy", "action": "BUY" if side == "long" else "SELL", "symbol": symbol,
            "db_symbol": symbol, "price": payload.price, "interval": "1",
            "source": "TradingView legacy webhook", "note": ""}, payload.time)
    is_dup = await check_duplicate_signal(symbol, side, minutes=3)
    if is_dup:
        return {"status": "duplicate", "reason": "Signal already active"}

    try:
        price = float(payload.price) if payload.price else 0.0
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid price in webhook payload")
    if not price:
        live = get_last_mnq().get("price") or (await refresh_mnq()).get("price") or 0
        if not live:
            raise HTTPException(status_code=422, detail="No price in payload and live feed unavailable")
        price = float(live)

    # Calculate entry/stop/tp
    if side == "long":
        stop = price - 8
        tp1 = price + 10
        tp2 = price + 20
    else:
        stop = price + 8
        tp1 = price - 10
        tp2 = price - 20

    signal_obj = Signal(
        symbol=symbol,
        side=side,
        entry_price=price,
        stop_loss=stop,
        tp1=tp1,
        tp2=tp2,
        confluence_score=2,
        components={"webhook": True},
        trend_direction="bullish" if side == "long" else "bearish",
        source="webhook",
    )
    doc = signal_obj.model_dump()
    doc["created_at"] = doc["created_at"].isoformat()
    await db.signals.insert_one(doc)

    signal_engine_state["total_signals"] += 1
    signal_engine_state["last_signal_time"] = datetime.now(timezone.utc).isoformat()

    # Send to Discord in background
    doc.pop("_id", None)
    background_tasks.add_task(send_discord_signal, doc)

    return {"status": "received", "signal_id": signal_obj.id, "side": side}


# Get all signals
@api_router.get("/signals")
async def get_signals(limit: int = 50, status: Optional[str] = None):
    """Get signal history"""
    query = {}
    if status:
        query["status"] = status
    signals = await db.signals.find(query, {"_id": 0}).sort("created_at", -1).to_list(limit)
    _active_sides = {s.get("side") for s in signals
                     if s.get("status") == "active"}
    _conflicting = {"long", "short"} <= _active_sides
    _now_ts = datetime.now(timezone.utc).timestamp()
    for sig in signals:
        # Actionability is computed, never assumed from status alone:
        # stale (>900s, the Gate 2A bound), missing-time, test, or
        # opposite-side-conflicting actives are display history only.
        try:
            _age = _now_ts - datetime.fromisoformat(
                str(sig.get("created_at")).replace("Z", "+00:00")).timestamp()
        except (ValueError, TypeError):
            _age = None
        sig["signal_age_seconds"] = round(_age, 1) if _age is not None else None
        sig["stale"] = _age is None or _age > 900 or _age < -120
        sig["conflicting"] = bool(_conflicting
                                  and sig.get("status") == "active")
        sig["actionable"] = bool(sig.get("status") == "active"
                                 and not sig["stale"]
                                 and not sig["conflicting"]
                                 and not sig.get("is_test"))
        demo = sig.get("source") in ("demo", "seed", "random") or sig.get("is_demo")
        sig["data_label"] = "DEMO" if demo else "PAPER"  # display-only, never live orders; DEMO rows are KPI-excluded
        sig["data_qualifier"] = notifications.data_qualifier(
            notifications.FEED_SIMULATED if demo else notifications.signal_feed_label(sig))
    return signals


# ============== Signal Punch Pipeline (webhook + engine + tests) ==============

from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
SYMBOL_MAP = {"MNQ1!": "MNQ", "NQ1!": "MNQ", "MNQ": "MNQ", "NQ": "MNQ", "CME_MINI:MNQ1!": "MNQ", "CME_MINI:NQ1!": "MNQ"}


def _verify_webhook_secret(*candidates) -> None:
    """Fail closed: 503 when SIGNAL_WEBHOOK_SECRET is unset; 401 unless the X-Webhook-Secret header
    or JSON body `secret` matches (constant-time). Query-string secrets are ignored."""
    if not SIGNAL_WEBHOOK_SECRET:
        raise HTTPException(status_code=503, detail="Webhook disabled: secret not configured")
    want = SIGNAL_WEBHOOK_SECRET.encode()
    if not any(c and hmac.compare_digest(str(c).encode(), want) for c in candidates):
        raise HTTPException(status_code=401, detail="Invalid webhook secret")


async def _ingest_via_temporal(p: Dict[str, Any], alert_time: Optional[str]):
    """TEMPORAL_ENABLED path: TvIngestWorkflow (idempotent + audited). No local fallback when down."""
    try:
        status, body = await tv_ingest_client.run_ingest(p, alert_time)
    except tv_ingest_client.IngestUnavailable:
        await _log_signal_event(False, 503, "Ingest unavailable: Temporal unreachable", p.get("action", ""), p.get("source", ""))
        return JSONResponse(status_code=503, content={"detail": "ingest unavailable"})
    if status == 200 and body.get("status") in ("created", "received"):
        signal_engine_state["total_signals"] += 1
        signal_engine_state["last_signal_time"] = datetime.now(timezone.utc).isoformat()
    return JSONResponse(status_code=status, content=body)


async def _log_signal_event(ok: bool, status: int, detail: str, action: str = "", source: str = "") -> None:
    await db.signal_events.insert_one({
        "ts": datetime.now(timezone.utc).isoformat(),
        "ok": ok, "status": status, "detail": detail[:300], "action": action, "source": source,
    })


async def _record_hold(source: str, note: str, is_test: bool) -> Dict[str, Any]:
    """HOLD signal: recorded for the feed, never executed. No order, no position, no P&L."""
    await db.signals.insert_one({
        "id": str(uuid.uuid4()), "symbol": "MNQ", "side": "hold", "status": "held",
        "action": "HOLD", "executed": False, "source": source, "interval": "1",
        "note": note, "reason": note or "Waiting for confirmation", "is_test": is_test,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
    return {"ok": True, "action": "HOLD", "executed": False, "status": "held", "data_label": "PAPER",
            "message": "HOLD accepted — no order placed."}


async def _create_punch(side: str, price: float, interval: str = "1", source: str = "webhook",
                        note: str = "", reason: str = "", is_test: bool = False,
                        confidence: Optional[int] = None) -> Dict[str, Any]:
    """Shared punch creator: dedupe, persist, fan out to Discord. Used by webhook, engine, and tests."""
    if side not in ("long", "short"):
        raise HTTPException(status_code=400, detail="HOLD cannot execute an order")
    if await check_duplicate_signal("MNQ", side, minutes=signal_engine_state["cooldown_min"]):
        return {"status": "duplicate", "reason": f"Same-side signal within {signal_engine_state['cooldown_min']}m cooldown"}
    _opposite = "short" if side == "long" else "long"
    if await db.signals.find_one({"symbol": "MNQ", "side": _opposite,
                                  "status": "active"}, {"_id": 1}):
        return {"status": "conflict",
                "reason": f"opposite {_opposite} signal still active — conflicting signals are never actionable; WAIT"}
    stop = price - 8 if side == "long" else price + 8
    tp1 = price + 10 if side == "long" else price - 10
    tp2 = price + 20 if side == "long" else price - 20
    signal_obj = Signal(
        symbol="MNQ", side=side, entry_price=round(price, 2), stop_loss=round(stop, 2),
        tp1=round(tp1, 2), tp2=round(tp2, 2),
        confluence_score=2, components={"webhook": source == "webhook"},
        trend_direction="bullish" if side == "long" else "bearish", source=source,
    )
    doc = signal_obj.model_dump()
    doc["created_at"] = doc["created_at"].isoformat()
    doc["interval"] = interval
    doc["confidence"] = confidence if confidence else 84
    doc["note"] = note
    doc["reason"] = reason or note
    doc["is_test"] = is_test
    await db.signals.insert_one(doc)
    signal_engine_state["total_signals"] += 1
    signal_engine_state["last_signal_time"] = datetime.now(timezone.utc).isoformat()
    doc.pop("_id", None)
    if is_test:
        doc["symbol"] = "MNQ (PAPER TEST)"
    _asyncio.create_task(send_discord_signal(doc))
    return {"status": "created", "signal_id": signal_obj.id, "side": side, "price": price, "is_test": is_test, "data_label": "PAPER"}


def _parse_tv_alert(raw: str, fallback_secret: str) -> dict:
    """Parse a TradingView alert body: strict JSON, else loose text ('BUY MNQ1! 29917.25')."""
    out = {"action": "", "symbol": "MNQ1!", "interval": "1", "price": None,
           "source": "TradingView alert", "note": "", "secret": fallback_secret}
    try:
        p = json.loads(raw)
        out["secret"] = str(p.get("secret", "")) or fallback_secret
        out["action"] = str(p.get("action", p.get("type", ""))).strip().upper()
        out["symbol"] = str(p.get("symbol", "MNQ1!")).upper()
        out["interval"] = str(p.get("interval", "1"))
        out["price"] = p.get("price")
        out["source"] = str(p.get("source", "TradingView alert"))
        out["note"] = str(p.get("note", ""))
    except (json.JSONDecodeError, AttributeError):
        up = raw.upper()
        out["action"] = "BUY" if "BUY" in up else "SELL" if "SELL" in up else "CLOSE" if "CLOSE" in up else "HOLD" if "HOLD" in up else "PRICE" if "PRICE" in up else ""
        for tok in raw.replace(",", " ").split():
            try:
                v = float(tok)
                if v > 1000:
                    out["price"] = v
                    break
            except ValueError:
                continue
        out["note"] = raw[:120]
    return out


async def _resolve_punch_price(price, action: str, source: str) -> float:
    """Coerce alert price to float, falling back to the live MNQ feed."""
    try:
        fp = float(price) if price else 0.0
    except (TypeError, ValueError):
        fp = 0.0
    if not fp:
        fp = get_last_mnq().get("price") or (await refresh_mnq()).get("price") or 0
        if not fp:
            await _log_signal_event(False, 422, "No price and live feed unavailable", action, source)
            raise HTTPException(status_code=422, detail="No price available")
    return float(fp)


def _alert_exec_params(raw: str):
    """Stage 2: execution parameters carried BY the alert itself.

    qty / sl_ticks / tp_ticks are never invented server-side: an alert that
    does not carry all three is recorded as a signal but is NOT auto-executed.
    Returns (params, None) or (None, reason): missing parameters skip the
    trade; values beyond the safety ceilings are REJECTED (finding 2).
    """
    try:
        p = json.loads(raw)
    except (ValueError, AttributeError):
        return None, "missing_execution_parameters"
    if not isinstance(p, dict):
        return None, "missing_execution_parameters"
    try:
        qty = int(p.get("qty") or 0)
        sl_ticks = int(p.get("sl_ticks") or 0)
        tp_ticks = int(p.get("tp_ticks") or 0)
    except (TypeError, ValueError):
        return None, "missing_execution_parameters"
    if qty <= 0 or sl_ticks <= 0 or tp_ticks <= 0:
        return None, "missing_execution_parameters"
    if qty > MAX_ORDER_QTY:
        return None, f"quantity_exceeds_max_{MAX_ORDER_QTY}"
    if sl_ticks > MAX_BRACKET_TICKS or tp_ticks > MAX_BRACKET_TICKS:
        return None, f"bracket_ticks_exceed_max_{MAX_BRACKET_TICKS}"
    return {"qty": qty, "sl_ticks": sl_ticks, "tp_ticks": tp_ticks}, None


async def _maybe_auto_execute(punch: Dict[str, Any], action: str, source: str,
                              raw: str) -> Dict[str, Any]:
    """Stage 2, Part B: connect a validated BUY/SELL punch to the paper engine.

    Gates, in order: automation must be founder-enabled (automation_paused
    False); the alert must carry its own execution parameters; the shared
    safety chain (_validate_order) still runs inside _execute_order. Every
    outcome — executed, skipped, blocked — is returned and logged, never
    silent. The journal entry carries the originating signal's identity.
    """
    await _log_signal_event(False, 410, "Auto-exec disabled: TradingView display-only (founder Dec 22, 2026)", action, source)
    return {"status": "disabled", "reason": "tradingview_display_only"}
    if _operator_state["automation_paused"]:
        await _log_signal_event(True, 200, "Auto-exec skipped: automation OFF (not founder-enabled)", action, source)
        return {"status": "skipped", "reason": "automation_off"}
    if not _operator_state.get("persistence_ok", True):
        await _log_signal_event(False, 503, "Auto-exec blocked: state persistence unavailable (fail-closed)", action, source)
        return {"status": "blocked", "reason": "state_persistence_unavailable"}
    params, reject = _alert_exec_params(raw)
    if params is None:
        status = "skipped" if reject == "missing_execution_parameters" else "rejected"
        await _log_signal_event(False, 200, f"Auto-exec {status}: {reject}", action, source)
        return {"status": status, "reason": reject}
    order = OperatorOrder(action=action, symbol="MNQ", qty=params["qty"],
                          order_type="MARKET", sl_ticks=params["sl_ticks"],
                          tp_ticks=params["tp_ticks"])
    try:
        res = await _execute_order(order, origin="AUTO",
                                   source_alert={"signal_id": punch.get("signal_id"),
                                                 "action": action, "source": source})
    except HTTPException as e:
        await _log_signal_event(False, e.status_code, f"Auto-exec blocked: {e.detail}", action, source)
        return {"status": "blocked", "reason": e.detail}
    if res.get("journal_ok") is False:
        # Finding 3: never report a clean success when the journal failed.
        await _log_signal_event(False, 500, "Auto-exec DEGRADED: journal write failed — automation halted until reconciled", action, source)
        return {"status": "executed_journal_failed", "order_id": res["order"]["id"],
                "fill_price": res["order"]["fill_price"]}
    await _log_signal_event(True, 200, f"Auto-exec: {action} x{params['qty']} filled @ {res['order']['fill_price']}", action, source)
    return {"status": "executed", "order_id": res["order"]["id"],
            "fill_price": res["order"]["fill_price"]}


async def _maybe_auto_close(source: str) -> Dict[str, Any]:
    """Stage 2, Part B (finding F5): wire alert CLOSE to the POSITION, deliberately.

    Alert-side CLOSE also expires active signals (existing behavior, kept);
    this is the separate, explicit position-side act.
    """
    return {"status": "disabled", "reason": "tradingview_display_only"}
    if _operator_state["automation_paused"]:
        return {"status": "skipped", "reason": "automation_off"}
    if not _operator_state.get("persistence_ok", True):
        return {"status": "blocked", "reason": "state_persistence_unavailable"}
    pos = _operator_state["position"]
    if not pos.get("side"):
        return {"status": "skipped", "reason": "no_open_position"}
    order = OperatorOrder(
        action="CLOSE_LONG" if pos["side"] == "LONG" else "CLOSE_SHORT",
        symbol="MNQ", qty=pos["qty"], order_type="MARKET")
    try:
        res = await _execute_order(order, origin="AUTO",
                                   source_alert={"action": "CLOSE", "source": source})
    except HTTPException as e:
        await _log_signal_event(False, e.status_code, f"Auto-close blocked: {e.detail}", "CLOSE", source)
        return {"status": "blocked", "reason": e.detail}
    await _log_signal_event(True, 200, f"Auto-close: position closed @ {res['order']['fill_price']}", "CLOSE", source)
    return {"status": "executed", "order_id": res["order"]["id"],
            "fill_price": res["order"]["fill_price"]}


@api_router.post("/signals/tradingview", tags=["signals"])
async def signals_tradingview(request: Request):
    """Primary TradingView inbound, including the PR #15 Vercel-forwarded contract.

    PR #15's Vercel receiver validates SIGNAL_WEBHOOK_SECRET, then POSTs JSON here
    with Content-Type application/json and the Emergent secret in the body `secret`
    field (other alert fields passed through verbatim; no auth header is forwarded).
    This handler also accepts `X-Webhook-Secret` / `x-webhook-secret` for direct
    posts. Query-string secrets are ignored. Responses are JSON; 503 if the secret
    is unset, 401 if it does not match. Extra unknown fields are ignored.
    """
    raw = (await request.body()).decode("utf-8", errors="ignore").strip()
    # Secret: X-Webhook-Secret header (plain-text alerts) or JSON body `secret`. Query string is ignored.
    a = _parse_tv_alert(raw, "")
    action, symbol, interval, source, note = a["action"], a["symbol"], a["interval"], a["source"], a["note"]
    try:
        _verify_webhook_secret(request.headers.get("X-Webhook-Secret", ""), a["secret"])
    except HTTPException as e:
        await _log_signal_event(False, e.status_code, "Bad or missing secret" if e.status_code == 401 else e.detail, action, source)
        raise
    if action == "PRICE":
        # Lawful-feed ruling (Dec 20, 2026): TradingView Terms §3 license
        # charts/alerts/webhooks for display only; non-display use
        # (automated trading, price referencing, machine-driven
        # processes) is prohibited even paper, even with the founder's
        # own CME subscription. PRICE never touches the tape, bars, or
        # the exit engine. Real-time tape requires a licensed API feed
        # (Massive scaffold: backend/massive_feed.py, env-gated OFF).
        await _log_signal_event(False, 410, "PRICE tape ingestion disabled: TradingView data is display-only (Terms \u00a73); use a licensed feed", action, source)
        raise HTTPException(status_code=410, detail="PRICE tape ingestion disabled: TradingView data is display-only (Terms \u00a73); use a licensed feed")
    if action in ("BUY", "SELL", "CLOSE"):
        await _log_signal_event(False, 410, "TradingView BUY/SELL/CLOSE auto-execution disabled: display-only reference, human-read only (founder Dec 22, 2026)", action, source)
        raise HTTPException(status_code=410, detail="TradingView alert auto-execution disabled: display-only reference, human-read only")
    # Dec 28, 2026 audit: a HOLD/unknown action carrying a canonical
    # `pipeline` event must not route around the #119 410 above into
    # bridge execution. TradingView execution, when founder-armed,
    # lives only on the authenticated /api/paper-bridge/tv-paper
    # route (#150/#178); this legacy route stays display-only.
    try:
        _raw_obj = json.loads(raw)
    except ValueError:
        _raw_obj = None
    if isinstance(_raw_obj, dict) and isinstance(
            _raw_obj.get("pipeline"), dict):
        await _log_signal_event(False, 410, "TradingView pipeline auto-execution disabled on legacy route: display-only reference, human-read only (founder Dec 22, 2026; audit Dec 28)", action, source)
        raise HTTPException(status_code=410, detail="TradingView alert auto-execution disabled: display-only reference, human-read only")
    # Phase 2 pipeline ingest (Nov 28, 2026; env-flagged, default OFF —
    # with the flag off, or when the payload carries no canonical
    # `pipeline` event, this route behaves exactly as before). A
    # canonical alert template carries the pipeline event verbatim
    # under `pipeline`; when the flag is on, that event is the handler:
    # it flows through the SignalPipeline (receipt stamped by the
    # server clock — never the payload) and, if recorded, into the
    # paper bridge's Analyst-gated execute path, whose own gates
    # (qualification, kill switch, automation-paused default) govern
    # everything downstream.
    if _pipeline_ingest.ingest_enabled():
        try:
            _payload = json.loads(raw)
        except ValueError:
            _payload = None
        if isinstance(_payload, dict) and isinstance(
                _payload.get("pipeline"), dict):
            _ing = await _asyncio.to_thread(
                _pipeline_ingest.ingest_pipeline_event,
                _payload["pipeline"], _paper_bridge_api.get_bridge())
            await _log_signal_event(
                _ing.get("status") not in ("INVALID",),
                200, f"pipeline ingest: {_ing.get('status')}",
                str(_payload["pipeline"].get("event_kind", "")), source)
            return {"ok": True, "route": "pipeline", "ingest": _ing}
    try:
        alert_time = json.loads(raw).get("time") or None
    except (ValueError, AttributeError):
        alert_time = None
    if isinstance(alert_time, (int, float)) and not isinstance(
            alert_time, bool):
        # A numeric alert time is an epoch; normalize it to the ISO
        # form the paper bridge's timestamp handling reads.
        alert_time = datetime.fromtimestamp(
            float(alert_time), tz=timezone.utc).isoformat()
    tv_p = {"route": "primary", "action": action, "symbol": symbol, "interval": interval, "price": a["price"],
            "source": source, "note": note, "cooldown_min": signal_engine_state["cooldown_min"]}
    if action not in ("BUY", "SELL", "CLOSE", "HOLD"):
        await _log_signal_event(False, 400, f"Unknown action: {action or raw[:60]}", action, source)
        raise HTTPException(status_code=400, detail="action must be BUY, SELL, HOLD, or CLOSE (PRICE tape ingestion disabled)")
    if symbol not in SYMBOL_MAP:
        await _log_signal_event(False, 400, f"Unsupported symbol: {symbol}", action, source)
        raise HTTPException(status_code=400, detail=f"Unsupported symbol {symbol} — use MNQ1! or NQ1!")
    if action == "HOLD":
        if tv_ingest_client.temporal_enabled():
            return await _ingest_via_temporal(tv_p, alert_time)
        result = await _record_hold(source, note or "HOLD — waiting for confirmation", False)
        await _log_signal_event(True, 200, "HOLD accepted — no trade placed.", action, source)
        return result
    if signal_engine_state["kill_switch"]:
        await _log_signal_event(False, 200, "Blocked: kill switch active", action, source)
        return {"status": "blocked", "reason": "Kill switch active"}
    if tv_ingest_client.temporal_enabled():
        return await _ingest_via_temporal(tv_p, alert_time)

    if action == "CLOSE":
        r = await db.signals.update_many({"status": "active"}, {"$set": {"status": "expired"}})
        await _log_signal_event(True, 200, f"CLOSE: expired {r.modified_count} active", action, source)
        auto_close = await _maybe_auto_close(source)
        return {"status": "closed", "expired": r.modified_count, "auto_close": auto_close}

    fp = await _resolve_punch_price(a["price"], action, source)
    side = "long" if action == "BUY" else "short"
    result = await _create_punch(side, fp, interval, "webhook", note, f"{source} · {symbol} {interval}m", False)
    await _log_signal_event(result["status"] == "created", 200, f"{result['status']}: {action} @ {fp}", action, source)
    if result["status"] == "created":
        result["auto_execution"] = await _maybe_auto_execute(result, action, source, raw)
    return result


class TestPunchBody(BaseModel):
    side: str = "long"


@api_router.post("/signals/test-punch", tags=["signals"], dependencies=[Depends(require_write_key)])
async def signals_test_punch(body: TestPunchBody):
    """Inject a PAPER test punch through the same pipeline (dashboard + Discord)."""
    s = body.side.strip().lower()
    if s in ("hold", "wait"):
        result = await _record_hold("test", "PAPER / SYSTEM TEST — HOLD", True)
        await _log_signal_event(True, 200, "HOLD accepted — no trade placed.", "HOLD", "test-button")
        return result
    side = "long" if s in ("long", "buy") else "short"
    price = get_last_mnq().get("price") or (await refresh_mnq()).get("price")
    if not price:
        raise HTTPException(status_code=422, detail="Live feed unavailable")
    result = await _create_punch(side, float(price), "1", "test", "PAPER / SYSTEM TEST", "Manual pipeline test", True)
    await _log_signal_event(result["status"] == "created", 200, f"test punch {side}: {result['status']}", side.upper(), "test-button")
    return result


@api_router.get("/signals/receiver-status", tags=["signals"])
async def signals_receiver_status(request: Request) -> Dict[str, Any]:
    """Everything the Signals tab needs to explain itself: receiver, engine, session, cooldown."""
    base = str(request.base_url).rstrip("/")
    if base.startswith("http://") and "localhost" not in base:
        base = "https://" + base[len("http://"):]
    last_in = await db.signal_events.find_one({}, {"_id": 0}, sort=[("ts", -1)])
    last_ok = await db.signal_events.find_one({"ok": True}, {"_id": 0}, sort=[("ts", -1)])
    last_fail = await db.signal_events.find_one({"ok": False}, {"_id": 0}, sort=[("ts", -1)])
    live_cutoff = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat()
    cd = signal_engine_state["cooldown_min"]
    cd_cut = (datetime.now(timezone.utc) - timedelta(minutes=cd)).isoformat()
    recent = await db.signals.find_one({"created_at": {"$gt": cd_cut}}, {"_id": 0, "created_at": 1})
    cooldown_remaining = 0
    if recent:
        elapsed = (datetime.now(timezone.utc) - datetime.fromisoformat(recent["created_at"])).total_seconds()
        cooldown_remaining = max(0, int(cd * 60 - elapsed))
    now_et = datetime.now(ET)
    # Globex mode means Globex HOURS, never "always open": Sat, the
    # Fri 17:00-Sun 18:00 close and the daily halt are CLOSED even
    # with the toggle on (live defect Dec 26: SESSION OPEN on Sat).
    # Filter off likewise cannot open a closed market.
    session_open = (market_calendar.cme_globex_open(now_et)
                    if (signal_engine_state["globex"]
                        or not signal_engine_state["session_filter"])
                    else market_calendar.ny_rth_open(now_et))
    alert_template = json.dumps({
        "secret": "<paste your SIGNAL_WEBHOOK_SECRET>" if SIGNAL_WEBHOOK_SECRET else "<set SIGNAL_WEBHOOK_SECRET>",
        "action": "{{strategy.order.action}}", "symbol": "MNQ1!", "interval": "{{interval}}",
        "price": "{{close}}", "time": "{{timenow}}", "source": "MNQ Scalp Punch v1",
    }, indent=2)
    return {
        "webhook_url": f"{base}/api/signals/tradingview",
        "secret_configured": bool(SIGNAL_WEBHOOK_SECRET),
        "secret_masked": "********" if SIGNAL_WEBHOOK_SECRET else "",
        "alert_template": alert_template,
        "receiver_live": bool(last_in and last_in["ts"] > live_cutoff),
        "last_inbound": last_in,
        "last_success": last_ok,
        "last_failure": last_fail,
        "never_received": last_in is None,
        "engine": {
            "kill_switch": signal_engine_state["kill_switch"],
            "last_eval": signal_engine_state.get("last_eval"),
            "cooldown_min": cd,
            "cooldown_remaining_sec": cooldown_remaining,
            "session_filter": signal_engine_state["session_filter"],
            "globex": signal_engine_state["globex"],
            "aggressive": signal_engine_state.get("aggressive", False),
            "session_open": session_open,
            "now_et": now_et.strftime("%H:%M ET"),
        },
        "discord_configured": notifications.discord_webhook_configured(DISCORD_WEBHOOK_URL),
    }


class SessionFilterBody(BaseModel):
    session_filter: Optional[bool] = None
    globex: Optional[bool] = None
    aggressive: Optional[bool] = None


@api_router.post("/signals/session-filter", tags=["signals"])
async def signals_session_filter(body: SessionFilterBody, request: Request):
    actor = await auth_module.get_current_user(request, db)
    if actor.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    if body.session_filter is not None:
        signal_engine_state["session_filter"] = body.session_filter
    if body.globex is not None:
        signal_engine_state["globex"] = body.globex
    if body.aggressive is not None:
        signal_engine_state["aggressive"] = body.aggressive
    await db.settings.update_one(
        {"_id": "signal_engine"},
        {"$set": {"session_filter": signal_engine_state["session_filter"], "globex": signal_engine_state["globex"],
                  "aggressive": signal_engine_state.get("aggressive", False)}},
        upsert=True,
    )
    return {"session_filter": signal_engine_state["session_filter"], "globex": signal_engine_state["globex"],
            "aggressive": signal_engine_state.get("aggressive", False)}


@api_router.get("/signals/events", tags=["signals"])
async def signals_events(limit: int = 30):
    """Inbound webhook / pipeline event log."""
    return await db.signal_events.find({}, {"_id": 0}).sort("ts", -1).to_list(min(limit, 100))


@api_router.get("/signals/recent-results", tags=["public"])
async def recent_signal_results(limit: int = 10) -> Dict[str, Any]:
    """Last N resolved signals (win/loss) — public proof strip for the landing page."""
    limit = max(1, min(limit, 20))
    docs = await db.signals.find(
        {"outcome": {"$in": ["win", "loss"]}, **KPI_SIGNAL_FILTER},
        {"_id": 0, "side": 1, "outcome": 1, "pnl_points": 1, "status": 1, "created_at": 1},
    ).sort("created_at", -1).to_list(limit)
    wins = sum(1 for d in docs if d.get("outcome") == "win")
    net = round(sum(d.get("pnl_points") or 0 for d in docs), 1)
    return {
        "results": docs,
        "wins": wins,
        "losses": len(docs) - wins,
        "win_rate": round(wins / len(docs) * 100, 1) if docs else None,
        "net_points": net if docs else None,
    }


@api_router.get("/my/referral", tags=["public"])
async def my_referral(request: Request) -> Dict[str, Any]:
    """Referral code + stats for the logged-in user (creates subscriber record if missing)."""
    user = await auth_module.get_current_user(request, db)
    email = user["email"]
    sub = await db.subscribers.find_one({"email": email}, {"_id": 0})
    if not sub:
        ref_code = hashlib.sha256(email.encode()).hexdigest()[:8].upper()
        sub = {
            "id": str(uuid.uuid4()),
            "email": email,
            "name": user.get("name", ""),
            "tier": user.get("tier", "free"),
            "status": "active",
            "stripe_session_id": None,
            "referral_code": ref_code,
            "referred_by": None,
            "referral_count": 0,
            "referral_credits": 0,
            "welcome_step": 0,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        await db.subscribers.insert_one(dict(sub))
    elif not sub.get("referral_code"):
        ref_code = hashlib.sha256(email.encode()).hexdigest()[:8].upper()
        await db.subscribers.update_one({"email": email}, {"$set": {"referral_code": ref_code}})
        sub["referral_code"] = ref_code
    return {
        "referral_code": sub["referral_code"],
        "referral_count": sub.get("referral_count", 0),
        "referral_credits": sub.get("referral_credits", 0),
    }


# ============== AI Copilot — GPT-5.4 via Emergent universal key ==============

from emergentintegrations.llm.chat import TextDelta, StreamDone
from fastapi.responses import StreamingResponse




async def _grok_stream(model: str, system: str, msg: str, session_id: str):
    from openai import AsyncOpenAI
    xai = AsyncOpenAI(api_key=os.environ["XAI_API_KEY"], base_url="https://api.x.ai/v1", timeout=120.0)
    stream = await xai.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": msg}],
        stream=True, temperature=0.3, stream_options={"include_usage": True},
    )
    usage = None
    async for chunk in stream:
        raw_usage = getattr(chunk, "usage", None)
        if raw_usage is not None:
            usage = {
                k: getattr(raw_usage, k)
                for k in ("prompt_tokens", "completion_tokens", "total_tokens")
                if getattr(raw_usage, k, None) is not None
            } or None
        delta = chunk.choices[0].delta.content if chunk.choices else None
        if delta:
            yield delta
    if usage:
        yield UsageChunk(usage=usage)


async def _gpt_stream(model: str, system: str, msg: str, session_id: str):
    chat = LlmChat(
        api_key=os.environ.get("EMERGENT_LLM_KEY", ""), session_id=session_id, system_message=system,
    ).with_model("openai", model)
    async for ev in chat.stream_message(UserMessage(text=msg)):
        if isinstance(ev, TextDelta):
            yield ev.content
        elif isinstance(ev, StreamDone):
            if ev.usage:
                yield UsageChunk(usage=ev.usage)
            break


# Single shared dispatch: both providers behind the copilot Provider signature.
_copilot_stream = build_provider_dispatch({"gpt": _gpt_stream, "grok": _grok_stream})


async def _copilot_context() -> str:
    tick = get_last_mnq() or {}
    st = _operator_state
    pos = st.get("position") or {}
    active = await db.signals.find_one({"status": "active"}, {"_id": 0})
    recent = await db.signals.find(
        {"outcome": {"$in": ["win", "loss"]}}, {"_id": 0, "side": 1, "outcome": 1, "pnl_points": 1}
    ).sort("created_at", -1).to_list(5)
    lines = [
        "DATA MODE: PAPER/SIM/TEST (not live, not performance proof)",
        f"MNQ last price: {tick.get('price')} (change {tick.get('change')}, {tick.get('change_percent')}%)",
        f"Session high/low: {tick.get('day_high')} / {tick.get('day_low')}",
        f"Open position: {pos.get('side') or 'FLAT'} qty={pos.get('qty', 0)} avg_entry={pos.get('avg_entry', 0)}",
        f"Daily P&L: ${st.get('daily_pnl', 0)} | trades today: {st.get('daily_trades', 0)}/{st.get('max_daily_trades', 20)} | loss limit: ${st.get('max_daily_loss', -600)}",
        f"Kill switch: {st.get('kill_switch', False)}",
    ]
    if active:
        lines.append(
            f"ACTIVE SIGNAL: {active.get('side', '').upper()} entry {active.get('entry_price')} stop {active.get('stop_loss')} tp1 {active.get('tp1')} tp2 {active.get('tp2')} confluence {active.get('confluence_score')}"
        )
    else:
        lines.append("ACTIVE SIGNAL: none")
    if recent:
        lines.append("Last resolved: " + ", ".join(f"{r['side']} {r['outcome']} {r.get('pnl_points', 0)}pts" for r in recent))
    return "\n".join(lines)


api_router.include_router(build_copilot_router(db, auth_module.get_current_user, _copilot_context, _copilot_stream, logger))


# Update signal outcome
@api_router.patch("/signals/{signal_id}", dependencies=[Depends(require_write_key)])
async def update_signal(signal_id: str, status: str, pnl_points: Optional[float] = None):
    """Update signal status (hit_tp1, hit_tp2, stopped, expired)"""
    update_data = {"status": status}
    if pnl_points is not None:
        update_data["pnl_points"] = pnl_points
    if status == "stopped":
        update_data["outcome"] = "loss"
    elif status in ("hit_tp1", "hit_tp2"):
        update_data["outcome"] = "win"

    result = await db.signals.update_one({"id": signal_id}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Signal not found")
    return {"message": "Updated"}


# Signal Engine Stats
@api_router.get("/signals/stats")
async def get_signal_stats():
    """Get signal performance metrics (demo/test rows excluded)."""
    all_signals = await db.signals.find(KPI_SIGNAL_FILTER, {"_id": 0, "outcome": 1, "status": 1, "pnl_points": 1, "created_at": 1}).to_list(1000)
    closed = [s for s in all_signals if s.get("outcome") in ("win", "loss")]
    wins = [s for s in closed if s.get("outcome") == "win"]
    losses = [s for s in closed if s.get("outcome") == "loss"]
    active = [s for s in all_signals if s.get("status") == "active"]

    total_pnl = sum(s.get("pnl_points", 0) for s in closed if s.get("pnl_points"))
    avg_rr = 0
    if losses:
        avg_win_pts = sum(s.get("pnl_points", 0) for s in wins) / len(wins) if wins else 0
        avg_loss_pts = abs(sum(s.get("pnl_points", 0) for s in losses) / len(losses)) if losses else 1
        avg_rr = round(avg_win_pts / avg_loss_pts, 2) if avg_loss_pts > 0 else 0

    # Signal frequency (signals per day over last 7 days)
    seven_days_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    recent = [s for s in all_signals if s.get("created_at", "") >= seven_days_ago]
    freq = round(len(recent) / 7, 1) if recent else 0

    return {
        "total_signals": len(all_signals),
        "active_signals": len(active),
        "closed_signals": len(closed),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / len(closed) * 100, 1) if closed else None,
        "total_pnl_points": round(total_pnl, 1) if closed else None,
        "avg_rr": avg_rr if closed else None,
        "signal_frequency_per_day": freq,
        "missed_signals": signal_engine_state["errors"],
    }


# Kill Switch
@api_router.post("/signals/kill-switch", dependencies=[Depends(require_write_key)])
async def toggle_kill_switch(request: KillSwitchRequest):
    """Enable/disable the kill switch"""
    signal_engine_state["kill_switch"] = request.enabled
    action = "ENABLED" if request.enabled else "DISABLED"
    logger.warning(f"Kill switch {action}: {request.reason or 'No reason'}")

    # Log to db
    await db.system_logs.insert_one({
        "event": "kill_switch",
        "action": action,
        "reason": request.reason,
        "timestamp": datetime.now(timezone.utc).isoformat()
    })

    return {"kill_switch": request.enabled, "message": f"Kill switch {action}"}


@api_router.get("/signals/kill-switch")
async def get_kill_switch():
    """Get kill switch status"""
    return {"kill_switch": signal_engine_state["kill_switch"]}


# System Health
@api_router.get("/signals/health")
async def get_system_health():
    """Get system health metrics"""
    # In-memory counter resets on every restart/redeploy; the persisted signals collection is the source of truth.
    since_restart = signal_engine_state["total_signals"]
    total = await db.signals.count_documents({})
    errors = signal_engine_state["errors"]
    error_rate = round(errors / since_restart * 100, 1) if since_restart > 0 else 0

    # Check auto kill-switch threshold (>5% error rate)
    auto_kill = error_rate > 5 and since_restart > 10

    discord_configured = notifications.discord_webhook_configured(DISCORD_WEBHOOK_URL)

    return {
        "status": "degraded" if signal_engine_state["kill_switch"] else ("warning" if error_rate > 3 else "healthy"),
        "kill_switch": signal_engine_state["kill_switch"],
        "auto_kill_triggered": auto_kill,
        "uptime_since": signal_engine_state["started_at"],
        "total_signals_processed": total,
        "signals_processed_since_restart": since_restart,
        "errors": errors,
        "error_rate_pct": error_rate,
        "last_signal_time": signal_engine_state["last_signal_time"],
        "discord_configured": discord_configured,
    }


# Test Signal Generator
@api_router.post("/signals/test")
async def generate_test_signal():
    """Removed: generated random signals (CFTC 4.41). Use /signals/test-punch (PAPER, KPI-excluded)."""
    raise HTTPException(status_code=410, detail="Random test signals removed")


# Pine Script Reference
_PINE_SCRIPT_V3 = '''//@version=5
strategy("MNQ Scalp Stacks v3", overlay=true,
     initial_capital=10000, pyramiding=0,
     commission_type=strategy.commission.percent, commission_value=0.01)

// ==================== CORE INDICATORS ====================

// EMA 21 Spine — The backbone of structure
emaLen = input.int(21, "EMA 21 Spine Length")
ema21 = ta.ema(close, emaLen)

// VWAP — Institutional level
vwapVal = ta.vwap(hlc3)

// ==================== RESISTANCE ZONE: 27,972 ====================
resistanceLevel = input.float(27972, "Resistance Level", step=1)
resistanceBuffer = input.float(5, "Resistance Suppression Zone (pts)", step=1)
inResistanceZone = math.abs(close - resistanceLevel) <= resistanceBuffer

// ==================== SIGNAL LOGIC ====================

// BUY Punch: Price crosses above BOTH EMA 21 and VWAP
buyPunchRaw = ta.crossover(close, ema21) and close > vwapVal
// SELL Punch: Price crosses below BOTH EMA 21 and VWAP
sellPunchRaw = ta.crossunder(close, ema21) and close < vwapVal

// Wave Validation: Suppress longs in resistance zone
buyPunch = buyPunchRaw and not inResistanceZone
sellPunch = sellPunchRaw

// ==================== ENTRIES & EXITS ====================

// Dynamic SL/TP based on recent swing
atrLen = input.int(14, "ATR Length for SL/TP")
atrVal = ta.atr(atrLen)
slMultiplier = input.float(1.5, "SL ATR Multiplier", step=0.1)
tpMultiplier = input.float(2.5, "TP ATR Multiplier", step=0.1)

if buyPunch
    strategy.entry("BUY", strategy.long)
    strategy.exit("BUY-exit", from_entry="BUY",
         stop=close - atrVal * slMultiplier,
         limit=close + atrVal * tpMultiplier)

if sellPunch
    strategy.entry("SELL", strategy.short)
    strategy.exit("SELL-exit", from_entry="SELL",
         stop=close + atrVal * slMultiplier,
         limit=close - atrVal * tpMultiplier)

// ==================== PLOTTING ====================

// EMA 21 Spine (white, thick — the backbone)
plot(ema21, "EMA 21 Spine", color=color.white, linewidth=3)

// VWAP (blue — institutional)
plot(vwapVal, "VWAP", color=color.blue, linewidth=2)

// Resistance Zone (27,972)
resistHigh = plot(resistanceLevel + resistanceBuffer, "Resist High", color=color.new(color.red, 80))
resistLow = plot(resistanceLevel - resistanceBuffer, "Resist Low", color=color.new(color.red, 80))
fill(resistHigh, resistLow, color=inResistanceZone ? color.new(color.red, 80) : color.new(color.red, 93), title="27972 Zone")

// Punch arrows
plotshape(buyPunch, title="BUY Punch", style=shape.triangleup, location=location.belowbar, color=color.green, size=size.small, text="BUY")
plotshape(sellPunch, title="SELL Punch", style=shape.triangledown, location=location.abovebar, color=color.red, size=size.small, text="SELL")

// Resistance suppression marker
plotshape(buyPunchRaw and inResistanceZone, title="Suppressed Long", style=shape.xcross, location=location.belowbar, color=color.new(color.orange, 30), size=size.tiny, text="BLOCKED")

// Background flash on signal
bgcolor(buyPunch ? color.new(color.green, 93) : sellPunch ? color.new(color.red, 93) : na)

// Psychological levels
plot(math.round(close / 100) * 100, "Level 00", color=color.new(color.gray, 70), style=plot.style_cross)
plot(math.round(close / 100) * 100 + 50, "Level 50", color=color.new(color.gray, 80), style=plot.style_cross)

// ==================== ALERTS (JSON for /api/signals/tradingview) ====================
alertcondition(buyPunch, title="BUY PUNCH", message='{"type":"buy","symbol":"MNQ","price":"{{close}}","time":"{{time}}"}')
alertcondition(sellPunch, title="SELL PUNCH", message='{"type":"sell","symbol":"MNQ","price":"{{close}}","time":"{{time}}"}')
alertcondition(inResistanceZone, title="27972 RESISTANCE", message='{"type":"resistance","symbol":"MNQ","price":"{{close}}","level":"27972"}')
'''


def _build_webhook_instructions(base_url: str) -> str:
    backend = base_url.rstrip('/')
    return f"""
## MNQ Scalp Stacks v3 — TradingView Setup

### Webhook URL (signals only; PRICE tape ingestion disabled — TradingView display-only):
{backend}/api/signals/tradingview
Auth: X-Webhook-Secret header or JSON body `secret` (server env SIGNAL_WEBHOOK_SECRET). Query-string secrets are ignored.
Data label: server env TV_DATA_MODE=delayed|realtime (default delayed). All signals are PAPER.

### Setup Steps:
1. Open TradingView -> MNQ 1-min chart (MNQ ONLY)
2. Pine Editor -> Paste script -> "Add to Chart"
3. Right-click chart -> Add Alert
4. Condition: "MNQ Scalp Stacks v3" -> "BUY PUNCH" or "SELL PUNCH"
5. Enable "Webhook URL" and paste the URL above
6. JSON auto-formatted by alertcondition

### v3 Signal Logic:
- EMA 21 Spine (white line — structure backbone)
- Session VWAP (blue line — institutional level)
- BUY PUNCH: Cross above EMA 21 + above VWAP
- SELL PUNCH: Cross below EMA 21 + below VWAP
- 27,972 Resistance: Longs SUPPRESSED within 5 points
- ATR-based dynamic SL/TP
- Psychological levels (00/50) plotted

### Wave Validation:
- All numeric data validated before signal fires
- Resistance zone blocks fake breakout longs
- JSON format matches /api/signals/tradingview endpoint
"""


@api_router.get("/signals/pinescript")
async def get_pine_script(request: Request):
    """Get the MNQ Scalp Stacks v3 Master Punch Pine Script."""
    # Derive the public base URL from the incoming request (works in any env)
    base = str(request.base_url)
    proto = request.headers.get("x-forwarded-proto")
    if proto == "https" and base.startswith("http://"):
        base = "https://" + base[len("http://"):]
    return {
        "pine_script": _PINE_SCRIPT_V3,
        "webhook_instructions": _build_webhook_instructions(base),
        "webhook_url": "/api/signals/tradingview",
    }

# ============== Backtest Routes ==============

@api_router.get("/backtests")
async def get_backtests():
    """Get all backtest results"""
    results = await db.backtests.find({}, {"_id": 0}).sort("created_at", -1).to_list(20)
    return results

@api_router.post("/backtests")
async def create_backtest(bt: BacktestCreate):
    """Submit a backtest result"""
    win_rate = round(bt.winning_trades / bt.total_trades * 100, 1) if bt.total_trades > 0 else 0
    backtest = BacktestResult(
        **bt.model_dump(),
        win_rate=win_rate,
    )
    doc = backtest.model_dump()
    doc["created_at"] = doc["created_at"].isoformat()
    await db.backtests.insert_one(doc)
    doc.pop("_id", None)
    return doc

@api_router.delete("/backtests/{backtest_id}")
async def delete_backtest(backtest_id: str):
    """Delete a backtest result"""
    result = await db.backtests.delete_one({"id": backtest_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Backtest not found")
    return {"message": "Deleted"}

@api_router.get("/public/backtests")
async def get_public_backtests():
    """Public backtests for /performance: seeded/demo/fabricated rows are
    excluded, never presented as real (Dec 17, 2026). Kept rows remain
    labeled hypothetical backtests, not live results."""
    from performance_honesty import public_backtests
    results = await db.backtests.find({}, {"_id": 0}).sort("created_at", -1).to_list(50)
    kept, _excluded = public_backtests(results)
    return kept[:5]

@api_router.post("/backtests/seed-demo", dependencies=[Depends(require_write_key)])
async def seed_demo_backtest():
    """Removed Dec 17, 2026: this seeded a fabricated 69.9% win-rate
    backtest served on /performance. Seeded performance is never
    presented as real; existing seeded rows are excluded publicly."""
    raise HTTPException(status_code=410, detail="Demo backtest seeding removed")

# Seed default data
@api_router.post("/seed", dependencies=[Depends(require_write_key)])
async def seed_data():
    """Seed default watchlist and checklist items"""
    # Check if already seeded
    existing_watchlist = await db.watchlist.count_documents({})
    existing_checklist = await db.checklist.count_documents(_LEGACY_CHECKLIST)
    
    if existing_watchlist > 0 and existing_checklist > 0:
        return {"message": "Data already seeded"}
    
    # Default watchlist — MNQ only (live CME feed is the sole tracked instrument)
    default_watchlist = [
        {"symbol": "MNQ", "name": "Micro E-mini Nasdaq-100", "category": "futures", "notes": "Primary instrument — live CME feed"},
    ]
    
    # Default checklist (legacy global copy; per-user copies are seeded by GET /checklist)
    default_checklist = DEFAULT_CHECKLIST
    
    # Clear and seed
    await db.watchlist.delete_many({})
    await db.checklist.delete_many(_LEGACY_CHECKLIST)  # never wipe per-user items
    
    for item in default_watchlist:
        watchlist_item = WatchlistItem(**item)
        doc = watchlist_item.model_dump()
        doc['created_at'] = doc['created_at'].isoformat()
        await db.watchlist.insert_one(doc)
    
    for item in default_checklist:
        checklist_item = ChecklistItem(**item)
        await db.checklist.insert_one(checklist_item.model_dump())
    
    return {"message": "Data seeded successfully"}


# ============== Public Performance Dashboard ==============

@api_router.get("/public/performance")
async def get_public_performance():
    """Public-facing performance data (demo/test rows excluded)."""
    all_signals = await db.signals.find(KPI_SIGNAL_FILTER, {"_id": 0}).sort("created_at", -1).to_list(1000)
    closed = [s for s in all_signals if s.get("outcome") in ("win", "loss")]
    wins = [s for s in closed if s.get("outcome") == "win"]
    losses = [s for s in closed if s.get("outcome") == "loss"]
    active = [s for s in all_signals if s.get("status") == "active"]

    total_pnl = sum(s.get("pnl_points", 0) for s in closed if s.get("pnl_points"))
    win_rate = round(len(wins) / len(closed) * 100, 1) if closed else None

    avg_win_pts = round(sum(s.get("pnl_points", 0) for s in wins) / len(wins), 1) if wins else 0
    avg_loss_pts = round(abs(sum(s.get("pnl_points", 0) for s in losses) / len(losses)), 1) if losses else 0
    avg_rr = round(avg_win_pts / avg_loss_pts, 2) if avg_loss_pts > 0 else 0

    # Build P&L curve data
    pnl_curve = []
    running_pnl = 0
    for sig in sorted(closed, key=lambda x: x.get("created_at", "")):
        running_pnl += sig.get("pnl_points", 0)
        pnl_curve.append({
            "date": sig.get("created_at", "")[:10],
            "pnl": round(running_pnl, 1),
            "side": sig.get("side", ""),
            "outcome": sig.get("outcome", ""),
        })

    # Recent signals (public view - limited info)
    recent_public = []
    for sig in all_signals[:15]:
        recent_public.append({
            "id": sig["id"],
            "symbol": sig.get("symbol", "MNQ"),
            "side": sig.get("side", ""),
            "entry_price": sig.get("entry_price", 0),
            "tp1": sig.get("tp1", 0),
            "tp2": sig.get("tp2", 0),
            "stop_loss": sig.get("stop_loss", 0),
            "confluence_score": sig.get("confluence_score", 0),
            "status": sig.get("status", ""),
            "outcome": sig.get("outcome"),
            "pnl_points": sig.get("pnl_points"),
            "created_at": sig.get("created_at", ""),
        })

    # Best streak calculation
    current_streak = 0
    best_streak = 0
    for sig in sorted(closed, key=lambda x: x.get("created_at", "")):
        if sig.get("outcome") == "win":
            current_streak += 1
            best_streak = max(best_streak, current_streak)
        else:
            current_streak = 0

    return {
        "data_mode": "PAPER/SIM/TEST",
        "is_live": False,
        "disclaimer": "Paper/simulated test data. Not live trading results and not proof of performance. Past performance is not indicative of future results.",
        "overview": {
            "total_signals": len(all_signals),
            "closed_signals": len(closed),
            "active_signals": len(active),
            "win_rate": win_rate,
            "total_pnl_points": round(total_pnl, 1) if closed else None,
            "avg_win_points": avg_win_pts if closed else None,
            "avg_loss_points": avg_loss_pts if closed else None,
            "avg_rr": avg_rr if closed else None,
            "best_win_streak": best_streak,
            "wins": len(wins),
            "losses": len(losses),
        },
        "pnl_curve": pnl_curve,
        "recent_signals": recent_public,
    }


@api_router.post("/public/seed-demo", dependencies=[Depends(require_write_key)])
async def seed_demo_performance():
    """Removed: seeded ~69% win-rate history (CFTC 4.41). Existing source=demo rows are KPI-excluded."""
    raise HTTPException(status_code=410, detail="Demo performance seeding removed")


# ============== Subscriber & Stripe Routes ==============

from emergentintegrations.payments.stripe.checkout import StripeCheckout, CheckoutSessionRequest

@api_router.post("/subscribers")
async def create_subscriber(sub: SubscriberCreate):
    """Register a new subscriber with referral + welcome sequence"""
    # Check if email already exists
    existing = await db.subscribers.find_one({"email": sub.email}, {"_id": 0})
    if existing:
        return {
            "status": "existing",
            "subscriber": existing,
            "discord_invite": DISCORD_INVITES.get(existing.get("tier", "free"), ""),
        }

    # Generate unique referral code
    ref_code = hashlib.sha256(sub.email.encode()).hexdigest()[:8].upper()

    subscriber = {
        "id": str(uuid.uuid4()),
        "email": sub.email,
        "name": sub.name or "",
        "tier": sub.tier,
        "status": "active",
        "stripe_session_id": None,
        "referral_code": ref_code,
        "referred_by": None,
        "referral_count": 0,
        "referral_credits": 0,
        "welcome_step": 0,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    # Process referral if code provided
    if sub.referral_code:
        referrer = await db.subscribers.find_one({"referral_code": sub.referral_code}, {"_id": 0})
        if referrer:
            subscriber["referred_by"] = referrer["id"]
            # Credit the referrer
            await db.subscribers.update_one(
                {"id": referrer["id"]},
                {"$inc": {"referral_count": 1, "referral_credits": 1}}
            )

    await db.subscribers.insert_one(subscriber)
    subscriber.pop("_id", None)

    # Create welcome sequence
    welcome_steps = [
        {"step": 1, "title": "Welcome to MNQ SCALP STACKS", "message": f"Hey {sub.name or 'Trader'}! Your account is active. Here's what's next.", "type": "welcome", "delay_hours": 0},
        {"step": 2, "title": "Join the Discord", "message": "Connect with other traders in our Discord community. Signals are delivered here in real-time.", "type": "action", "delay_hours": 0},
        {"step": 3, "title": "Set Up TradingView", "message": "Load the MNQ Scalp Stack v2 Pine Script on your chart. Check the dashboard for the full script.", "type": "setup", "delay_hours": 1},
        {"step": 4, "title": "Your First Signal", "message": "Signals fire when VWAP + RSI + Structure align. Watch for your first alert!", "type": "education", "delay_hours": 24},
        {"step": 5, "title": "Share & Earn", "message": f"Your referral code: {ref_code}. Each friend you bring = 1 month free credit!", "type": "referral", "delay_hours": 72},
    ]

    for ws in welcome_steps:
        await db.welcome_sequence.insert_one({
            "id": str(uuid.uuid4()),
            "subscriber_id": subscriber["id"],
            "email": sub.email,
            **ws,
            "completed": ws["delay_hours"] == 0,
            "sent_at": datetime.now(timezone.utc).isoformat() if ws["delay_hours"] == 0 else None,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })

    return {
        "status": "created",
        "subscriber": subscriber,
        "discord_invite": DISCORD_INVITES.get(sub.tier, ""),
        "referral_code": ref_code,
    }


@api_router.get("/subscribers/count")
async def get_subscriber_count():
    """Get total subscriber count (public metric)"""
    total = await db.subscribers.count_documents({})
    pro = await db.subscribers.count_documents({"tier": "pro"})
    elite = await db.subscribers.count_documents({"tier": "elite"})
    return {"total": total, "free": total - pro - elite, "pro": pro, "elite": elite}


@api_router.get("/referral/{code}")
async def get_referral_info(code: str):
    """Get referral info by code"""
    referrer = await db.subscribers.find_one({"referral_code": code}, {"_id": 0})
    if not referrer:
        raise HTTPException(status_code=404, detail="Referral code not found")
    return {
        "valid": True,
        "referrer_name": referrer.get("name", "A trader"),
        "code": code,
    }


@api_router.get("/referral/stats/{subscriber_id}")
async def get_referral_stats(subscriber_id: str):
    """Get referral stats for a subscriber"""
    sub = await db.subscribers.find_one({"id": subscriber_id}, {"_id": 0})
    if not sub:
        raise HTTPException(status_code=404, detail="Subscriber not found")
    referrals = await db.subscribers.find({"referred_by": subscriber_id}, {"_id": 0}).to_list(100)
    return {
        "referral_code": sub.get("referral_code", ""),
        "referral_count": sub.get("referral_count", 0),
        "referral_credits": sub.get("referral_credits", 0),
        "referrals": [{"name": r.get("name", ""), "email": r.get("email", "")[:3] + "***", "tier": r.get("tier"), "date": r.get("created_at")} for r in referrals],
    }


@api_router.get("/welcome/{subscriber_id}")
async def get_welcome_sequence(subscriber_id: str):
    """Get welcome sequence steps for a subscriber"""
    steps = await db.welcome_sequence.find({"subscriber_id": subscriber_id}, {"_id": 0}).sort("step", 1).to_list(10)
    return steps


@api_router.patch("/welcome/{step_id}/complete")
async def complete_welcome_step(step_id: str):
    """Mark a welcome step as completed"""
    result = await db.welcome_sequence.update_one(
        {"id": step_id},
        {"$set": {"completed": True, "sent_at": datetime.now(timezone.utc).isoformat()}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Step not found")
    return {"message": "Completed"}


@api_router.get("/subscribers/tiers")
async def get_tiers():
    """Get available subscription tiers"""
    tiers = []
    for key, tier in SUBSCRIPTION_TIERS.items():
        tiers.append({
            "id": key,
            "name": tier["name"],
            "price": tier["price"],
            "features": {
                "free": ["Basic signals (delayed)", "Public performance dashboard", "Discord community access"],
                "pro": ["Real-time signals", "Discord Pro channel", "AI trade analysis", "Daily market briefing"],
                "elite": ["Everything in Pro", "Discord Elite channel", "1-on-1 trade review", "Priority signal delivery", "Custom alert setup"],
            }.get(key, []),
        })
    return tiers


@api_router.post("/checkout/create")
async def create_checkout(request: CheckoutRequest, http_request: Request):
    """Create Stripe checkout session for paid tiers"""
    tier = request.tier
    if tier not in ("pro", "premium", "elite"):
        raise HTTPException(status_code=400, detail="Invalid tier. Choose 'pro', 'premium' or 'elite'")

    amount = SUBSCRIPTION_TIERS[tier]["price"]
    origin = request.origin_url.rstrip("/")
    success_url = f"{origin}/performance?session_id={{CHECKOUT_SESSION_ID}}&tier={tier}"
    cancel_url = f"{origin}/performance"

    host_url = str(http_request.base_url)
    webhook_url = f"{host_url}api/webhook/stripe"

    stripe_checkout = StripeCheckout(api_key=STRIPE_API_KEY, webhook_url=webhook_url)

    checkout_req = CheckoutSessionRequest(
        amount=amount,
        currency="usd",
        success_url=success_url,
        cancel_url=cancel_url,
        metadata={"tier": tier, "product": f"MNQ Stack Signals - {tier.title()}", "email": request.email.lower()},
    )

    session = await stripe_checkout.create_checkout_session(checkout_req)

    # Create payment transaction record
    await db.payment_transactions.insert_one({
        "id": str(uuid.uuid4()),
        "session_id": session.session_id,
        "tier": tier,
        "amount": amount,
        "currency": "usd",
        "payment_status": "pending",
        "metadata": {"tier": tier},
        "created_at": datetime.now(timezone.utc).isoformat(),
    })

    return {"url": session.url, "session_id": session.session_id}


@api_router.get("/checkout/status/{session_id}")
async def get_checkout_status(session_id: str, http_request: Request):
    """Check payment status and activate subscription"""
    host_url = str(http_request.base_url)
    webhook_url = f"{host_url}api/webhook/stripe"
    stripe_checkout = StripeCheckout(api_key=STRIPE_API_KEY, webhook_url=webhook_url)

    status = await stripe_checkout.get_checkout_status(session_id)

    # Update payment transaction
    tx = await db.payment_transactions.find_one({"session_id": session_id}, {"_id": 0})
    if tx and tx.get("payment_status") != "paid":
        await db.payment_transactions.update_one(
            {"session_id": session_id},
            {"$set": {
                "payment_status": status.payment_status,
                "status": status.status,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }}
        )

    meta = status.metadata or {}
    if status.payment_status == "paid" and meta.get("email"):
        tier = meta.get("tier", "pro")
        upgraded = await db.users.update_one(
            {"email": meta["email"], "tier": {"$ne": tier}}, {"$set": {"tier": tier}}
        )
        await db.subscribers.update_one(
            {"email": meta["email"]},
            {"$set": {"tier": tier, "stripe_session_id": session_id}},
        )
        if upgraded.modified_count:
            amount = (status.amount_total or 0) / 100
            notify.owner_alert("💰 PAID UPGRADE", f"**{meta['email']}** upgraded to **{tier.upper()}** — ${amount:.2f}", 15844367)
    return {
        "status": status.status,
        "payment_status": status.payment_status,
        "amount_total": status.amount_total,
        "currency": status.currency,
        "metadata": status.metadata,
        "discord_invite": DISCORD_INVITES.get((status.metadata or {}).get("tier", ""), ""),
    }


@api_router.post("/webhook/stripe")
async def stripe_webhook(request: Request):
    """Handle Stripe webhook events"""
    body = await request.body()
    signature = request.headers.get("Stripe-Signature", "")

    try:
        host_url = str(request.base_url)
        webhook_url = f"{host_url}api/webhook/stripe"
        stripe_checkout = StripeCheckout(api_key=STRIPE_API_KEY, webhook_url=webhook_url)
        event = await stripe_checkout.handle_webhook(body, signature)

        if event.payment_status == "paid":
            # Update transaction
            await db.payment_transactions.update_one(
                {"session_id": event.session_id},
                {"$set": {
                    "payment_status": "paid",
                    "event_type": event.event_type,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }}
            )
            # Upgrade subscriber if metadata has tier
            tier = event.metadata.get("tier", "pro") if event.metadata else "pro"
            email = event.metadata.get("email", "") if event.metadata else ""
            if email:
                await db.subscribers.update_one(
                    {"email": email},
                    {"$set": {"tier": tier, "stripe_session_id": event.session_id}}
                )
                # Auto-upgrade the logged-in user's account tier
                await db.users.update_one({"email": email}, {"$set": {"tier": tier}})

        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Stripe webhook error: {e}")
        return {"status": "error", "detail": str(e)}


# ============== LIVE Payment Link webhook (user's own Stripe account) ==============

import asyncio as _asyncio
import stripe as _stripe_sdk

STRIPE_LIVE_SECRET_KEY = os.environ.get("STRIPE_LIVE_SECRET_KEY", "")
STRIPE_LIVE_WEBHOOK_SECRET = os.environ.get("STRIPE_LIVE_WEBHOOK_SECRET", "")

# Payment Link price (cents) → tier (includes observed live-link variants)
AMOUNT_TO_TIER = {4900: "pro", 9900: "premium", 9999: "premium", 14900: "elite", 14999: "elite"}


async def _apply_tier_upgrade(email: str, tier: str, session_id: str, amount_cents: int) -> bool:
    """Upgrade user + subscriber to tier; returns True if the user tier changed."""
    email = email.lower()
    upgraded = await db.users.update_one(
        {"email": email, "tier": {"$ne": tier}}, {"$set": {"tier": tier}}
    )
    await db.subscribers.update_one(
        {"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}},
        {"$set": {"tier": tier, "stripe_session_id": session_id}},
    )
    await db.payment_transactions.update_one(
        {"session_id": session_id},
        {"$set": {
            "session_id": session_id, "email": email, "tier": tier,
            "amount": amount_cents / 100, "currency": "usd",
            "source": "payment_link", "status": "completed", "payment_status": "paid",
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }},
        upsert=True,
    )
    if upgraded.modified_count:
        notify.owner_alert(
            "💰 PAYMENT LINK UPGRADE",
            f"**{email}** auto-upgraded to **{tier.upper()}** — ${amount_cents / 100:.2f}",
            15844367,
        )
    return bool(upgraded.modified_count)


@api_router.get("/webhook/stripe-live/status")
async def stripe_live_status() -> Dict[str, Any]:
    """Config check for the live Payment Link auto-upgrade pipeline (no secrets exposed)."""
    return {
        "configured": bool(STRIPE_LIVE_SECRET_KEY),
        "signature_verification": bool(STRIPE_LIVE_WEBHOOK_SECRET),
        "tier_map": {f"${c / 100:.2f}": t for c, t in AMOUNT_TO_TIER.items()},
    }


@api_router.post("/webhook/stripe-live")
async def stripe_live_webhook(request: Request) -> Dict[str, Any]:
    """Auto tier-upgrade for LIVE Stripe Payment Link purchases.

    Dormant until STRIPE_LIVE_SECRET_KEY is set. Authenticity: verifies the event
    signature when STRIPE_LIVE_WEBHOOK_SECRET is set; otherwise re-fetches the
    session from the Stripe API so a forged payload can never trigger an upgrade.
    """
    if not STRIPE_LIVE_SECRET_KEY:
        return {"status": "not_configured"}
    body = await request.body()

    if STRIPE_LIVE_WEBHOOK_SECRET:
        try:
            event = _stripe_sdk.Webhook.construct_event(
                body, request.headers.get("Stripe-Signature", ""), STRIPE_LIVE_WEBHOOK_SECRET
            )
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid signature")
        event_type = event["type"]
        session_id = event["data"]["object"].get("id", "")
    else:
        try:
            payload = json.loads(body)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid payload")
        event_type = payload.get("type", "")
        session_id = ((payload.get("data") or {}).get("object") or {}).get("id", "")

    if event_type != "checkout.session.completed" or not session_id.startswith("cs_"):
        return {"status": "ignored", "event_type": event_type}

    # Idempotency: already processed?
    existing = await db.payment_transactions.find_one(
        {"session_id": session_id, "payment_status": "paid"}, {"_id": 1}
    )
    if existing:
        return {"status": "already_processed"}

    # Source of truth: fetch the session from Stripe with the live key
    try:
        session = await _asyncio.to_thread(
            _stripe_sdk.checkout.Session.retrieve, session_id, api_key=STRIPE_LIVE_SECRET_KEY
        )
    except Exception as e:
        logger.error(f"Stripe live session retrieve failed: {e}")
        raise HTTPException(status_code=502, detail="Stripe verification failed")

    if session.get("payment_status") != "paid":
        return {"status": "not_paid"}

    email = ((session.get("customer_details") or {}).get("email") or session.get("customer_email") or "")
    amount = session.get("amount_total") or 0
    tier = AMOUNT_TO_TIER.get(amount)
    if not email or not tier:
        logger.warning(f"Payment link session {session_id}: unmapped amount={amount} email={bool(email)}")
        notify.owner_alert(
            "⚠️ PAYMENT NEEDS MANUAL REVIEW",
            f"Paid session `{session_id}` (${amount / 100:.2f}, {email or 'no email'}) didn't match a tier — upgrade manually in /admin.",
            15105570,
        )
        return {"status": "unmapped", "amount": amount}

    changed = await _apply_tier_upgrade(email, tier, session_id, amount)
    return {"status": "upgraded" if changed else "already_current", "tier": tier}


# ============== Auto-Trade Logging ==============

@api_router.post("/signals/{signal_id}/auto-log", dependencies=[Depends(require_write_key)])
async def auto_log_trade(signal_id: str, outcome: str, pnl_points: Optional[float] = None):
    """Auto-log a trade from signal outcome (TP1/TP2/Stopped)"""
    signal = await db.signals.find_one({"id": signal_id}, {"_id": 0})
    if not signal:
        raise HTTPException(status_code=404, detail="Signal not found")

    # Update signal status
    update_data = {"status": outcome}
    if outcome in ("hit_tp1", "hit_tp2"):
        update_data["outcome"] = "win"
        if outcome == "hit_tp1":
            pnl_points = pnl_points or abs(signal["tp1"] - signal["entry_price"])
        else:
            pnl_points = pnl_points or abs(signal["tp2"] - signal["entry_price"])
    elif outcome == "stopped":
        update_data["outcome"] = "loss"
        pnl_points = pnl_points or -abs(signal["stop_loss"] - signal["entry_price"])

    update_data["pnl_points"] = round(pnl_points, 2) if pnl_points else 0
    await db.signals.update_one({"id": signal_id}, {"$set": update_data})

    # Auto-create trade journal entry
    entry_price = signal["entry_price"]
    if outcome == "hit_tp1":
        exit_price = signal["tp1"]
    elif outcome == "hit_tp2":
        exit_price = signal["tp2"]
    else:
        exit_price = signal["stop_loss"]

    side = signal.get("side", "long")
    if side == "long":
        pnl_dollar = (exit_price - entry_price) * 2  # MNQ = $2/point
    else:
        pnl_dollar = (entry_price - exit_price) * 2

    trade_doc = {
        "id": str(uuid.uuid4()),
        "symbol": signal.get("symbol", "MNQ"),
        "entry_price": entry_price,
        "exit_price": exit_price,
        "quantity": 1,
        "side": side,
        "status": "closed",
        "entry_date": signal.get("created_at", datetime.now(timezone.utc).isoformat()),
        "exit_date": datetime.now(timezone.utc).isoformat(),
        "pnl": round(pnl_dollar, 2),
        "notes": f"Auto-logged from signal {signal_id[:8]} | {outcome}",
        "source": signal.get("source", "engine"),
        "is_test": bool(signal.get("is_test")),
    }
    await db.trades.insert_one(trade_doc)
    trade_doc.pop("_id", None)

    return {"status": "logged", "signal_outcome": outcome, "trade": trade_doc}


# ============== Admin Panel Routes ==============


async def _require_admin(request: Request, x_api_key: Optional[str] = Header(default=None, alias="X-API-Key")) -> None:
    """Admin gate: a matching X-API-Key (only when RETOOL_API_KEY is set; fails
    closed otherwise) or an authenticated session whose role is 'admin'."""
    env_key = os.environ.get("RETOOL_API_KEY", "")
    if env_key and x_api_key is not None and hmac.compare_digest(x_api_key.encode(), env_key.encode()):
        return
    user = await auth_module.get_current_user(request, db)  # 401 when unauthenticated
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin only")


@api_router.get("/admin/overview", dependencies=[Depends(_require_admin)])
async def admin_overview():
    """Admin dashboard overview"""
    total_subs = await db.subscribers.count_documents({})
    pro_subs = await db.subscribers.count_documents({"tier": "pro"})
    elite_subs = await db.subscribers.count_documents({"tier": "elite"})
    total_signals = await db.signals.count_documents({})
    active_signals = await db.signals.count_documents({"status": "active"})
    total_trades = await db.trades.count_documents({})
    total_payments = await db.payment_transactions.count_documents({"payment_status": "paid"})

    # Revenue calculation
    revenue = (pro_subs * 49) + (elite_subs * 149)

    # Recent activity
    recent_subs = await db.subscribers.find({}, {"_id": 0}).sort("created_at", -1).to_list(5)
    recent_signals = await db.signals.find({}, {"_id": 0}).sort("created_at", -1).to_list(5)

    return {
        "subscribers": {"total": total_subs, "free": total_subs - pro_subs - elite_subs, "pro": pro_subs, "elite": elite_subs},
        "signals": {"total": total_signals, "active": active_signals},
        "trades": {"total": total_trades},
        "revenue": {"mrr": revenue, "total_payments": total_payments},
        "recent_subscribers": recent_subs,
        "recent_signals": recent_signals,
    }


@api_router.get("/admin/subscribers", dependencies=[Depends(_require_admin)])
async def admin_get_subscribers(limit: int = 50):
    """Get all subscribers for admin"""
    subs = await db.subscribers.find({}, {"_id": 0}).sort("created_at", -1).to_list(limit)
    return subs


@api_router.patch("/admin/subscribers/{sub_id}/tier", dependencies=[Depends(_require_admin)])
async def admin_update_tier(sub_id: str, tier: str):
    """Admin: update subscriber tier"""
    if tier not in ("free", "pro", "elite"):
        raise HTTPException(status_code=400, detail="Invalid tier")
    result = await db.subscribers.update_one({"id": sub_id}, {"$set": {"tier": tier}})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Subscriber not found")
    return {"message": f"Tier updated to {tier}"}


@api_router.delete("/admin/subscribers/{sub_id}", dependencies=[Depends(_require_admin)])
async def admin_delete_subscriber(sub_id: str):
    """Admin: remove subscriber"""
    result = await db.subscribers.delete_one({"id": sub_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Subscriber not found")
    return {"message": "Deleted"}


# ============== Public Leaderboard ==============

@api_router.get("/public/leaderboard")
async def get_leaderboard():
    """Public leaderboard: top referrers + top signals"""
    # Top referrers
    all_subs = await db.subscribers.find({"referral_count": {"$gt": 0}}, {"_id": 0}).sort("referral_count", -1).to_list(10)
    top_referrers = [
        {"name": s.get("name") or s.get("email", "")[:3] + "***", "referrals": s.get("referral_count", 0), "tier": s.get("tier", "free")}
        for s in all_subs
    ]

    # Top signal streaks (best consecutive wins)
    closed_signals = await db.signals.find({"outcome": {"$in": ["win", "loss"]}, **KPI_SIGNAL_FILTER}, {"_id": 0}).sort("created_at", 1).to_list(1000)
    current_streak = 0
    best_streak = 0
    streak_history = []
    for sig in closed_signals:
        if sig.get("outcome") == "win":
            current_streak += 1
            best_streak = max(best_streak, current_streak)
        else:
            if current_streak >= 3:
                streak_history.append(current_streak)
            current_streak = 0

    # Monthly stats
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
    month_signals = await db.signals.find({"created_at": {"$gte": month_start}, "outcome": {"$in": ["win", "loss"]}, **KPI_SIGNAL_FILTER}, {"_id": 0}).to_list(500)
    month_wins = len([s for s in month_signals if s.get("outcome") == "win"])
    month_total = len(month_signals)
    month_pnl = sum(s.get("pnl_points", 0) for s in month_signals)

    return {
        "top_referrers": top_referrers,
        "best_win_streak": best_streak,
        "month_stats": {
            "signals": month_total,
            "wins": month_wins,
            "win_rate": round(month_wins / month_total * 100, 1) if month_total > 0 else None,
            "pnl_points": round(month_pnl, 1),
        },
        "total_subscribers": await db.subscribers.count_documents({}),
    }


# ============== OPERATOR COCKPIT (Personal Trading Engine) ==============

# In-memory operator state (single-operator personal cockpit)
_operator_state = {
    "connection": {"broker": "NinjaTrader", "status": "DISCONNECTED", "account": "Sim101"},
    "balance": 100000.00,
    "daily_pnl": 0.0,
    "daily_trades": 0,
    "max_daily_loss": -600.00,  # founder ruling Dec 17, 2026: $600 daily max (keep $369/trade)
    "max_daily_trades": 20,
    "session_started_at": datetime.now(timezone.utc).isoformat(),
    # Stage 2 (F2): automation defaults OFF — the founder explicitly enables
    # paper automation; until then AUTO execution is blocked by the gate.
    "automation_paused": True,
    "kill_switch": False,
    # Operational risk approval (the paper bridge's step-4c gate input;
    # mechanism Dec 2, 2026): written ONLY by the
    # /operator/risk-approval/approve|revoke actions below, through
    # paper_bridge.grant_risk_approval / revoke_risk_approval.
    "risk_approval_status": "UNAPPROVED",
    "risk_approval": None,  # approval record while APPROVED
    "last_order_at": 0.0,  # unix ts
    "journal_failures": 0,
    # Runtime-only (never persisted): False after any persistence failure —
    # automatic execution stays blocked until a persist succeeds again.
    "persistence_ok": True,
    "position": {"side": None, "qty": 0, "avg_entry": 0.0, "unrealized_pnl": 0.0,
                 "sl_price": None, "tp_price": None},
}

# Order cooldown (server-side, ms)
_ORDER_COOLDOWN_MS = 1500

# Phantom-P&L fix (Dec 19, 2026): the PaperBridge registers itself
# here at construction (paper_bridge.PaperBridge.__init__) so the
# operator paths below can mirror closes into the bridge journal.
# The Dec 18 manual close flattened only in memory; the bridge
# execution stayed OPEN and restart recovery booked a duplicate
# +$1,018 exit on Dec 19. None when no bridge exists in-process.
_active_paper_bridge = None


def _get_active_bridge():
    bridge = globals().get("_active_paper_bridge")
    if bridge is not None:
        return bridge
    api = globals().get("_paper_bridge_api")
    return getattr(api, "_bridge", None) if api is not None else None


def _notify_bridge_close(exit_reason, fill_price, exit_pnl,
                         position_before, operator_action) -> bool:
    """Mirror an operator-path close into the bridge journal
    (EXIT + execution CLOSED). Fail-closed: a failed notification
    pauses automation and counts a journal failure — a close the
    bridge never heard about is exactly the phantom-exit setup."""
    bridge = _get_active_bridge()
    if bridge is None:
        return False
    try:
        bridge.notify_operator_close(
            exit_reason=exit_reason, fill_price=fill_price,
            exit_pnl=exit_pnl, position_before=position_before,
            operator_action=operator_action)
        return True
    except Exception as e:
        _operator_state["journal_failures"] = \
            _operator_state.get("journal_failures", 0) + 1
        _operator_state["automation_paused"] = True
        logger.error(
            f"bridge close notification FAILED ({exit_reason}) — "
            f"automation paused until reconciled: {e}")
        return False


def _notify_bridge_session_reset() -> bool:
    """Journal SESSION_RESET daily_pnl=0 in the bridge so the
    zeroed day survives a restart (Dec 19, 2026). Fail-closed
    like _notify_bridge_close."""
    bridge = _get_active_bridge()
    if bridge is None:
        return False
    try:
        bridge.notify_session_reset()
        return True
    except Exception as e:
        _operator_state["journal_failures"] = \
            _operator_state.get("journal_failures", 0) + 1
        _operator_state["automation_paused"] = True
        logger.error(
            "bridge SESSION_RESET notification FAILED — automation "
            f"paused until reconciled: {e}")
        return False

# Stage 2 safety ceilings (Zelator PR #24 review, finding 2): hard caps on
# every order path — a malformed alert must never size an outsized position.
# Bracket ceiling raised 400 -> 6,000 ticks by founder ruling, Dec 11, 2026
# (with the Strategy B paper risk cap $200 -> $369): structural targets at
# the opposite 15m range boundary routinely sit thousands of ticks away,
# and the 400-tick ceiling rejected every qualified setup. Paper only.
MAX_ORDER_QTY = 10
MAX_BRACKET_TICKS = 6000
# Founder ruling Dec 16, 2026: paper daily max loss is $300 (was -100,
# which locked out qualified setups at daily_pnl -114). Fixed constant:
# persisted state cannot resurrect the old limit.
MAX_DAILY_LOSS = -600.00  # founder ruling Dec 17, 2026


# ---- Stage 2: operator-state persistence (readiness finding F1) ----
# Position AND risk state (daily P&L, trade count, kill switch, automation
# gate) must survive a backend restart; an in-memory-only lockout can be
# bypassed by restarting the process. The working copy stays in
# _operator_state; every mutation persists a snapshot to db.operator_state
# and startup hydrates it back.
_OPERATOR_STATE_ID = "operator"
_OPERATOR_PERSISTED_KEYS = (
    "balance", "daily_pnl", "daily_trades", "max_daily_loss", "max_daily_trades",
    "session_started_at", "automation_paused", "kill_switch", "last_order_at",
    "journal_failures", "position", "risk_approval_status", "risk_approval",
)


async def _persist_operator_state() -> bool:
    """Persist the state snapshot. FAILS CLOSED (Zelator PR #24 review,
    finding 1): on failure, automation is forced OFF and persistence_ok is
    cleared — automatic execution stays blocked until a persist succeeds."""
    try:
        doc = {k: _operator_state[k] for k in _OPERATOR_PERSISTED_KEYS}
        await db.operator_state.replace_one(
            {"_id": _OPERATOR_STATE_ID}, {"_id": _OPERATOR_STATE_ID, **doc}, upsert=True)
        _operator_state["persistence_ok"] = True
        return True
    except Exception as e:
        _operator_state["persistence_ok"] = False
        _operator_state["automation_paused"] = True
        logger.error(f"operator_state persist FAILED — automation forced OFF until recovery: {e}")
        return False


async def _hydrate_operator_state() -> None:
    """Restore state at startup. FAILS CLOSED: if the saved state cannot be
    read, the process starts with automation unavailable (paused + not ok)
    rather than silently trusting default in-memory state."""
    _operator_state["max_daily_loss"] = MAX_DAILY_LOSS
    try:
        saved = await db.operator_state.find_one({"_id": _OPERATOR_STATE_ID})
        if saved:
            for k in _OPERATOR_PERSISTED_KEYS:
                if k in saved:
                    _operator_state[k] = saved[k]
            # Founder ruling Dec 16, 2026: daily max loss is $300. A
            # persisted -100 from before the ruling must not resurrect
            # on restart and lock out qualified paper setups.
            _operator_state["max_daily_loss"] = MAX_DAILY_LOSS
            logger.info("operator_state hydrated from db (position + risk state restored)")
    except Exception as e:
        _operator_state["persistence_ok"] = False
        _operator_state["automation_paused"] = True
        logger.error(f"operator_state hydrate FAILED — automation unavailable until state recovers: {e}")


async def _journal_operator(entry: Dict[str, Any]) -> bool:
    """Journal write with integrity surfacing (readiness finding F3).

    A lost journal write is a defect, not a warning: failures are counted on
    the operator state (visible via /operator/state) and logged at ERROR.
    """
    try:
        await db.operator_orders.insert_one(dict(entry))
        return True
    except Exception as e:
        _operator_state["journal_failures"] = _operator_state.get("journal_failures", 0) + 1
        logger.error(f"operator_orders insert FAILED (journal integrity): {e}")
        return False


class OperatorOrder(BaseModel):
    model_config = ConfigDict(extra="ignore")
    action: str  # BUY | SELL | CLOSE_LONG | CLOSE_SHORT | BREAK_EVEN
    symbol: str = "MNQ"
    qty: int = 1
    order_type: str = "MARKET"  # MARKET | LIMIT
    limit_price: Optional[float] = None
    sl_ticks: Optional[int] = None  # Stop-loss distance in ticks (attached bracket)
    tp_ticks: Optional[int] = None  # Take-profit distance in ticks (attached bracket)
    preset: Optional[str] = None    # Human label e.g. "SNIPE_2R"


def _ny_session_open(now: Optional[datetime] = None) -> bool:
    """NY RTH check Mon-Fri 09:30-16:00 ET, DST-correct.

    Was a fixed UTC-5 offset on the UTC weekday: wrong by an hour
    all EDT, wrong weekday near midnight ET, and OPEN at 16:00.
    Single source: market_calendar.ny_rth_open."""
    return market_calendar.ny_rth_open(now or datetime.now(timezone.utc))


@api_router.get("/operator/state", tags=["operator"], dependencies=[Depends(_require_admin)])
async def operator_state() -> Dict[str, Any]:
    """Operator state. Admin-only (Dec 19, 2026 security close-out):
    X-API-Key or an admin session, via _require_admin. Frontend
    callers are admin surfaces or handle 401 as UNAVAILABLE."""
    s = dict(_operator_state)
    # Live connection status derives from the ATI bridge heartbeat
    # Paper connectivity is separate from broker ATI (hard-disabled P0,
    # never CONNECTED by design). Report both truthfully.
    _paper_armed = not s.get("automation_paused", True) and not s.get("kill_switch", False)
    s["connection"] = {
        **s["connection"],
        "status": "PAPER_ARMED" if _paper_armed else "PAPER_PAUSED",
        "paper_connected": True,
        "paper_armed": _paper_armed,
        "broker_status": "DISCONNECTED_DISABLED",
        "ati_enabled": ati.ati_enabled(),
        "bridge_online": ati.bridge_online(),
    }
    s["session_seconds"] = int(
        (datetime.now(timezone.utc) - datetime.fromisoformat(s["session_started_at"])).total_seconds()
    )
    s["market_open"] = _ny_session_open()
    s["cooldown_ms_remaining"] = max(
        0, int(_ORDER_COOLDOWN_MS - (datetime.now(timezone.utc).timestamp() - s["last_order_at"]) * 1000)
    )
    return s


_EMPTY_CANDLE_RESPONSE: Dict[str, Any] = {
    "symbol": "MNQ", "candles": [], "ema8": [], "ema9": [], "ema21": [], "vwap": [],
    "last_close": None, "source": "empty",
}


def _aggregate_bars(bars: List[Dict[str, Any]], tf_seconds: int, count: int) -> List[Dict[str, Any]]:
    """Roll up 1-minute bars to the requested timeframe."""
    if tf_seconds == 60:
        return bars[-count:]
    bucket: Dict[int, Dict[str, Any]] = {}
    for b in bars:
        slot = (b["time"] // tf_seconds) * tf_seconds
        cur = bucket.get(slot)
        if cur is None:
            bucket[slot] = {"time": slot, "open": b["open"], "high": b["high"],
                            "low": b["low"], "close": b["close"], "volume": b["volume"]}
        else:
            cur["high"] = max(cur["high"], b["high"])
            cur["low"] = min(cur["low"], b["low"])
            cur["close"] = b["close"]
            cur["volume"] += b["volume"]
    return list(bucket.values())[-count:]


def _series_ema(closes: List[float], period: int) -> List[Optional[float]]:
    """Standard EMA series with None padding for the first (period-1) values."""
    if len(closes) < period:
        return []
    k = 2 / (period + 1)
    out: List[Optional[float]] = [None] * (period - 1)
    seed = sum(closes[:period]) / period
    out.append(round(seed, 2))
    for i in range(period, len(closes)):
        seed = closes[i] * k + seed * (1 - k)
        out.append(round(seed, 2))
    return out


def _series_vwap(agg: List[Dict[str, Any]]) -> List[Optional[float]]:
    cum_pv, cum_v, line = 0.0, 0.0, []
    for k in agg:
        typ = (k["high"] + k["low"] + k["close"]) / 3
        vol = k["volume"] or 1
        cum_pv += typ * vol
        cum_v += vol
        line.append(round(cum_pv / cum_v, 2) if cum_v else None)
    return line


def _line_points(agg: List[Dict[str, Any]], series: List[Optional[float]]) -> List[Dict[str, Any]]:
    return [{"time": c["time"], "value": v} for c, v in zip(agg, series) if v is not None]


@api_router.get("/operator/candles", tags=["operator"])
async def operator_candles(timeframe: str = "1m", count: int = 120, symbol: str = "MNQ") -> Dict[str, Any]:
    """Intraday candles: MNQ = supplied/Yahoo NQ=F tape; ES/MES = delayed
    Yahoo ES=F (same price ES/MES). Unknown symbols fail closed — MNQ bars
    are NEVER returned for an ES request (Dec 23 six-chart fix)."""
    from market_feed import (bars_display_stale, es_bars_display_stale, get_bars,
                             get_es_bars, refresh_bars_if_stale,
                             refresh_es_bars_if_stale)
    sym = str(symbol or "MNQ").strip().upper()
    if timeframe not in ("1m", "5m", "15m"):
        # Never serve 1m bars under a requested 15m label.
        raise HTTPException(status_code=400,
                            detail=f"unsupported candle timeframe: {timeframe}")
    if sym in ("ES", "MES"):
        await refresh_es_bars_if_stale()
        bars = get_es_bars()
        if not bars:
            return {**_EMPTY_CANDLE_RESPONSE, "symbol": sym, "timeframe": timeframe,
                    "stale": True, "source": "yahoo:ES=F", "data_label": "DELAYED (Yahoo ES=F)",
                    "delay_seconds": None, "bar_age_seconds": None}
    elif sym == "MNQ":
        # Refresh on staleness, not just on an empty cache — a non-empty cache of
        # Friday bars must never be served through a Sunday reopen (2026-12-06).
        await refresh_bars_if_stale()
        bars = get_bars()
        if not bars:
            return {**_EMPTY_CANDLE_RESPONSE, "timeframe": timeframe, "stale": True,
                    "source": get_last_mnq().get("source") or "yahoo:NQ=F",
                    "data_label": get_last_mnq().get("data_label") or "STALE · no bars",
                    "delay_seconds": get_last_mnq().get("delay_seconds"),
                    "bar_age_seconds": None}
    else:
        raise HTTPException(status_code=400, detail=f"unsupported candle symbol: {sym}")

    tf_seconds = {"1m": 60, "5m": 300, "15m": 900}.get(timeframe, 60)
    agg = _aggregate_bars(bars, tf_seconds, count)
    closes = [k["close"] for k in agg]

    is_es = sym in ("ES", "MES")
    _bar_age = (round(__import__("time").time() - agg[-1]["time"], 1)
                if agg else None)
    return {
        # Echo the requested instrument: MES bars are ES=F-priced but
        # must not silently re-label as ES (or vice versa).
        "symbol": sym,
        "price_symbol": "ES=F" if is_es else "NQ=F",
        "timeframe": timeframe,
        "candles": agg,
        "ema8": _line_points(agg, _series_ema(closes, 8)),
        "ema9": _line_points(agg, _series_ema(closes, 9)),
        "ema21": _line_points(agg, _series_ema(closes, 21)),
        "vwap": _line_points(agg, _series_vwap(agg)),
        "last_close": agg[-1]["close"] if agg else None,
        "last_bar_time": agg[-1]["time"] if agg else None,
        "stale": es_bars_display_stale() if is_es else bars_display_stale(),
        # Bars may include fresher licensed/supplied bars merged over
        # the delayed Yahoo window; say so instead of always Yahoo.
        "source": "yahoo:ES=F" if is_es else (get_last_mnq().get("source")
                   if get_last_mnq().get("source") not in (None, "yahoo:NQ=F")
                   else "yahoo:NQ=F"),
        # bar_age_seconds is the honest age in every state (a Friday
        # bar on Saturday is ~1.7d old, not a "delay"); delay_seconds
        # keeps its legacy meaning for MNQ tick consumers.
        "bar_age_seconds": _bar_age,
        "delay_seconds": (_bar_age if is_es
                          else get_last_mnq().get("delay_seconds")),
        "data_label": "DELAYED (Yahoo ES=F)" if is_es else get_last_mnq().get("data_label"),
    }


# Synthetic candle generator was removed (2026-02-22) — live Yahoo feed is the only source.


def _validate_order(order: OperatorOrder, now_ts: float) -> None:
    """Run safety chain on every order. Raises HTTPException on first violation."""
    if _operator_state["kill_switch"]:
        raise HTTPException(status_code=423, detail="KILL_SWITCH active — orders blocked")
    if _operator_state["automation_paused"] and order.action.startswith(("AUTO_",)):
        raise HTTPException(status_code=423, detail="Automation paused")
    if order.action not in ("BUY", "SELL", "CLOSE_LONG", "CLOSE_SHORT",
                            "BREAK_EVEN"):
        raise HTTPException(status_code=400,
                            detail=f"Unknown order action: {order.action}")
    if str(order.symbol or "").strip().upper() != "MNQ":
        # This engine fills at the MNQ tape and books $2/pt; an ES/NQ
        # order here would be MNQ-priced under a false identity.
        raise HTTPException(status_code=400,
                            detail=f"Unsupported order symbol: {order.symbol} (MNQ paper only)")
    if order.order_type not in ("MARKET", "LIMIT"):
        raise HTTPException(status_code=400,
                            detail=f"Unknown order_type: {order.order_type}")
    if order.limit_price is not None and not (
            math.isfinite(order.limit_price) and order.limit_price > 0):
        raise HTTPException(status_code=400, detail="limit_price must be finite and positive")
    if _operator_state["daily_pnl"] <= MAX_DAILY_LOSS:
        raise HTTPException(status_code=423, detail="Max daily loss hit — locked out")
    if _operator_state["daily_trades"] >= _operator_state["max_daily_trades"]:
        raise HTTPException(status_code=423, detail="Max daily trades reached")
    elapsed_ms = (now_ts - _operator_state["last_order_at"]) * 1000
    if elapsed_ms < _ORDER_COOLDOWN_MS:
        raise HTTPException(status_code=429, detail=f"Cooldown — wait {int(_ORDER_COOLDOWN_MS - elapsed_ms)}ms")
    if order.order_type == "LIMIT" and order.limit_price is None:
        raise HTTPException(status_code=400, detail="LIMIT order requires limit_price")
    # Stage 2 ceilings (finding 2): quantity + bracket distance, every path.
    if not (1 <= order.qty <= MAX_ORDER_QTY):
        raise HTTPException(status_code=400, detail=f"Quantity {order.qty} outside allowed range 1..{MAX_ORDER_QTY}")
    for _label, _ticks in (("sl_ticks", order.sl_ticks), ("tp_ticks", order.tp_ticks)):
        if _ticks is not None and not (0 < _ticks <= MAX_BRACKET_TICKS):
            raise HTTPException(status_code=400, detail=f"{_label} {_ticks} outside allowed range 1..{MAX_BRACKET_TICKS}")
    # Authoritative planned-risk cap on every opening order that
    # carries a stop: qty x sl_ticks x $0.50 + $5 est. fees/slippage
    # must fit the founder $369 cap (Strategy B bridge qty 1 fits
    # exactly at 728 ticks). A pure close is exempt. NOTE: an
    # opening order with NO stop still passes -- unbounded planned
    # risk there is a founder decision, flagged in the audit PR.
    if order.action in ("BUY", "SELL") and order.sl_ticks:
        _pos = _operator_state.get("position") or {}
        _want = "LONG" if order.action == "BUY" else "SHORT"
        _closing = (min(order.qty, _pos.get("qty") or 0)
                    if _pos.get("side") and _pos["side"] != _want else 0)
        _opening_qty = order.qty - _closing
        if _opening_qty > 0:
            _planned = _opening_qty * order.sl_ticks * 0.50 + 5.00
            if _planned > 369.00:
                raise HTTPException(
                    status_code=423,
                    detail=(f"Planned risk ${_planned:.2f} exceeds $369 cap "
                            f"(qty {_opening_qty} x {order.sl_ticks} ticks)"))


async def _resolve_fill_price(order: OperatorOrder) -> float:
    """LIMIT → user price. MARKET → live feed cache (or refresh once if cold)."""
    if order.order_type == "LIMIT" and order.limit_price:
        return order.limit_price
    live_price = get_last_mnq().get("price") or 0.0
    if not live_price:
        live_price = (await refresh_mnq()).get("price") or 0.0
    if not live_price:
        raise HTTPException(status_code=503, detail="No live MNQ price available — feed offline")
    return live_price


def _weighted_avg(prev_qty: int, prev_avg: float, add_qty: int, add_price: float) -> float:
    """Compute new average entry when stacking onto an existing position."""
    new_qty = prev_qty + add_qty
    if not new_qty:
        return add_price
    return ((prev_avg * prev_qty) + (add_price * add_qty)) / new_qty


def _flat_position() -> Dict[str, Any]:
    return {"side": None, "qty": 0, "avg_entry": 0.0, "unrealized_pnl": 0.0,
            "sl_price": None, "tp_price": None}


def _pnl_for_close(side: Optional[str], avg_entry: float, exit_price: float, qty: int) -> float:
    """Realized P&L for closing qty of a position. MNQ = $2 per point."""
    if side == "LONG":
        return (exit_price - avg_entry) * qty * 2
    if side == "SHORT":
        return (avg_entry - exit_price) * qty * 2
    return 0.0


def _apply_fill(order: OperatorOrder, fill_price: float) -> None:
    """Mutate _operator_state['position'] and ['daily_pnl'] based on the action.

    Stage 2 (readiness finding F4): opposing actions are quantity-aware — an
    opposing order first closes min(order qty, position qty) and books P&L on
    the closed part only; any leftover quantity opens the new side. Brackets
    attach at the fill that OPENS a position (flat -> positioned) and stay
    with the remainder on a partial close; stacking keeps the opening
    brackets.
    """
    pos = _operator_state["position"]
    action = order.action

    if action in ("BUY", "SELL"):
        want_side = "LONG" if action == "BUY" else "SHORT"
        remaining = order.qty
        if pos["side"] and pos["side"] != want_side:
            close_qty = min(remaining, pos["qty"])
            _operator_state["daily_pnl"] += _pnl_for_close(
                pos["side"], pos["avg_entry"], fill_price, close_qty)
            remaining -= close_qty
            left = pos["qty"] - close_qty
            if left == 0:
                _operator_state["position"] = _flat_position()
            else:
                pos["qty"] = left  # remainder keeps its avg entry and brackets
            pos = _operator_state["position"]
        if remaining > 0:
            if pos["side"] == want_side:
                new_qty = pos["qty"] + remaining
                new_avg = _weighted_avg(pos["qty"], pos["avg_entry"], remaining, fill_price)
                pos["qty"] = new_qty
                pos["avg_entry"] = round(new_avg, 2)
            else:
                _operator_state["position"] = {
                    "side": want_side, "qty": remaining,
                    "avg_entry": round(fill_price, 2), "unrealized_pnl": 0.0,
                    "sl_price": _bracket_price(action, fill_price, order.sl_ticks, is_stop=True),
                    "tp_price": _bracket_price(action, fill_price, order.tp_ticks, is_stop=False),
                }
    elif action in ("CLOSE_LONG", "CLOSE_SHORT") and pos["side"]:
        _operator_state["daily_pnl"] += _pnl_for_close(
            pos["side"], pos["avg_entry"], fill_price, pos["qty"])
        _operator_state["position"] = _flat_position()
    # BREAK_EVEN is a no-op on PnL (SL→BE marker only in a real engine)

    _operator_state["daily_pnl"] = round(_operator_state["daily_pnl"], 2)


def _bracket_price(action: str, fill_price: float, ticks: Optional[int], is_stop: bool) -> Optional[float]:
    """Compute SL or TP price from ticks distance. SL goes against, TP with."""
    if ticks is None:
        return None
    ticks_pts = ticks * 0.25
    if action == "BUY":
        return round(fill_price - ticks_pts if is_stop else fill_price + ticks_pts, 2)
    if action == "SELL":
        return round(fill_price + ticks_pts if is_stop else fill_price - ticks_pts, 2)
    return None


def _build_journal_entry(order: OperatorOrder, fill_price: float,
                         origin: str = "MANUAL",
                         source_alert: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {
        "id": str(uuid.uuid4()),
        "ts": datetime.now(timezone.utc).isoformat(),
        "action": order.action,
        "symbol": order.symbol,
        "qty": order.qty,
        "order_type": order.order_type,
        "limit_price": order.limit_price,
        "fill_price": fill_price,
        "sl_ticks": order.sl_ticks,
        "tp_ticks": order.tp_ticks,
        "preset": order.preset,
        "sl_price": _bracket_price(order.action, fill_price, order.sl_ticks, is_stop=True),
        "tp_price": _bracket_price(order.action, fill_price, order.tp_ticks, is_stop=False),
        "resulting_position": _operator_state["position"],
        "daily_pnl": _operator_state["daily_pnl"],
        "phase": "SIM_LOG_ONLY",
        "origin": origin,
        "source_alert": source_alert,
    }


async def _check_bracket_exits(price: float) -> Optional[Dict[str, Any]]:
    """Stage 2 exit engine (Package 4, Part A2).

    If the open simulated position carries bracket prices and the tape price
    crosses one, close the position AT the bracket price, book the P&L, and
    journal the exit with its reason. Fill model (stated, v1): exits fill at
    the bracket price itself; zero slippage, zero fees.
    """
    pos = _operator_state["position"]
    if not pos.get("side") or not pos.get("qty"):
        return None
    sl, tp = pos.get("sl_price"), pos.get("tp_price")
    reason = exit_price = None
    if pos["side"] == "LONG":
        if sl is not None and price <= sl:
            reason, exit_price = "STOP_LOSS", sl
        elif tp is not None and price >= tp:
            reason, exit_price = "TAKE_PROFIT", tp
    else:  # SHORT
        if sl is not None and price >= sl:
            reason, exit_price = "STOP_LOSS", sl
        elif tp is not None and price <= tp:
            reason, exit_price = "TAKE_PROFIT", tp
    if reason is None:
        # Mark to market: unrealized was hard-set 0.0 at entry and
        # never updated, so an open position always displayed $0
        # even hundreds of points underwater (Dec 15, 2026).
        pos["unrealized_pnl"] = round(_pnl_for_close(
            pos["side"], pos["avg_entry"], price, pos["qty"]), 2)
        return None
    pnl = _pnl_for_close(pos["side"], pos["avg_entry"], exit_price, pos["qty"])
    _operator_state["daily_pnl"] = round(_operator_state["daily_pnl"] + pnl, 2)
    entry = {
        "id": str(uuid.uuid4()),
        "ts": datetime.now(timezone.utc).isoformat(),
        "action": f"EXIT_{pos['side']}",
        "symbol": "MNQ",
        "qty": pos["qty"],
        "order_type": "BRACKET_EXIT",
        "limit_price": None,
        "fill_price": exit_price,
        "exit_reason": reason,
        "exit_pnl": round(pnl, 2),
        "resulting_position": _flat_position(),
        "daily_pnl": _operator_state["daily_pnl"],
        "phase": "SIM_LOG_ONLY",
        "origin": "ENGINE",
        "source_alert": None,
    }
    _operator_state["position"] = _flat_position()
    await _journal_operator(entry)
    await _persist_operator_state()
    logger.info(f"bracket exit: {reason} @ {exit_price} pnl {pnl}")
    return entry


async def _execute_order(order: OperatorOrder, origin: str = "MANUAL",
                         source_alert: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Shared execution core for the manual endpoint and the Stage 2 auto path.

    Runs the full safety chain, resolves the fill, applies it, journals with
    origin + originating-alert identity, persists state, and gives the exit
    engine a chance to act on the fill price. Raises HTTPException when the
    safety chain blocks the order.
    """
    if origin == "AUTO" and not _operator_state.get("persistence_ok", True):
        raise HTTPException(status_code=503, detail="State persistence unavailable — automatic execution blocked (fail-closed)")
    now_ts = datetime.now(timezone.utc).timestamp()
    _validate_order(order, now_ts)

    _operator_state["last_order_at"] = now_ts
    _operator_state["daily_trades"] += 1

    fill_price = await _resolve_fill_price(order)
    _pos_before = dict(_operator_state["position"])
    _pnl_before = _operator_state["daily_pnl"]
    _apply_fill(order, fill_price)

    entry = _build_journal_entry(order, fill_price, origin=origin, source_alert=source_alert)
    journaled = await _journal_operator(entry)
    if not journaled and origin == "AUTO":
        # Finding 3: explicit failure state — automation halts until the
        # journal is reconciled; the result is never a clean success.
        _operator_state["automation_paused"] = True
        logger.error("AUTO execution journal FAILED — automation halted until reconciled")
    await _persist_operator_state()
    # Phantom-P&L fix (Dec 19, 2026): a CLOSE_* (or an opposing
    # BUY/SELL that fully closes) must reach the bridge journal —
    # EXIT MANUAL_CLOSE/AUTO_CLOSE + execution CLOSED — or restart
    # recovery resurrects the position and books a duplicate exit.
    _closed_bridge_position = bool(
        _pos_before.get("side") and _pos_before.get("qty")
        and (order.action in ("CLOSE_LONG", "CLOSE_SHORT")
             or (order.action in ("BUY", "SELL")
                 and _pos_before["side"] != (
                     "LONG" if order.action == "BUY" else "SHORT")
                 and order.qty >= _pos_before["qty"])))
    if _closed_bridge_position:
        _notify_bridge_close(
            "MANUAL_CLOSE" if origin == "MANUAL" else "AUTO_CLOSE",
            fill_price,
            round(_operator_state["daily_pnl"] - _pnl_before, 2),
            _pos_before, order.action)
    await _check_bracket_exits(fill_price)

    return {
        "ok": True,
        "journal_ok": journaled,
        "degraded": not journaled,
        "order": entry,
        "state": _operator_state["position"],
        "ati": {"routed": False, "command_id": None, "note": "Broker routing disabled (SIM log only)"},
    }


@api_router.post("/operator/order", tags=["operator"], dependencies=[Depends(require_write_key)])
async def operator_order(order: OperatorOrder) -> Dict[str, Any]:
    """Server-side validated order. PHASE 1: logs only, does NOT submit to a broker."""
    return await _execute_order(order)


@api_router.post("/operator/control/{action}", tags=["operator"], dependencies=[Depends(require_write_key)])
async def operator_control(action: str) -> Dict[str, Any]:
    """Master controls: flatten | pause | resume | kill | reset_session"""
    action = action.lower()
    if action == "flatten":
        _pos_before = dict(_operator_state["position"])
        _operator_state["position"] = _flat_position()
        await _journal_operator({
            "id": str(uuid.uuid4()), "ts": datetime.now(timezone.utc).isoformat(),
            "action": "FLATTEN_ALL", "phase": "SIM_LOG_ONLY",
            "resulting_position": _operator_state["position"],
            "daily_pnl": _operator_state["daily_pnl"],
        })
        await _persist_operator_state()
        if _pos_before.get("side") and _pos_before.get("qty"):
            _notify_bridge_close("FLATTEN_ALL", None, 0.0,
                                 _pos_before, "FLATTEN_ALL")
        return {"ok": True, "action": "FLATTEN", "position": _operator_state["position"]}
    if action == "pause":
        _operator_state["automation_paused"] = True
        await _persist_operator_state()
        return {"ok": True, "automation_paused": True}
    if action == "resume":
        _operator_state["automation_paused"] = False
        await _persist_operator_state()
        return {"ok": True, "automation_paused": False}
    if action == "kill":
        _pos_before = dict(_operator_state["position"])
        _operator_state["kill_switch"] = True
        _operator_state["position"] = _flat_position()
        await _journal_operator({
            "id": str(uuid.uuid4()), "ts": datetime.now(timezone.utc).isoformat(),
            "action": "KILL_SWITCH", "phase": "SIM_LOG_ONLY",
            "resulting_position": _operator_state["position"],
            "daily_pnl": _operator_state["daily_pnl"],
        })
        await _persist_operator_state()
        if _pos_before.get("side") and _pos_before.get("qty"):
            _notify_bridge_close("KILL_SWITCH", None, 0.0,
                                 _pos_before, "KILL_SWITCH")
        return {"ok": True, "kill_switch": True}
    if action == "unkill":
        _operator_state["kill_switch"] = False
        await _persist_operator_state()
        return {"ok": True, "kill_switch": False}
    if action == "reset_session":
        _pos_before = dict(_operator_state["position"])
        if _pos_before.get("side") and _pos_before.get("qty"):
            # Close the bridge execution first (pre-reset daily_pnl
            # on the EXIT row), then the SESSION_RESET row zeroes
            # the day durably (Dec 19, 2026).
            _notify_bridge_close("SESSION_RESET", None, 0.0,
                                 _pos_before, "SESSION_RESET")
        _operator_state["daily_pnl"] = 0.0
        _operator_state["daily_trades"] = 0
        _operator_state["session_started_at"] = datetime.now(timezone.utc).isoformat()
        _operator_state["position"] = _flat_position()
        await _journal_operator({
            "id": str(uuid.uuid4()), "ts": datetime.now(timezone.utc).isoformat(),
            "action": "SESSION_RESET", "phase": "SIM_LOG_ONLY",
            "resulting_position": _operator_state["position"],
            "daily_pnl": 0.0, "daily_trades": 0,
        })
        await _persist_operator_state()
        _notify_bridge_session_reset()
        return {"ok": True, "action": "RESET_SESSION"}
    raise HTTPException(status_code=400, detail=f"Unknown control action: {action}")


# ---- Operational risk approval (mechanism, Dec 2, 2026 candidate) -------
# The mechanism the §2A review found missing (FINAL DIRECTIVE §2/Q2):
# an operator action that records an operational risk approval into
# the operator state the paper bridge's step-4c gate reads.
# Authentication is the SAME operator write key as /operator/order
# and /operator/control (X-API-Key vs RETOOL_API_KEY, constant-time
# compare, fail-closed: 503 when unset, 401 on mismatch) — checked
# in-handler rather than by route dependency so that EVERY rejected
# attempt (unauthenticated or malformed) is journaled before the
# HTTP error is raised; a route dependency rejects before the
# handler runs and could not journal. The key authenticates the
# key-holder; the body's ``actor`` is the operator's own attestation,
# recorded as such — no per-user identity is claimed.

async def _journal_risk_approval(entry: Dict[str, Any]) -> None:
    await _journal_operator({
        "id": str(uuid.uuid4()),
        "ts": datetime.now(timezone.utc).isoformat(),
        "phase": "PAPER_ONLY",
        **entry,
    })


async def _risk_approval_action(kind: str, request: Request,
                                x_api_key: Optional[str]) -> Dict[str, Any]:
    import paper_bridge as _pb

    raw = await request.body()
    payload: Any = None
    if raw:
        try:
            payload = json.loads(raw)
        except Exception:
            payload = None
    claimed_actor = payload.get("actor") if isinstance(payload, dict) else None

    async def _reject_attempt(status_code: int, code: str,
                              detail: str) -> None:
        await _journal_risk_approval({
            "action": "RISK_APPROVAL_ATTEMPT_REJECTED",
            "attempted_action": kind.upper(),
            "actor": claimed_actor,
            "auth": "OPERATOR_WRITE_KEY",
            "rejection": code,
            "detail": detail,
        })
        raise HTTPException(status_code=status_code, detail=detail)

    # Same credential and semantics as require_write_key; the env is
    # read at call time, as _require_admin does.
    env_key = os.environ.get("RETOOL_API_KEY", "")
    if not env_key:
        await _reject_attempt(
            503, "WRITE_KEY_NOT_CONFIGURED",
            "Write access disabled: server key not configured")
    if not x_api_key or not hmac.compare_digest(
            x_api_key.encode(), env_key.encode()):
        await _reject_attempt(
            401, "UNAUTHENTICATED",
            "Missing or invalid X-API-Key header")
    if not isinstance(payload, dict):
        await _reject_attempt(
            400, "MALFORMED", "Request body must be a JSON object")

    now = datetime.now(timezone.utc)
    if kind == "approve":
        for field in ("actor", "basis"):
            if payload.get(field) is not None \
                    and not isinstance(payload.get(field), str):
                await _reject_attempt(
                    400, "MALFORMED", f"{field} must be a string")
        scope = payload.get("scope")
        if scope is not None and scope != _pb.RISK_APPROVAL_SCOPE:
            await _reject_attempt(
                400, "OUT_OF_SCOPE",
                "scope is fixed by the mechanism (PAPER · Strategy B ·"
                " founder-approved Nov 21, 2026 paper profile · single"
                " session) and cannot be set by the caller")
        try:
            record = _pb.grant_risk_approval(
                _operator_state,
                actor=payload.get("actor"),
                basis=payload.get("basis"),
                now=now,
                expires_at=payload.get("expires_at"))
        except ValueError as e:
            await _reject_attempt(400, "MALFORMED", str(e))
        await _journal_risk_approval({
            "action": "RISK_APPROVAL_GRANTED",
            "actor": record["actor"],
            "auth": "OPERATOR_WRITE_KEY",
            "approved_at": record["approved_at"],
            "expires_at": record["expires_at"],
            "scope": record["scope"],
            "basis": record["basis"],
        })
        await _persist_operator_state()
        return {"ok": True, "action": "RISK_APPROVAL_GRANTED",
                "risk_approval_status":
                    _operator_state["risk_approval_status"],
                "risk_approval": record,
                "persistence_ok": _operator_state["persistence_ok"]}

    # kind == "revoke"
    actor = payload.get("actor")
    reason = payload.get("reason")
    if not isinstance(actor, str) or not actor.strip() \
            or not isinstance(reason, str) or not reason.strip():
        await _reject_attempt(
            400, "MALFORMED", "actor and reason are required to revoke")
    prior = _pb.revoke_risk_approval(_operator_state)
    await _journal_risk_approval({
        "action": "RISK_APPROVAL_REVOKED",
        "actor": actor.strip(),
        "auth": "OPERATOR_WRITE_KEY",
        "reason": reason.strip(),
        "revoked_approval": prior,
    })
    await _persist_operator_state()
    return {"ok": True, "action": "RISK_APPROVAL_REVOKED",
            "risk_approval_status": _operator_state["risk_approval_status"],
            "risk_approval": None,
            "persistence_ok": _operator_state["persistence_ok"]}


@api_router.post("/operator/risk-approval/approve", tags=["operator"])
async def operator_risk_approval_approve(
        request: Request,
        x_api_key: Optional[str] = Header(
            default=None, alias="X-API-Key")) -> Dict[str, Any]:
    """Grant the operational risk approval the paper bridge's
    step-4c gate requires: PAPER · Strategy B · founder-approved
    Nov 21, 2026 paper profile · single session, expiring at the
    session's 16:00 ET end. Body: {actor, basis, expires_at?}."""
    return await _risk_approval_action("approve", request, x_api_key)


@api_router.post("/operator/risk-approval/revoke", tags=["operator"])
async def operator_risk_approval_revoke(
        request: Request,
        x_api_key: Optional[str] = Header(
            default=None, alias="X-API-Key")) -> Dict[str, Any]:
    """Revoke the operational risk approval, returning the operator
    state to UNAPPROVED. Body: {actor, reason}."""
    return await _risk_approval_action("revoke", request, x_api_key)


@api_router.get("/operator/journal", tags=["operator"], dependencies=[Depends(_require_admin)])
async def operator_journal(
    limit: int = 20,
    skip: int = 0,
    action: Optional[str] = None,
    since: Optional[str] = None,  # ISO timestamp
) -> Dict[str, Any]:
    """Paginated operator order journal. Admin-only (Dec 19, 2026
    security close-out): X-API-Key or an admin session, via
    _require_admin. Unauthenticated reads are rejected."""
    query: Dict[str, Any] = {}
    if action:
        query["action"] = action.upper()
    if since:
        query["ts"] = {"$gte": since}
    total = await db.operator_orders.count_documents(query)
    rows = (
        await db.operator_orders
        .find(query, {"_id": 0})
        .sort("ts", -1)
        .skip(skip)
        .limit(limit)
        .to_list(length=limit)
    )
    return {"entries": rows, "total": total, "limit": limit, "skip": skip}


# ============== AFFILIATE CLICK TRACKING (Revenue) ==============

@api_router.get("/r/{partner}")
async def affiliate_redirect(partner: str, request: Request, src: Optional[str] = None):
    """Logs an outbound affiliate click then 302-redirects to the partner URL.

    URL format: /api/r/{partner}?src={cta_id}
    partner: ninjatrader | tradingview | gpay | discord
    """
    partner_key = partner.lower().strip()
    target = AFFILIATE_URLS.get(partner_key)
    if not target:
        raise HTTPException(status_code=404, detail=f"Unknown partner: {partner}")

    try:
        await db.affiliate_clicks.insert_one({
            "id": str(uuid.uuid4()),
            "partner": partner_key,
            "src": (src or "unknown")[:64],
            "referrer": (request.headers.get("referer") or "")[:256],
            "ua": (request.headers.get("user-agent") or "")[:256],
            "ip_hash": hashlib.sha256(
                (request.client.host if request.client else "0.0.0.0").encode()
            ).hexdigest()[:16],
            "ts": datetime.now(timezone.utc).isoformat(),
        })
    except Exception as e:
        logger.warning(f"affiliate_clicks insert failed: {e}")

    return RedirectResponse(url=target, status_code=302)


@api_router.get("/admin/clicks", tags=["admin"], dependencies=[Depends(_require_admin)])
async def affiliate_click_stats() -> Dict[str, Any]:
    """Aggregated click stats per partner + src (for the admin revenue card)."""
    pipeline = [
        {"$group": {
            "_id": {"partner": "$partner", "src": "$src"},
            "clicks": {"$sum": 1},
            "last_click": {"$max": "$ts"},
        }},
        {"$sort": {"clicks": -1}},
        {"$limit": 100},
    ]
    rows = await db.affiliate_clicks.aggregate(pipeline).to_list(length=100)
    totals_pipeline = [
        {"$group": {"_id": "$partner", "clicks": {"$sum": 1}}},
        {"$sort": {"clicks": -1}},
    ]
    totals = await db.affiliate_clicks.aggregate(totals_pipeline).to_list(length=50)
    grand_total = await db.affiliate_clicks.count_documents({})

    return {
        "total_clicks": grand_total,
        "by_partner": [{"partner": t["_id"], "clicks": t["clicks"]} for t in totals],
        "by_partner_src": [
            {
                "partner": r["_id"]["partner"],
                "src": r["_id"]["src"],
                "clicks": r["clicks"],
                "last_click": r["last_click"],
            }
            for r in rows
        ],
        "partner_urls": AFFILIATE_URLS,
    }


# Include the router in the main app
api_router.include_router(ati.build_ati_router(db, require_write_key))
api_router.include_router(proof.build_proof_router(db, require_write_key))
api_router.include_router(auth_module.build_auth_router(db))
api_router.include_router(analytics.build_analytics_router(db))
api_router.include_router(pnl_journal.build_pnl_journal_router(db, auth_module.get_current_user))
# Student isolation PR B (Dec 19, 2026): isolated per-student training
# ledger at /api/training/* — session-scoped, simulated 1 MNQ,
# $369/$600 caps, server-price fills. No operator state, no
# arm/flatten/kill path exists in this router; students never reach
# the operator ExecutionPanel controls (frontend role gate + the
# existing write-key gate on /operator/* writes).
import student_training as _student_training  # noqa: E402


async def _training_price():
    return get_last_mnq().get("price") or (await refresh_mnq()).get("price") or None


api_router.include_router(_student_training.build_student_training_router(
    db, auth_module.get_current_user, _training_price))
# Paper bridge status surface (Phase 2 paper-readiness mission, Stage 3):
# read-only joined-chain status at /api/paper-bridge/status. The bridge
# module imports server lazily inside its own functions, so including
# this router here creates no import cycle.
import paper_bridge_api as _paper_bridge_api  # noqa: E402
api_router.include_router(_paper_bridge_api.build_paper_bridge_router())
# Gamma context (PR #59 module, wired Dec 17): read-only supporting
# context at /api/gamma-context + /api/gamma-context/brief (7:30 AM ET).
# trade_permission always False; honest NO_DATA if CBOE blocks.
import gamma_api as _gamma_api  # noqa: E402
api_router.include_router(_gamma_api.build_gamma_router())
# Agent context (Dec 17, 2026): wires merged-but-inert A2/A4/A5/A7/A8/A9
# into one read-only evidence surface at /api/agent-context.
# Supporting only; trade_permission always False; paper rules untouched.
import agent_context_api as _agent_context_api  # noqa: E402
api_router.include_router(_agent_context_api.build_agent_context_router())
# Trader Intelligence (Dec 19, 2026, founder two-intelligences): the
# dashboard Trader slot. Read-only Q&A grounded in agent-context /
# signed reports / gamma / paper journal / operator state. AI only via
# keys already in this backend's env (Analyst OpenAI/OpenRouter, else
# gated Copilot providers); otherwise labeled SCRIPTED/CONTEXT. No
# arm/flatten/order/risk-approval path exists in this router.
import trader_intelligence as _trader_intel  # noqa: E402


async def _trader_context():
    return await _trader_intel.assemble_context(await _copilot_context())


async def _trader_ai(system, user, lang):
    import asyncio as _asyncio

    import analyst_ai as _analyst_ai
    result = await _asyncio.to_thread(_analyst_ai.chat_text, system, user)
    if result:
        return result
    if copilot_enabled() and (os.environ.get("EMERGENT_LLM_KEY")
                               or os.environ.get("XAI_API_KEY")):
        provider = "grok" if os.environ.get("XAI_API_KEY") else "gpt"
        model = "grok-4.6" if provider == "grok" else "gpt-5.4"
        parts = []
        async for chunk in _copilot_stream(provider, model, system, user,
                                           "trader-intelligence"):
            if isinstance(chunk, str):
                parts.append(chunk)
        text = "".join(parts).strip()
        if text:
            return text, f"AI_COPILOT_{provider.upper()}"
    return None


# GATEWAY_ENABLED default-off (Dec 19 amendments): until the founder
# enables it on the backend host, these routes are absent and the
# dashboard Trader slot serves labeled SCRIPTED/CONTEXT from the
# existing read surfaces. No write tools exist either way.
if _trader_intel.gateway_enabled():
    api_router.include_router(_trader_intel.build_trader_router(
        db, auth_module.get_current_user, _trader_context, _trader_ai, logger))
else:
    logger.info("Trader Intelligence gateway disabled "
                "(GATEWAY_ENABLED unset/off); frontend SCRIPTED/CONTEXT "
                "fallback over existing read surfaces")
import e2e_proof as _e2e_proof  # noqa: E402
api_router.include_router(_e2e_proof.build_e2e_proof_router())
# Stage 1 shadow mode (Dec 4, 2026): the host agent's key-guarded
# surface — pending intents, single-use consumption, outcome ingest,
# and the shadow journal. Flag-gated by SHADOW_MODE_ENABLED (default
# OFF); see shadow_api.py / shadow_mode.py.
import shadow_api as _shadow_api  # noqa: E402
api_router.include_router(_shadow_api.build_shadow_router(require_write_key))
# Intelligence Layer Step 3 (Dec 7, 2026): the recognition shadow read
# surface — same operator key guard, read-only. Flag-gated by
# RECOGNITION_SHADOW_ENABLED (default OFF); see
# intelligence_layer/live_runner.py and shadow_api.py.
api_router.include_router(_shadow_api.build_recognition_router(require_write_key))
# Phase 2 pipeline ingest (Nov 28, 2026): the env-flagged wire from the
# TradingView webhook route to the SignalPipeline -> Analyst -> bridge
# chain. Default OFF; see pipeline_ingest.py for the contract.
import pipeline_ingest as _pipeline_ingest  # noqa: E402
@api_router.post("/signals/daily-recap", tags=["admin"])
async def trigger_daily_recap(request: Request) -> Dict[str, Any]:
    actor = await auth_module.get_current_user(request, db)
    if actor.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    return await send_daily_recap(force=True)


app.include_router(api_router)


@app.on_event("startup")
async def seed_auth() -> None:
    await auth_module.seed_admin(db)
    await _hydrate_operator_state()
    saved = await db.settings.find_one({"_id": "signal_engine"})
    if saved:
        signal_engine_state["session_filter"] = saved.get("session_filter", signal_engine_state["session_filter"])
        signal_engine_state["globex"] = saved.get("globex", signal_engine_state["globex"])
        signal_engine_state["aggressive"] = saved.get("aggressive", signal_engine_state["aggressive"])
    await db.users.create_index("email", unique=True)
    await db.user_sessions.create_index("session_token")
    await db.login_attempts.create_index("identifier")
    await pnl_journal.ensure_indexes(db)
    try:
        await notifications.MongoDeliveryStore(db).ensure_indexes()
    except Exception:
        logger.warning("alert_deliveries index setup skipped")
    await db.analytics_visits.create_index([("visitor_id", 1), ("path", 1), ("date", 1)], unique=True)
    await purge_stale_market_data()
    # (startup PAPER test punches removed — no auto-generated signals)
    _asyncio.create_task(signal_resolver_loop())
    _asyncio.create_task(live_signal_engine_loop())
    _asyncio.create_task(configured_alert_engine_loop())
    _asyncio.create_task(daily_recap_loop())
    _asyncio.create_task(paper_bridge_time_exit_loop())
    _asyncio.create_task(paper_exit_monitor_loop())
    _asyncio.create_task(recognition_shadow_loop())




# ---- Cross-worker lease for the configured-alert engine -----------------------
# Every worker process runs configured_alert_engine_loop; without coordination
# they all evaluate (and can all fire) on the same tick. A single lease document
# in Mongo elects one runner per cycle; the lease expires so a dead worker's
# lock never wedges the engine.
_ALERT_ENGINE_OWNER = uuid.uuid4().hex
_ALERT_ENGINE_LOCK_ID = "configured_alert_engine"
_ALERT_ENGINE_LEASE_TTL_SECONDS = 90


async def try_acquire_lease(collection: Any, lock_id: str, owner: str, now: datetime, ttl_seconds: int) -> bool:
    """Atomically acquire or renew the lease `lock_id` for `owner`.

    Succeeds when no lock document exists (insert wins the race), when the stored
    lease has expired (atomic compare-and-update takes it over), or when `owner`
    already holds it (renewal extends expires_at). Returns False when another
    owner holds an unexpired lease. Uses only find_one_and_update / insert_one so
    tests can back it with a fake collection.
    """
    expires_at = now + timedelta(seconds=ttl_seconds)
    updated = await collection.find_one_and_update(
        {"_id": lock_id, "$or": [{"owner": owner}, {"expires_at": {"$lte": now}}]},
        {"$set": {"owner": owner, "expires_at": expires_at, "acquired_at": now}},
    )
    if updated is not None:
        return True
    try:
        await collection.insert_one({
            "_id": lock_id,
            "owner": owner,
            "expires_at": expires_at,
            "acquired_at": now,
        })
        return True
    except Exception as exc:  # DuplicateKeyError: another worker holds the lease
        if type(exc).__name__ in {"DuplicateKeyError", "BulkWriteError"}:
            return False
        raise


async def configured_alert_engine_loop() -> None:
    """Evaluate Alerts-panel rules and (when parameters are approved) Strategy A/B. Alerts only."""
    await _asyncio.sleep(25)
    while True:
        try:
            await evaluate_configured_alerts()
        except Exception as e:
            logger.error(f"Configured alert engine error: {e}")
        await _asyncio.sleep(60)


async def evaluate_configured_alerts() -> Dict[str, Any]:
    """Run panel + Strategy A/B evaluators. Never places an order. Never invents PENDING parameters."""
    # Single-runner: only the worker holding the lease evaluates this cycle.
    lease_ok = await try_acquire_lease(
        db.engine_locks,
        _ALERT_ENGINE_LOCK_ID,
        _ALERT_ENGINE_OWNER,
        datetime.now(timezone.utc),
        _ALERT_ENGINE_LEASE_TTL_SECONDS,
    )
    if not lease_ok:
        logger.info("Configured alert engine: skipped run — another worker holds the lease")
        return {"fired": 0, "strategy_a": "WAIT", "strategy_b": "WAIT", "skipped_reason": "lease_held_by_another_worker"}
    from market_feed import get_history_bars, get_last, get_bars
    snap = get_last() or {}
    if snap.get("source", "").startswith("yahoo") or not snap.get("data_label"):
        snap["data_label"] = "delayed"
    # Timestamp gate: never evaluate on missing, malformed, stale, or future-dated data.
    fresh, fresh_reason = strategy_engine.snapshot_freshness(snap)
    if not fresh:
        logger.warning(f"Configured alert evaluation WAIT: {fresh_reason}")
        return {"fired": 0, "strategy_a": "WAIT", "strategy_b": "WAIT", "wait_reason": fresh_reason}
    bars = get_bars()
    fired: List[Dict[str, Any]] = []

    panel = await db.alerts.find({"triggered": {"$ne": True}}, {"_id": 0}).to_list(100)
    for alert in panel:
        result = strategy_engine.evaluate_panel_alert(alert, snap)
        if result.get("fire"):
            delivered = await _emit_practice_alert(result, snap)
            if delivered:
                await db.alerts.update_one({"id": alert["id"]}, {"$set": {"triggered": True, "triggered_at": datetime.now(timezone.utc).isoformat()}})
            fired.append(result)

    # Strategy B range must be supplied in settings; never inferred.
    b_cfg = await db.settings.find_one({"_id": "strategy_b_range"}, {"_id": 0}) or {}
    b_result = strategy_engine.evaluate_strategy_b(
        bars,
        range_high=b_cfg.get("range_high"),
        range_low=b_cfg.get("range_low"),
        risk_limit_dollars=b_cfg.get("risk_limit_dollars"),
        exit_conditions=b_cfg.get("exit_conditions"),
        snapshot=snap,
        history_bars=get_history_bars(),
    )
    if b_result.get("fire"):
        await _emit_practice_alert(b_result, snap)
        fired.append(b_result)

    a_cfg = await db.settings.find_one({"_id": "strategy_a_location"}, {"_id": 0}) or {}
    a_result = strategy_engine.evaluate_strategy_a(
        bars,
        center=float(a_cfg.get("center") or 0),
        es_aligned=a_cfg.get("es_aligned"),
        snapshot=snap,
        params={"max_risk_points": a_cfg.get("max_risk_points")} if a_cfg.get("max_risk_points") is not None else None,
    )
    if a_result.get("fire"):
        await _emit_practice_alert(a_result, snap)
        fired.append(a_result)

    await db.alert_events.insert_one({
        "id": str(uuid.uuid4()),
        "ts": datetime.now(timezone.utc).isoformat(),
        "fired_count": len(fired),
        "strategy_a_state": a_result.get("state"),
        "strategy_b_state": b_result.get("state"),
        "data_label": snap.get("data_label") or "delayed",
    })
    return {"fired": len(fired), "strategy_a": a_result.get("state"), "strategy_b": b_result.get("state")}


async def _emit_practice_alert(result: Dict[str, Any], snap: Dict[str, Any]) -> bool:
    """Notify only. Does not create a LIVE-badged punch or send a broker order."""
    as_of = None
    try:
        from market_feed import get_bars
        b = get_bars()
        if b and b[-1].get("time") is not None:
            as_of = datetime.fromtimestamp(int(b[-1]["time"]), tz=timezone.utc)
    except Exception:
        # Missing or unreadable bar time is stale (fail closed). Do not invent 'now'.
        as_of = None
    payload = {
        "strategy": result.get("strategy"),
        "instrument": result.get("instrument") or "MNQ",
        "timeframe": result.get("timeframe"),
        "direction": result.get("direction"),
        "trigger": result.get("trigger"),
        "data_label": result.get("data_label") or "delayed",
        "data_source": snap.get("source") or "yahoo:NQ=F",
        "as_of": as_of,
    }
    # Stable event identity: the same bar event re-evaluated next tick dedups;
    # a new bar is a new event. event_ts is the bar time already derived above.
    payload["alert_key"] = notifications.make_alert_key(
        strategy=str(payload["strategy"] or ""),
        instrument=str(payload["instrument"] or ""),
        timeframe=str(payload["timeframe"] or ""),
        direction=str(payload["direction"] or ""),
        trigger=str(payload["trigger"] or ""),
        source=str(payload["data_source"] or ""),
        event_ts=as_of.isoformat() if as_of is not None else "",
    )
    out = await notifications.deliver_discord(payload, store=notifications.MongoDeliveryStore(db))
    await db.alert_events.insert_one({
        "id": str(uuid.uuid4()),
        "ts": datetime.now(timezone.utc).isoformat(),
        "kind": "emit",
        "strategy": result.get("strategy"),
        "direction": result.get("direction"),
        "delivery_status": out.get("status"),
        "fire": True,
        "order_placed": False,
    })
    return out.get("status") == "delivered"


@api_router.get("/alerts/engine-status", tags=["alerts"])
async def alerts_engine_status() -> Dict[str, Any]:
    """Config and evaluator status. Never includes webhook URLs or secrets."""
    status = strategy_engine.engine_status()
    status.update(notifications.discord_config_status())
    return status


async def live_signal_engine_loop() -> None:
    """Legacy EMA 9 / EMA 21 cross + VWAP on delayed Yahoo 1m bars. This is NOT Strategy A or Strategy B."""
    await _asyncio.sleep(20)  # let the feed warm up
    while True:
        try:
            await evaluate_live_signal()
        except Exception as e:
            logger.error(f"Live signal engine error: {e}")
        await _asyncio.sleep(60)


async def evaluate_live_signal() -> Optional[str]:
    def _no(reason: str) -> None:
        signal_engine_state["last_eval"] = {"time": datetime.now(timezone.utc).isoformat(), "reason": reason}
        logger.info(f"Engine no-trade: {reason}")
        return None

    if signal_engine_state.get("kill_switch"):
        return _no("kill switch active")
    # Session window: RTH 9:30-16:00 ET, or Globex hours with the
    # toggle/filter off. A closed market is closed in every mode --
    # stale Friday bars must never mint a weekend punch.
    _now = datetime.now(ET)
    if signal_engine_state["session_filter"] and not signal_engine_state["globex"]:
        if not market_calendar.ny_rth_open(_now):
            return _no("session closed — signals paused (RTH 9:30–16:00 ET)")
    elif not market_calendar.cme_globex_open(_now):
        return _no("session closed — signals paused (CME Globex closed)")
    if await db.signals.find_one({"status": "active"}, {"_id": 1}):
        return _no("an active signal already exists")
    cooldown = (datetime.now(timezone.utc) - timedelta(minutes=signal_engine_state["cooldown_min"])).isoformat()
    if await db.signals.find_one({"created_at": {"$gt": cooldown}}, {"_id": 1}):
        return _no(f"cooldown — last punch under {signal_engine_state['cooldown_min']}m ago")

    from market_feed import get_bars, refresh_bars_if_stale
    await refresh_bars_if_stale()
    bars = get_bars()
    agg = _aggregate_bars(bars, 60, 120) if bars else []
    # Freshness gate: the delayed tape legitimately lags ~10m; past
    # the 900s stale bound (market_feed.STALE_DELAY_SECONDS) the
    # last bar is history, not a signal. Missing bar time = stale.
    _last_bar_t = agg[-1].get("time") if agg else None
    _bar_age = (datetime.now(timezone.utc).timestamp() - _last_bar_t
                if isinstance(_last_bar_t, (int, float)) else None)
    if _bar_age is None or _bar_age > 900 or _bar_age < -120:
        return _no(f"stale/missing tape — last 1m bar age "
                   f"{'unknown' if _bar_age is None else f'{_bar_age:.0f}s'} "
                   f"(limit 900s); stale data never produces a signal")
    if len(agg) < 30:
        return _no(f"warming up — only {len(agg)} 1m candles buffered")

    closes = [k["close"] for k in agg]
    ema9 = _series_ema(closes, 9)
    ema21 = _series_ema(closes, 21)
    vwap = _series_vwap(agg)
    if len(ema9) < 2 or len(ema21) < 2 or not vwap:
        return _no("indicators not ready")
    e9_prev, e9_now = ema9[-2], ema9[-1]
    e21_prev, e21_now = ema21[-2], ema21[-1]
    if None in (e9_prev, e9_now, e21_prev, e21_now):
        return _no("indicators not ready")
    price, vw = closes[-1], vwap[-1]

    cross_up = e9_prev <= e21_prev and e9_now > e21_now
    cross_down = e9_prev >= e21_prev and e9_now < e21_now
    # Trend-pullback continuation: EMA stack intact, price dipped through EMA9 and reclaimed it
    prev_close = closes[-2]
    pullback_long = e9_now > e21_now and prev_close < e9_prev and price > e9_now and price > vw
    pullback_short = e9_now < e21_now and prev_close > e9_prev and price < e9_now and price < vw
    # Aggressive-mode setups: shallow EMA9 tag & hold, or VWAP reclaim inside an intact stack
    aggressive = bool(signal_engine_state.get("aggressive"))
    last_low, last_high = agg[-1]["low"], agg[-1]["high"]
    vw_prev = vwap[-2] if len(vwap) > 1 else None
    aggr_long = aggressive and e9_now > e21_now and price > vw and (
        (last_low <= e9_now and price > e9_now) or (vw_prev is not None and prev_close < vw_prev))
    aggr_short = aggressive and e9_now < e21_now and price < vw and (
        (last_high >= e9_now and price < e9_now) or (vw_prev is not None and prev_close > vw_prev))
    _long_setup = cross_up or pullback_long or aggr_long
    _short_setup = cross_down or pullback_short or aggr_short
    if _long_setup and _short_setup:
        return _no("conflicting long+short setups on last 1m bar — WAIT, never actionable")
    if _long_setup:
        side = "long"
        kind = "cross" if cross_up else "pullback" if pullback_long else "aggressive"
        setup = {"cross": "EMA9/21 bull cross", "pullback": "bull stack pullback reclaim (EMA9)",
                 "aggressive": "aggressive: bull stack EMA9 tag / VWAP reclaim"}[kind]
    elif _short_setup:
        side = "short"
        kind = "cross" if cross_down else "pullback" if pullback_short else "aggressive"
        setup = {"cross": "EMA9/21 bear cross", "pullback": "bear stack pullback reject (EMA9)",
                 "aggressive": "aggressive: bear stack EMA9 tag / VWAP reject"}[kind]
    else:
        spine = "above" if e9_now > e21_now else "below"
        mode = "aggressive" if aggressive else "strict"
        return _no(f"no qualifying setup on last 1m bar (EMA9 {spine} EMA21, {mode} mode, waiting)")
    if side == "long" and price <= vw:
        return _no("cross up but no VWAP reclaim (price below session VWAP)")
    if side == "short" and price >= vw:
        return _no("cross down but price above VWAP")

    # 5-minute bias: price must agree with EMA21 on 5m
    bias_ok = False
    agg5 = _aggregate_bars(bars, 300, 60)
    if len(agg5) >= 21:
        closes5 = [k["close"] for k in agg5]
        ema21_5 = _series_ema(closes5, 21)
        if ema21_5 and ema21_5[-1] is not None:
            if side == "long" and closes5[-1] < ema21_5[-1]:
                return _no("cross up but against 5m bias (below 5m EMA21)")
            if side == "short" and closes5[-1] > ema21_5[-1]:
                return _no("cross down but against 5m bias (above 5m EMA21)")
            bias_ok = True

    # RSI 14 as a condition — boosts confluence when it agrees
    gains = [max(closes[i] - closes[i - 1], 0) for i in range(len(closes) - 14, len(closes))]
    losses = [max(closes[i - 1] - closes[i], 0) for i in range(len(closes) - 14, len(closes))]
    avg_loss = sum(losses) / 14
    rsi = 100.0 if avg_loss == 0 else 100 - 100 / (1 + (sum(gains) / 14) / avg_loss)
    rsi_agrees = rsi > 50 if side == "long" else rsi < 50

    # Confidence: setup strength + RSI agreement + 5m bias alignment (cap 95)
    conf = 50 + {"cross": 20, "pullback": 15, "aggressive": 8}[kind]
    if rsi_agrees:
        conf += 10
    if (side == "long" and rsi > 60) or (side == "short" and rsi < 40):
        conf += 5
    if bias_ok:
        conf += 10
    conf = min(conf, 95)

    reason = f"{setup} + VWAP aligned + 5m bias OK (RSI {rsi:.0f})"
    result = await _create_punch(side, price, "1", "live_engine", "", reason, False, confidence=conf)
    if result["status"] != "created":
        return _no(result.get("reason", "duplicate"))
    signal_engine_state["last_eval"] = {"time": datetime.now(timezone.utc).isoformat(), "reason": f"PUNCH FIRED: {side.upper()} @ {price}"}
    logger.info(f"LIVE ENGINE SIGNAL: {side.upper()} MNQ @ {price} (rsi={rsi:.1f})")
    return result["signal_id"]


async def send_daily_recap(force: bool = False) -> Dict[str, Any]:
    """Nightly Discord summary: punches, wins, losses, net points for the ET day."""
    now_et = datetime.now(ET)
    day_start = now_et.replace(hour=0, minute=0, second=0, microsecond=0)
    start_iso = day_start.astimezone(timezone.utc).isoformat()
    sigs = await db.signals.find(
        {"created_at": {"$gte": start_iso}, "is_test": {"$ne": True}}, {"_id": 0}
    ).to_list(500)
    punches = [s for s in sigs if s.get("side") in ("long", "short")]
    holds = [s for s in sigs if s.get("side") == "hold"]
    wins = [s for s in punches if s.get("outcome") == "win"]
    losses = [s for s in punches if s.get("outcome") == "loss"]
    open_ = [s for s in punches if s.get("status") == "active"]
    net_pts = round(sum(s.get("pnl_points") or 0 for s in punches), 2)
    summary = {"date": now_et.strftime("%Y-%m-%d"), "punches": len(punches), "wins": len(wins),
               "losses": len(losses), "open": len(open_), "holds": len(holds), "net_points": net_pts}
    if not punches and not force:
        return {**summary, "posted": False}
    sign = "+" if net_pts >= 0 else ""
    notify.owner_alert(
        f"📊 Daily Recap — {now_et.strftime('%a %b %d')} · {sign}{net_pts} pts net",
        f"Punches: **{len(punches)}** · Wins: **{len(wins)}** ✅ · Losses: **{len(losses)}** 🛑\n"
        f"Still open: {len(open_)} · Holds: {len(holds)}\n"
        f"Net: **{sign}{net_pts} points** — every punch on the record.",
        3066993 if net_pts >= 0 else 15105570,
    )
    return {**summary, "posted": True}


async def paper_bridge_time_exit_loop() -> None:
    """Amendment A1 Mechanism 1 driver: tick the paper bridge's
    scheduled 16:00 ET time exit. The bridge is the process-wide
    singleton owned by paper_bridge_api (created once per process);
    each tick is a no-op unless a Strategy B position is open on its
    own session date at or past the deadline. The bridge's startup
    recovery pass (Mechanism 2) runs at its construction, before any
    tick can matter."""
    await _asyncio.sleep(20)  # let the feed warm up
    while True:
        try:
            bridge = _paper_bridge_api.get_bridge()
            await _asyncio.to_thread(bridge.tick_time_exit)
        except Exception as e:
            logger.error(f"Paper bridge time-exit error: {e}")
        await _asyncio.sleep(30)


async def paper_exit_monitor_loop() -> None:
    """Bracket-exit monitor (Dec 15, 2026 stop failure).

    Root cause: _check_bracket_exits was only invoked from the
    (now disabled, Dec 20 2026) TradingView PRICE webhook and at fill time. Canonical
    pipeline alerts (every minute) returned before that handling,
    and no background loop fed any price to the bridge — so a paper
    LONG (26469.5, stop 26412) sat open at market 26244 with
    unrealized $0. Pipeline ingest now feeds each record's price;
    this loop is the independent backstop: while a paper position
    is open, poll the (delayed, labeled) Yahoo tape every 30s and
    drive bridge.on_price so stop/target/time exits fire even if
    alerts stop. Flat = no tape writes. Paper only; no broker path.
    """
    await _asyncio.sleep(20)
    while True:
        try:
            if _operator_state["position"].get("side"):
                from market_feed import exit_monitor_price
                snap = await refresh_mnq()
                price = exit_monitor_price(snap)
                if price is not None:
                    bridge = _paper_bridge_api.get_bridge()
                    await _asyncio.to_thread(
                        bridge.on_price, price,
                        datetime.now(timezone.utc).isoformat())
        except Exception as e:
            logger.error(f"Paper exit monitor error: {e}")
        await _asyncio.sleep(30)


async def recognition_shadow_loop() -> None:
    """Intelligence Layer Step 3 driver: run the recognition shadow
    engine over the bars the paper system has recorded for the current
    session, once a minute. Flag-gated by RECOGNITION_SHADOW_ENABLED
    (default OFF): while the flag is off the loop constructs nothing
    and creates no file. The runner is idempotent (re-running the same
    bars journals no duplicates) and never raises; a shadow failure is
    logged here and can never reach the paper path. Each tick first
    refreshes the recorded bar buffer itself (staleness-aware and
    throttled in market_feed) — before the 2026-12-10 fix the loop
    only consumed the buffer, so collection silently depended on
    incidental consumers and journaled zero events across the
    Dec 8–9 sessions — and logs one summary line per tick, including
    zero-event ticks, so a live-but-empty loop is distinguishable
    from a dead one."""
    await _asyncio.sleep(25)  # let the feed warm up
    runner = None
    while True:
        try:
            from intelligence_layer import recognition as _recognition
            if not _recognition.recognition_enabled():
                runner = None  # drop any store handle while off
                await _asyncio.sleep(60)
                continue
            if runner is None:
                from intelligence_layer.live_runner import (
                    RecognitionLiveRunner)
                runner = RecognitionLiveRunner()
            from intelligence_layer.live_runner import run_shadow_tick
            from market_feed import get_bars, refresh_bars_if_stale
            await run_shadow_tick(runner, refresh_bars_if_stale,
                                  get_bars)
        except Exception as e:
            logger.error(f"Recognition shadow loop error: {e}")
            runner = None  # rebuild clean next tick; paper unaffected
        await _asyncio.sleep(60)


async def daily_recap_loop() -> None:
    """Fires the recap once per day at 17:00 ET (after RTH close + resolution)."""
    while True:
        try:
            now_et = datetime.now(ET)
            if now_et.hour == 17 and now_et.minute < 5:
                today = now_et.strftime("%Y-%m-%d")
                saved = await db.settings.find_one({"_id": "daily_recap"})
                if not saved or saved.get("last_sent") != today:
                    await send_daily_recap()
                    await db.settings.update_one(
                        {"_id": "daily_recap"}, {"$set": {"last_sent": today}}, upsert=True
                    )
                    logger.info("Daily recap sent")
        except Exception as e:
            logger.warning(f"daily recap loop error: {e}")
        await _asyncio.sleep(60)


async def signal_resolver_loop() -> None:
    """Auto-resolve active signals against the live MNQ price every 30s."""
    while True:
        try:
            await resolve_active_signals()
        except Exception as e:
            logger.error(f"Signal resolver error: {e}")
        await _asyncio.sleep(30)


async def resolve_active_signals() -> int:
    price = get_last_mnq().get("price") or (await refresh_mnq()).get("price")
    if not price:
        return 0
    resolved = 0
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    async for s in db.signals.find({"status": "active"}):
        entry, stop, tp1 = s.get("entry_price"), s.get("stop_loss"), s.get("tp1")
        if not all(isinstance(v, (int, float)) for v in (entry, stop, tp1)):
            continue
        long = s.get("side") == "long"
        update = None
        if (long and price >= tp1) or (not long and price <= tp1):
            pts = round((tp1 - entry) if long else (entry - tp1), 2)
            update = {"status": "hit_tp1", "outcome": "win", "pnl_points": pts}
        elif (long and price <= stop) or (not long and price >= stop):
            pts = round((stop - entry) if long else (entry - stop), 2)
            update = {"status": "stopped", "outcome": "loss", "pnl_points": pts}
        elif (s.get("created_at") or "") < cutoff:
            update = {"status": "expired"}
        if update:
            update["resolved_at"] = datetime.now(timezone.utc).isoformat()
            update["resolved_price"] = price
            await db.signals.update_one({"id": s["id"]}, {"$set": update})
            resolved += 1
            if not s.get("is_test"):
                side = (s.get("side") or "").upper()
                if update.get("outcome") == "win":
                    notify.owner_alert(
                        f"✅ WIN — {side} MNQ +{update['pnl_points']} pts",
                        f"Entry {entry} → TP1 {tp1} hit @ {price}\nAuto-resolved by the signal resolver.",
                        3066993,
                    )
                elif update.get("outcome") == "loss":
                    notify.owner_alert(
                        f"🛑 STOPPED — {side} MNQ {update['pnl_points']} pts",
                        f"Entry {entry} → stop {stop} hit @ {price}\nAuto-resolved by the signal resolver. Full transparency — every punch on record.",
                        15105570,
                    )
    if resolved:
        logger.info(f"Signal resolver: {resolved} signal(s) resolved at {price}")
    return resolved


async def purge_stale_market_data() -> None:
    """Idempotent self-heal: drop pre-live-feed junk so prod cleans itself on redeploy."""
    try:
        r1 = await db.signals.delete_many({"entry_price": {"$lt": 25000}})
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
        r2 = await db.signals.update_many(
            {"status": "active", "created_at": {"$lt": cutoff}}, {"$set": {"status": "expired"}}
        )
        r3 = await db.trades.delete_many({"symbol": {"$nin": ["MNQ"]}})
        r4 = await db.trades.delete_many({"entry_price": {"$lt": 25000}})
        r5 = await db.watchlist.delete_many({"symbol": {"$ne": "MNQ"}})
        r6 = await db.operator_orders.delete_many({"fill_price": {"$lt": 25000}})
        total = r1.deleted_count + r3.deleted_count + r4.deleted_count + r5.deleted_count + r6.deleted_count
        if total or r2.modified_count:
            logger.info(
                f"Stale-data purge: {r1.deleted_count} signals, {r2.modified_count} expired actives, "
                f"{r3.deleted_count + r4.deleted_count} trades, {r5.deleted_count} watchlist, {r6.deleted_count} orders"
            )
    except Exception as e:
        logger.error(f"Stale-data purge failed: {e}")


# CORS: set CORS_ORIGINS to a comma-separated list of exact origins (e.g. the
# Vercel production domain) and optionally CORS_ORIGIN_REGEX for Vercel preview
# URLs (e.g. ^https://mnq-scalp-stacks-[a-z0-9-]+\.vercel\.app$). Unset keeps
# the legacy '*' default for local dev only — always set it in production.
_cors_origins = [o.strip().rstrip('/') for o in os.environ.get('CORS_ORIGINS', '*').split(',') if o.strip()]
# Cloudflare Pages production frontend (Dec 19, 2026): always allow its exact
# origin in addition to CORS_ORIGINS, otherwise credentialed auth calls
# (POST /api/auth/session, /api/auth/login) fail CORS preflight from pages.dev.
_KNOWN_FRONTEND_ORIGINS = ['https://mnqscalpstacks--dashboard-emergent.pages.dev']
if '*' not in _cors_origins:
    _cors_origins = list(dict.fromkeys(_cors_origins + _KNOWN_FRONTEND_ORIGINS))
# Project-scoped Cloudflare Pages preview deployments for the same frontend.
_DEFAULT_CORS_ORIGIN_REGEX = r'^https://[a-z0-9-]+\.mnqscalpstacks--dashboard-emergent\.pages\.dev$'
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=_cors_origins or ['*'],
    allow_origin_regex=(os.environ.get('CORS_ORIGIN_REGEX', '').strip() or _DEFAULT_CORS_ORIGIN_REGEX),
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
