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
