# A1 ATTENTION root cause — Dec 25, 2026
Live /api/agent-context: A1 ATTENTION, agents_attention =
A6 OK_DELAYED, A8 DISCREPANCY, A9 UNSAFE-STATE.
- A6 OK_DELAYED: director bug. Frontend HEALTHY already includes
  OK_DELAYED; backend OK_STATUSES did not. Fixed.
- A9 UNSAFE-STATE / escalation CRITICAL: supplied tape age 105511s
  STALE on CME Christmas closure, flat+paused. Now
  MARKET_CLOSED_STALE_EXPECTED (COMPLIANT, evidence DELAYED) only
  when CME closed AND flat AND paused; open/armed/position stays
  UNSAFE-STATE.
- A8 DISCREPANCY: real. 699 check records: 640 CONFIRMED,
  3 DISCREPANCY-classified (incl. cycle summary), 56 UNVERIFIABLE;
  cycle: 107 claims, 50 confirmed, 1 discrepancy, 56 unverifiable.
  Not 699 unverifiable. A1 stays ATTENTION for A8 — no fake green.
- A1 "unverifiable" on screen: director brief itself is UNSIGNED
  (no seed in runtime) and rolls up A8; not a separate failure.
Tests: backend/tests/test_a1_attention_dec25.py 5/5.
Observe-only; Strategy B $369/-$600 untouched; trade_permission false.
