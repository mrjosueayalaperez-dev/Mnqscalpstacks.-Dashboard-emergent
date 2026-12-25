# ORB Zone Intelligence — Dec 25, 2026 (paper observe-only)

Founder tapped: build ORB zone panel, paper observe-only PR.
Inspiration: Trade with Pat 15-minute opening range (screenshot Dec 25)
+ founder zone intelligence directive same morning.

## What it does
- 9:30–9:45 ET opening range, wick-to-wick high/low/mid/width, MNQ + ES
  from the existing delayed `/api/operator/candles` endpoint (1m, count 900).
- Support/resistance zones clustered from OR boundaries/mid + confirmed
  5m swing highs/lows between range highs/lows; NEW / TESTED / RETESTED /
  BROKEN state, touch count, sources.
- Events: ORB break up/down (close beyond range), retest, mid-range break
  inside the range, trendline break (last two swing highs/lows), gap
  up/down, wide candle.
- DISPLAY-ONLY plan after a break: entry at OR boundary, stop at opposite
  boundary, TP1 = 1× width, TP2 = 2× width, risk $/1 contract
  (MNQ $2/pt, ES $50/pt) with OVER $369 flag.

## Hard boundaries
- Observe-only: `can_place_orders=false`, `execution=NONE`. No orders,
  no Strategy B change, $369/−$600 gates untouched, no backend change
  (client-side from existing endpoint, 60s poll, in-flight guard).
- Delayed tape labeled EN/ES. Not live CME. No profit promises.
- Overlap check: analyst swing/range detection exists server-side
  (analyst_intelligence) but no ORB/zone panel existed; this reuses the
  causal pivot idea client-side and duplicates no execution path.

## Limitations
- Zone/trendline rules are first-pass heuristics, unvalidated on live
  sessions; delayed bars can shift the opening range vs TradingView.
- Count=900 1m bars may not reach 9:30 ET late in the evening session;
  panel then honestly shows no opening range for that session.
- Device visual test owed after merge/deploy (separate founder taps).

## Best NASDAQ addition (Dec 25, same PR, observe-only)
Trade with Pat "Best NASDAQ Trading Strategy" intelligence added:
daily bias from OR break direction; EMA9/21 confirmation shown alongside
existing dashboard EMA8/21 (both displayed, Strategy B unchanged);
display entry levels break-retest / midline / FVG / supply-demand origin
zone; Fibonacci levels of the opening range; EN/ES checklist;
display-only stop opposite OR, TP1 1:1 partial + breakeven note,
TP2 1:2, $369 risk flag. Claimed high win rate labeled UNVERIFIED —
independent backtest did not hold up after costs. No profit promises.

Founder emphasis: intelligence must find the entry in the middle when
zones break — MID_ZONE_BREAK_ENTRY at the OR midline, explicitly labeled
EN/ES, with mid-zone retest confirmation state, display-only.
