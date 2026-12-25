# Market Regime Intelligence — Dec 25, 2026 (observe-only)

Extension of the Regime Director (#166, merged). One classification
coordinates all six panels; nothing here can trade.

- **A1 classification:** TREND / RANGE / BREAKOUT / REVERSAL, with
  CHOPPY and CONFLICT forcing WAIT (direction and display plan
  cleared). BREAKOUT = fresh 9:30 OR break confirmed by trend/EMA
  bias; REVERSAL = exhaustion fade confirmed by VWAP-band
  reject/reclaim or stretch; RANGE = balance/inside range.
- **Six-panel coordination:** ORB/Best NASDAQ, mean-reversion,
  hyperscalp (observation only — estimated delta/profile proxy),
  intelligence chart (supporting visual), VWAP bands (context, never
  a standalone entry), regime director. Each panel is PRIORITY /
  SUPPORTING / SUPPRESSED / OBSERVE_ONLY / CONTEXT with EN/ES reasons.
- **Active regime, key zones, display-only plan:** OR high/mid/low,
  mean-reversion zone + balance mid, POC/VAH/VAL proxies, VWAP ±1σ,
  top OR zones; entry/stop/target shown DISPLAY-ONLY from the
  prioritized panel, suppressed entirely in WAIT.
- **A8 validator:** fresh 9:30–9:45 ET opening range only (Sunday
  evening never reuses Friday's range), delayed tape labeled,
  stale-bar check, $369 display-risk flag; HOLD forces WAIT.
- **A9 compliance watch:** WATCH_ONLY, `trade_permission=false`,
  `canPlaceOrders=false`, `execution=NONE`.
- **Strategy B journal comparison:** current snapshot vs bounded
  `GET /api/paper-bridge/journal?limit=200` window — agreement /
  conflict / execution / rejection counts only. Snapshot-vs-journal
  is not a backtest, proves nothing about past regimes, and changes
  no Strategy B rule. Delayed tape labeled throughout.

Boundaries: Strategy B and $369/−$600 untouched, no backend change,
EN/ES, 60s poll, failure-isolated. No profit promises; heuristics
unvalidated live; device visual test owed after founder merge/deploy.
Before any execution use: clean forward paper results by regime with
realistic fills/costs/slippage/drawdown and untouched out-of-sample
periods.

## Market Structure Intelligence with memory (same PR, founder/Zelator)

Beside Strategy B observation only — never inside it. Swing highs/lows
(confirmed pivots, causal), S/R zones, developing range
(EXPANDING/CONTRACTING/DEVELOPING), real breakout vs false breakout
vs liquidity sweep, retests of VWAP / EMA21 (5m) / broken levels /
zones, room inside the outer VWAP bands (±2σ), mid-range breaks,
continuation pullbacks to EMA21/VWAP, next zone above/below with a
space check (points and $/contract vs the $369 display reference —
information only, sizes nothing).

Zone lifecycle memory — CREATED / TESTED / REJECTED / BROKEN /
RECLAIMED with timestamps — is **frontend local derivation only**,
recomputed each poll from the delayed candle window. **No backend
persistence is claimed**; events outside the window are not
remembered. A8 validates delayed/stale tape, causal swings, local
memory labeling, beside-Strategy-B boundary, and the execution gate:
execution only after founder approval + evidence, neither granted
here. EN/ES throughout.
