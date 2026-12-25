# Visual Intelligence Chart Box — Dec 25, 2026

Founder ask: screenshot-style box on the dashboard ("super command center"
last touches). SVG chart, MNQ/ES toggle, EN/ES, 60s poll of existing
delayed `/api/operator/candles` (1m count=900, in-flight guard, no backend
change / OOM load).

Draws: candles; shaded 9:30–9:45 ET opening range (OR-H/OR-L/MID);
shaded support/resistance zones; trendlines (amber when broken);
MID-ZONE BREAK + ORB break/retest markers; entry/stop/TP1/TP2 box
(green reward / red risk, OVER $369 flag); mean-reversion balance line +
stretch ATR; big CHOPPY / TRENDING / BALANCE regime label
(efficiency ratio + midline crossings, heuristic).

Reuses `analyzeOrb` (#159) + `analyzeMeanReversion` (#160); new pure
geometry in `intelligenceChart.js`. Observe-only, DISPLAY-ONLY,
`can_place_orders=false`, `execution=NONE`, delayed tape labeled,
Strategy B and $369/−$600 untouched. No execution path.

Tests: `node --test frontend/tests/intelligenceChartDec25.test.js` 4/4.
Limitations: heuristics unvalidated live; delayed bars may differ from
TradingView; device visual test owed after merge/deploy taps.
