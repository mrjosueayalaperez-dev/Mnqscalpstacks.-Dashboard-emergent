# TradingView signal -> dashboard PAPER execution — Dec 28, 2026

Founder order Dec 28: "dashboard gets signals from TradingView AND
executes paper trades" (11m delayed Yahoo tape missed setups).
Paper only, 1 MNQ, $369/trade, -$600/day. No profit promise.

## What this PR changes
- `backend/tv_signal_execution.py` (new): qualified TV alert ->
  canonical Strategy B record (signal levels only) ->
  `PaperBridge.execute_record`. Fill = signal entry level,
  journaled SIMULATED. No TV price tape ingested (PRICE ingestion
  stays disabled #104; #119 410 route untouched).
- `backend/paper_bridge_api.py`: webhook executes on QUALIFIED
  BUY/SELL and reports the real outcome (`PAPER_EXECUTED` /
  bridge rejection reason) instead of gate-only placeholder.
- Gates unchanged, in order: secret fail-closed -> founder arm
  flag (default OFF) -> MNQ qty1/dedup/stale 120s/$369/-$600/flat
  -> Analyst -> kill/paused/one-position/$369 incl fees ->
  operational risk approval -> session window. Any gate can reject;
  every outcome journaled.
- CLOSE alerts: alert-only (exits = dashboard bracket at Pine
  stop/tp1 + time flatten). Exit timing still sees delayed tape.
- Honest limit: Pine signal is EMA8/EMA21+VWAP confirmed-bar cross,
  NOT the full 15m boundary+engulfing Strategy B rule.

## Josue setup (his hand, in order; secret never in chat)
1. Merge this PR (his tap), deploy backend.
2. Render > mnq-scalp-stacks-backend > Environment > Edit
   Environment Variables (black button): add
   `TV_PAPER_WEBHOOK_SECRET` = a long secret he invents. Save.
3. TradingView MNQ1! chart: Pine Editor > paste
   `pine/MQ_StrategyB_TV_Paper_Alert.pine`, replace every
   `FOUNDER_SETS_SECRET` with the same secret, Add to chart.
   Set Stop points so risk <= $369 incl fees (<= ~180 pts).
4. Alert (clock icon): condition = the strategy, "Order fills
   only", message `{{strategy.order.alert_message}}`, Webhook URL
   `https://mnq-scalp-stacks-backend.onrender.com/api/paper-bridge/tv-paper/webhook`,
   expiration Open-ended. Create.
5. Optional phone push: fresh Discord webhook ->
   `DISCORD_WEBHOOK_URL` on Render (rotate the exposed Dec 25 one).
6. ARM (separate tap, only when he orders): Render env
   `TV_PAPER_EXECUTION_ARMED=true` + paper risk approval for the
   session. Until then every signal rejects NOT_ARMED, journaled.
7. Verify: GET /api/paper-bridge/tv-paper/status shows
   secret_configured=true, armed as set; first signal appears in
   journal as EXECUTION or explicit REJECTION reason.

Rollback: revert merge; route returns to alert-only gate.
Tests: test_tv_signal_execution_dec28.py 7/7 (fake bridge).
