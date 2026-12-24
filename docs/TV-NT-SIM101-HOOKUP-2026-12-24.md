# TradingView + NinjaTrader Sim101 hookup — Dec 24, 2026

Paper only. `canPlaceOrders=false`. No live / Apex / Tradovate.
Market Thu Dec 24, 2026 early close 1:15 PM ET; paper skipped Dec 24 by
founder ruling — **do not arm today unless Josue explicitly overrides**.
Next scheduled arm Dec 27, 2026 6:05 PM ET.

## Ready (Muse side, verified read-only Dec 24 ~4:49 AM ET)
- Backend deployed `f83475a`: PAPER, flat qty 0, delayed ~1m, `live_cme=false`,
  1 MNQ $369 / -$600, NinjaTrader `{account: Sim101, compiled:false,
  connected:false, live_orders:false}`.
- TradingView: human-read only. PR #119 webhook BUY/SELL/CLOSE = HTTP 410,
  auto-execution stays disabled. TV CME subscription = founder eyes only,
  never ingested (Terms display-only). TV prices enter comparison only as
  founder-observed reference, labeled.
- Sim101 adapter #121 + host $600 guard #124 + AddOn
  `stage1/ninjatrader_addon/ShadowExecutionAddOn.cs` (Sim101 compile-time
  constant, wrong-account refused, OCO stop/target, 15:40 ET backstop).
- Comparison harness `backend/paper_comparison.py`: dashboard journal vs
  Sim101 fills vs TV reference — entry/exit diff in ticks, stop/TP1 mismatch
  flags, P&L diff, TP2-not-recorded flag (never invented), wrong-account
  refusal, EN/ES signal-alert payload per trade (delivery owned by the
  signal-alerts work; payload defined here to avoid duplication).

## Founder-hands Windows checklist (one tap at a time, walk live)
1. Confirm NinjaTrader 8 desktop installed on Windows. Reply yes/no.
2. Copy `ShadowExecutionAddOn.cs` to
   `Documents\NinjaTrader 8\bin\Custom\AddOns\`.
3. Open NinjaTrader 8 → New → NinjaScript Editor → open the AddOn → Compile (F5).
4. Screenshot any compile errors; send to Muse. Do not edit code.
5. Confirm account selector shows **Sim101**, flat, no working orders.
6. Set front-month MNQ contract in `ShadowStage1` config; expired = refused.
7. Start host agent per `stage1/host_agent/README.md` (`--account Sim101`).
8. Muse verifies handshake read-only: compiled/connected flip true,
   live_orders stays false, wrong-account test refused.

## Test plan (after compile + handshake, separate founder tap to arm)
1. Shadow first: dashboard paper trades, Sim101 mirrors, no dashboard change.
2. Each trade: signal alert to Josue (qualified/executed/exited/rejected).
3. Reconcile per trade: entry/stop/TP1/exit/P&L dashboard vs Sim101 vs
   founder TV reference; flag >2 tick entry/exit diff or any stop mismatch.
4. Flatten rules unchanged: day 3:30 PM / evening 4:00 AM ET, $369/-$600.
5. Zelator PASS/FAIL before any authority increase. Phase XIX not complete.

Rollback: delete branch pre-merge; revert merge commit post-merge.
