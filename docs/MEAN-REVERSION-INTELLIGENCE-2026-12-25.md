# M&Q Mean-Reversion Intelligence — Dec 25, 2026 (paper observe-only)

## Research summary (public sources only)
- QuantAlgo "NQ & ES Intraday Futures Strategy" is invite-only/premium;
  public description: intraday NQ/ES strategy that "fades stretched moves
  back toward balance" (Elite Mean Reversion). No proprietary code copied.
- Public worked example pattern: extended one-directional leg into
  supply/resistance, stall/rejection, fade toward middle of move /
  consolidation shelf; TP1 partial 50% + breakeven, TP2 shelf;
  invalidation = 15m close back beyond zone (reclaim = trend continuation).
- Related public concepts: VWAP stretch/extreme zones, volume-weighted
  z-score extremes, exhaustion (wick rejection, range contraction).

## Our own equivalent
- Balance anchors: session VWAP (TWAP fallback labeled), EMA21 (5m),
  balance mid = average of both. MNQ + ES, delayed 1m candles.
- Stretch: distance from VWAP in 5m ATR units; stretched >= 2 ATR.
- Zone: supply/demand swing cluster at session extreme.
- Exhaustion: rejection wick closing back out of zone, or range
  contraction + turn. States: BALANCED / WATCH_STRETCHED /
  EXHAUSTION_FADE_LONG|SHORT / INVALIDATED_TREND_CONTINUATION.
- DISPLAY-ONLY plan: entry, stop beyond zone, TP1 halfway to balance
  (50% partial + breakeven note), TP2 shelf/balance, risk $/contract
  (MNQ $2/pt, ES $50/pt), OVER $369 flag, invalidation close beyond zone.
- EN/ES panel under ORB zones, 60s poll, in-flight guard.

## Hard boundaries
Observe-only, can_place_orders=false, execution=NONE. No orders, no
Strategy B change, $369/-$600 untouched, no backend change, delayed
tape labeled. No profit promises; mean reversion can fail badly in
strong trends — invalidation state exists for that reason.

## Limitations
First-pass heuristics unvalidated live; delayed bars; VWAP depends on
volume in delayed feed (TWAP fallback labeled); device visual test owed
after merge/deploy taps.
