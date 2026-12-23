# Phase X — Predictive Intelligence & Market Simulation Engine (Dec 23, 2026)

First build: Market Scenario Engine. Proposed capability, not a completed
or independently validated one. Earlier phases still need integration
evidence and Zelator PASS/FAIL. Paper only: 1 MNQ, $369/trade, -$600 daily.
No automatic strategy changes, no unauthorized execution, founder controls
risk. Forecast is not a signal; `canPlaceOrders=false` throughout.

## Built in this PR
1. **Market Scenario Engine** — bullish/bearish/sideways for MNQ and ES from
   verified supplied structure (price, INNER/OUTER boundaries, timestamp,
   source). Trigger/invalidation levels come only from supplied boundaries;
   missing/unverified structure returns AWAITING_DATA. ES is
   monitor/teach-only without instrument-specific ES risk approval.
2. **Probability Intelligence** — scenario probabilities only with >=20
   verified outcomes, stated method, and counts for all three kinds;
   otherwise scenarios stay unweighted, no probability claimed.
3. **Virtual Trading Laboratory** — evaluates supplied simulated Strategy B
   decisions (thousands supported, capped at 100,000/run) across supplied
   conditions (volatility/reversal/losing-streak tags as supplied). No
   market data generated; over-$369 planned risk and missing provenance
   rejected. Net P&L, drawdown, worst losing streak, per-condition results;
   win rate only at n>=10.
4. **Three-Intelligence Collaboration** — Scout identifies, Analyst
   challenges, Guardian checks risk, simultaneously from supplied findings.
   Guardian blocks on cap/daily-limit/unverified evidence; outcome is a
   proposal for the founder, never an order.
5. **Predictive Chart Overlay** — forecast entry/stop/TP1/TP2/invalidation
   from a supplied setup only, labeled FORECAST — NOT A CONFIRMED SIGNAL.
   TP2 analytical/display-only, never invented when absent; far targets
   beyond 2x operative width flagged; confidence only when calibrated
   confidence is supplied.
6. **Intelligence Scoreboard** — accuracy, false positives, missed
   opportunities, target accuracy, risk compliance from verified outcomes
   only; rates only at n>=10, otherwise INSUFFICIENT_DATA.

Panel `ScenarioEnginePanel.js` (EN/ES, honest NO_*_SUPPLIED defaults) is
**not wired into Dashboard.js** in this PR; desktop layout, nine agents,
Teacher/Enforcer, and MNQ AI Connect are preserved untouched.

## Honest gaps
- Panel wiring + live structure/journal feed into scenarios/scoreboard.
- No historical dataset bundled or fabricated; calibration counts must come
  from verified replay/journal outcomes.
- Delayed Yahoo/supplied tape and SPX500 CFD proxy are labeled, never
  real-time CME; no ES tape connected, ES levels await ES feed/signal.
- Sim101 uncompiled; device acceptance owed; Zelator PASS/FAIL pending.

Status: BUILT · TESTED unit · MERGED no · DEPLOYED no · VALIDATED no.
Next: founder merge tap; deploy only after flat.
