# Signal Pipeline Acceptance — Dec 22, 2026

Founder-approved branch+PR package. Paper/SIM only. No merge, no deploy,
no broker, no live execution in this package.

Base: main `ebef3f2` (PR #119 TradingView display-only merged + deployed;
410 verified live Dec 22 ~3:45 PM ET with valid secret, flat unchanged).

## Seven SIM/PAPER scenarios

Suite: `backend/tests/test_signal_acceptance_dec22.py` (9 tests, plain
runner + pytest compatible, fixtures only, `order_created=False`
asserted throughout).

| # | Scenario | Evidence |
|---|----------|----------|
| 1 | Valid simulated signal end-to-end | LONG qualified record; one `signal_id`/`idempotency_key`/`source_event_id` traced receipt → journal → read-back; quantity None (signal != order) |
| 2 | Invalid webhook auth | Source-order pin: `_verify_webhook_secret` before PRICE 410, BUY/SELL/CLOSE 410, and pipeline ingest; unset secret 503, mismatch 401, `hmac.compare_digest`. Deployed-route TestClient evidence already in `test_lawful_feed_dec20.py` (bad secret 401 first) |
| 3 | Duplicate delivery | Second identical event -> DUPLICATE, created False, same signal_id, store count 1 |
| 4 | Stale / replayed | Stale -> NO_TRADE/STALE_DATA journaled; older candle after newer -> OUT_OF_ORDER audit, journal count unchanged |
| 5 | Incomplete candle | `candle_closed=False` -> OPEN_CANDLE, never qualifies |
| 6 | Webhook/persistence failure | Failing store -> `PipelinePersistenceError`, `persistence_status=PERSISTENCE_FAILED`, never silently dropped |
| 7 | Recovery after restart | New pipeline/store on same DB file -> duplicate still suppressed, same signal_id, count 1 |

## INNER / OUTER boundaries

- INNER: current-session completed 15m CLOSE range (`15m_close_range`).
- OUTER Mark 2: previous ET-day swing (`previous_day_swing`), must sit
  farther than inner to govern; no history -> outer None, never invented.
- TOP_LINE / BOTTOM_LINE agents report both lines.
- Acceptance test pins tier bases, outer farther than inner, agent set,
  and INNER governing at the inner line. OUTER governing is pinned in
  `test_swing_boundaries_dec22.py`.
- Honest gap: `setup_tier`/boundary agents were not visible in the last
  50 live journal entries checked Dec 22 ~4 PM ET. Outer tier is
  code-tested, not yet journal-proven live. Do not claim otherwise.

## MTF conformance

- Strategy B label: `15m confirmation / 5m bias / 1m entry`.
- R1 range supplied, R2 extreme not mid-range, R3 15m engulfing at
  boundary, R4 15m/5m/1m EMA21+VWAP supporting, R5 indicators supporting
  only, R6 structural stop + $369 cap, R7 exit defined, R8 no-chase,
  R9 stale-range halt. Rules evaluate progressively: an early WAIT
  carries only gates reached (e.g. R1/R2/R3/R9); qualified records carry
  R1-R7 PASS.
- Honest discrepancy: chart EMA8 blue is display/founder visual; engine
  EMA9 is context-only and never gates (A-2 interim, `bot_b.py`).
  Changing engine EMA period is a strategy change — founder decision,
  not done here.
- RSI14/VWAP/EMA21 are supporting only; none is a setup alone.

## Status separation

- BUILT: acceptance suite + this report (branch only).
- TESTED: 9/9 plain-runner locally against existing backend code
  (httpx stubbed locally only; not part of the package). Full pytest
  suite not run in this environment (no pytest/mongomock installed).
- DEPLOYED: No. Nothing in this package is deployed.
- OPERATIONAL: No change. Paper gates untouched: 1 MNQ, $369/-$600,
  broker disconnected, TradingView display-only.
- INDEPENDENTLY VALIDATED: No. Zelator/founder final test owed.

## Still owed (not claimed)

1. Deployed negative-auth/replay tests against Render (secret in-shell
   only, never chat) with event-ID correlation to dashboard.
2. Temporal event-to-workflow completion proof with same event ID.
3. Outer-tier `setup_tier` visible in live journal.
4. Founder/Zelator acceptance; merge/deploy only on founder approval.
