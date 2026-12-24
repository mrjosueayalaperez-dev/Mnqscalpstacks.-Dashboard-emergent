# Temporal Correlation — Phase II (Dec 24, 2026)
Paper only. No strategy/risk change, no orders, no arming. PR for founder tap; merge/deploy separate explicit approval.

## What
- `backend/temporal_correlation.py`: deterministic `workflow_id = mnq-paper-<signal_id>`; SQLite persistence of (signal_id, workflow_id, run_id, status); idempotent processing — duplicate after success rejected returning original pair, different run_id conflict rejected, WEBHOOK_FAILED retryable without a second correlation (restart/recovery).
- Validation: invalid signal/timestamp, stale >900s (Gate 2A threshold unchanged), future timestamp, incomplete candle — all rejected with reason, nothing correlated.
- Journal compatibility: `stamp_journal_entry` adds `temporal:{workflow_id,run_id}` preserving every legacy field; legacy rows without stamp read UNCORRELATED in e2e-proof, never backfilled/invented.
- `backend/e2e_proof.py`: read-only `temporal_correlation` leg in response (checklist/total unchanged); OPEN until a stamped row exists in window.

## Tests 8/8
Valid deterministic, invalid, duplicate + run conflict, stale, incomplete-candle, webhook-failure retry, restart-recovery + journal compat, e2e-proof leg (PROVEN stamped / OPEN legacy).

## Not claimed
Worker wiring to stamp live journal rows / start workflows is NOT in this diff — correlation core + read-only proof leg only. Temporal remains shadow observe-only; e2e 4/9 NOT_100 stands until founder merge/deploy and live stamped evidence.
