# M&Q Hyperscalp Intelligence — Dec 25, 2026 (paper observe-only)

## Concept (public, own implementation)
Inspired by the public "choppy footprint / hyperscalp ES" concept
(FuturesAnalytica): in choppy conditions, trade only at defined levels
(profile edges), read absorption (effort without result), never scalp
the middle. No proprietary code/content copied.

## Our implementation
- Regime classifier CHOPPY / TREND / BALANCE from delayed 1m candles:
  efficiency ratio (net move / path) + EMA8/21 cross count, trend dir.
- Level-first profile: POC / VAH / VAL (70% value area) from
  volume-at-price PROXY (bar volume spread across traded bins); when
  volume is absent, TIME_AT_PRICE_PROXY_NO_VOLUME. NOT true
  footprint/TPO/DOM — labeled in panel and data.
- Levels: POC, VAH, VAL, VWAP (TWAP fallback labeled), session hi/lo.
  Nearest level + distance in ticks; tolerance from 1m ATR.
- Absorption proxy: recent volume >=1.4x average with <=0.8 ATR
  progress (effort, no result) -> buying/selling absorption proxy.
- Delta proxy: volume weighted by bar close-location, labeled
  ESTIMATED_NOT_TRUE_DELTA everywhere. Not bid/ask delta.
- NO LEVEL = NO TRADE: price in the middle (inside value area, not at
  a level) shows the warning and produces no plan.
- DISPLAY-ONLY scalp plan only at a level: fade edges in
  CHOPPY/BALANCE, with-trend pullback only in TREND; entry/stop/target
  in ticks and $, friction estimate (fees $4 RT + 1 tick slippage/side),
  breakeven ticks, net target $, OVER $369 flag, confirmation state.
- ES first + MNQ, EN/ES panel, 60s poll with in-flight guard.

## Hard boundaries
Observe-only, can_place_orders=false, execution=NONE. No orders, no
Strategy B change, $369/-$600 untouched, no backend change, delayed
tape labeled. Hyperscalping friction can erase small targets —
breakeven ticks shown for that reason. No profit promises.

## Limitations
First-pass heuristics unvalidated live; delayed bars; profile/delta/
absorption are proxies, not footprint/DOM truth (true footprint needs
licensed tick data, none bought); device visual test owed after
merge/deploy taps.
