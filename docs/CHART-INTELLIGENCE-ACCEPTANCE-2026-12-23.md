# Chart Intelligence Acceptance — Dec 23, 2026

Founder clarification: entire chart environment explained from actual data;
entry/stop/TP1/TP2 separate; paper only; no merge/deploy/execution without approval.

## Chart-by-chart
| Chart | Feed class (honest) | TEACH |
|---|---|---|
| Main ES (above) | SPX500 CFD proxy — NOT CME futures | what/current/why/agents/verdict/missing |
| ES card / MES card | SPX500 CFD proxy; live CME link-out only | divergence warning role |
| Native 1m ENTRY / 5m BIAS / 15m RANGE | Delayed Yahoo supplied tape — NOT real-time | trigger/bias/boundaries, 15-5-1 agreement |
| Order-flow view | ESTIMATED bar volume | footprint/delta/absorption = missing feed |
| DOM ladder | Missing licensed depth; estimated | A3 ESTIMATED, cannot validate absorption |
| Trade setup entry/stop/TP1/TP2 | Delayed tape, DISPLAY-ONLY punch | separate visualization, 1 MNQ $369 |

## Indicators taught EN/ES
Candlesticks, EMA8 blue, EMA21 white, VWAP red, volume, structure, swing
INNER/OUTER, trend, EST bubbles, candle-size confirmation. Footprint, delta,
absorption, true DOM teach only with a connected real feed flag; otherwise
the missing feed is named. Nothing fabricated: absent price/agent/gate data
renders "unavailable / WITHHOLDS — WAIT".

## Freshness
Every TEACH output carries instrument, price (if supplied), feed class,
timestamp and age. Proxy/delayed can never classify as real-time CME
(`classifyFeed` + tests).

## Sync
`serializeChartState/mergeChartState` allowlist (interval, indicators,
teachChartId, lang) for desktop/Android cross-device prefs; strategy/risk/
permission keys stripped. Wiring into cross-device store = follow-up.

## Status
BUILT yes · TESTED unit 7/7 node --test · DEPLOYED no · OPERATIONAL no change ·
VALIDATED no (founder device screenshots owed; JSX render not run in this env).
Paper only, $369/-$600 unchanged, no execution path added.
