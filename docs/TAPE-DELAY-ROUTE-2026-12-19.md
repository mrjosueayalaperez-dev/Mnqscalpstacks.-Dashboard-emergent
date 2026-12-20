# Tape delay — SUPERSEDED Dec 20, 2026 (lawful-feed ruling)

**This document replaces the Dec 19 route. Do not follow the old Pine
"M&Q Tape PRICE" instructions; they are removed.**

Paper only. No purchase made or authorized by this document.

## Ruling

TradingView Terms §3 license charts, alerts, and webhooks for
**display only**. Non-display use — automated trading, price
referencing, algorithmic decision-making, machine-driven processes —
is prohibited, and third-party products facilitating it are forbidden.
Therefore a TradingView PRICE webhook must NOT feed the dashboard tape
or Strategy B, even paper, even with the founder's own CME
subscription. The subscription buys real-time data for the founder's
eyes, not for a machine.

Implemented Dec 20, 2026:

- `POST /api/signals/tradingview` with `action=PRICE` (after secret
  verification) logs the event and returns **410**; it never calls
  `set_live_price`, never upserts bars, never drives bracket exits.
- `market_feed.set_live_price` names its caller honestly
  (`supplied:paper-bridge`, future `massive:live`). Only licensed API
  sources (`LICENSED_REALTIME_SOURCES`) can label REAL-TIME;
  `tradingview:live` no longer exists as a tape source and
  `TV_DATA_MODE=realtime` grants nothing.
- If an "M&Q Tape PRICE" alert exists in the founder's TradingView
  account, pause/delete it. Do not create one.

## Current lawful tape

Yahoo NQ=F, ~10-minute delayed CME print, measured-delay labeled
(DELAYED ~Xm / STALE · age). Freshness gates fail closed past 900s.
Paper entries/exits lag the real market by ~10 minutes until a
licensed API feed lands; the label must keep saying DELAYED, never
live. The founder's TradingView chart (`CME_MINI:MNQ1!`, no "D"
badge = real-time for his eyes) is the human reference beside the
dashboard — no alert, no webhook URL, no secret entry for PRICE.

## Lawful real-time route (founder decision, not purchased)

Massive Futures Advanced individual (~$199/mo at Dec 20 audit;
Starter/Developer futures are 10m delayed — no gain over Yahoo).
Scaffold: `backend/massive_feed.py` — env-gated OFF
(`MASSIVE_FEED_ENABLED`, `MASSIVE_API_KEY` founder-hand in Render env
only), no key, no connection, `start()` refuses. Before any live use:
purchase + license check (individual = non-professional personal use;
student display/redistribution needs a commercial/display license),
WebSocket client with reconnect/backfill, front-month roll confirmed
from provider reference data, per-print timestamps, tests, PAPER flat
verification. Confirm current price/terms before any purchase.

## Still open (founder decision)

BUY/SELL/CLOSE webhook alerts can still reach paper auto-execution
paths. Same §3 question, broader: decide whether TV-alert
auto-execution is disabled too, keeping the receiver at most as a
human-read notification. Not changed by this patch.
