# Temporal Correlation — Operational Worker Wiring (Dec 24, 2026)

Paper only, shadow observe-only. No strategy/risk change ($369/trade,
-$600/day, 1 MNQ, 1 position untouched), no orders, no arming, no
spending. PR for founder tap; merge/deploy/activation are separate
explicit approvals. Builds on #154 (correlation module, merged).

## What was missing
`backend/temporal_correlation.py` existed but nothing operational
called it: the worker registered no correlation workflow/activity, no
starter captured a genuine run_id, and e2e-proof could read PROVEN
from a stamp with a fabricated/missing run_id (`run-1`).

## Wiring (all default OFF)
- `backend/temporal/correlation_core.py` — stdlib-only core:
  `observe_event` (validate → genuine-pair check → persist → journal),
  `CorrelationJournal` (append-once, bridge-journal row shape),
  `verify_against_store` (proof leg), `correlation_registration`.
- `backend/temporal/workflows/correlation.py` —
  `SignalCorrelationWorkflow`; persists only its own server-assigned
  `workflow.info().workflow_id/run_id`.
- `backend/temporal/activities/correlation.py` — idempotent activity
  writing the correlation store + journal (same SQLite DB).
- `backend/temporal/correlation_client.py` — starter: deterministic
  id `mnq-paper-<signal_id>`, REJECT_DUPLICATE + USE_EXISTING
  (duplicate delivery attaches to the original run, budget charged
  once), returns genuine `handle.run_id` or labels proof UNPROVEN.
- `backend/temporal/worker.py` — registers the workflow/activity
  only when `TEMPORAL_CORRELATION_ENABLED=true`; flag off = worker
  registration exactly as before. Worker still separately gated by
  `TEMPORAL_WORKER_ENABLED`.
- `backend/e2e_proof.py` — correlation leg now PROVEN only with
  deterministic workflow_id + genuine UUID run_id, cross-checked
  against the store when `TEMPORAL_CORRELATION_DB_PATH` points at an
  existing DB on that service. Fabricated/missing run_id = OPEN
  (`stamped_unverified_in_window`), never PROVEN.

## Duplicate / restart semantics
- Same signal again → `DUPLICATE_REJECTED`, original pair returned,
  no second journal row, no second execution.
- Different run_id for same signal → conflict rejection, original kept.
- Crash after REGISTERED → next observation with same run resumes
  (`RECOVERED`), journal append-once, then CORRELATED.
- DB lost (non-persistent disk) → Temporal REJECT_DUPLICATE still
  prevents re-execution server-side; proof reads OPEN, not PROVEN.
  Set `TEMPORAL_CORRELATION_DB_PATH` on a persistent disk before
  activation or accept OPEN proof after restarts.

## Journal compatibility
Correlation journal rows mirror bridge journal rows
(`{seq, signal_id, kind: TEMPORAL_CORRELATION, entry}` with stamp at
`entry.temporal.{workflow_id,run_id}`), so existing readers consume
them unchanged. The bridge journal itself is NOT written from the
worker (no interference with paper execution); stamping bridge rows
is a separate founder decision. Legacy rows stay UNCORRELATED.

## Activation (founder hands, after merge+deploy taps)
1. Worker service: `TEMPORAL_CORRELATION_DB_PATH` on persistent disk.
2. `TEMPORAL_CORRELATION_ENABLED=true` on worker + starter service.
3. Observe one paper signal; verify e2e-proof correlation leg shows
   the genuine pair and Temporal history shows the same run_id.
Until then: NOT operational, NOT proven — code only.


## Storage gate (Dec 24, 2026 evening — branch only, not enabled)

Founder check: no persistent disk appears attached to the Render
worker (`mnq-temporal-worker`), and `render.yaml` declares no disk
(worker is not a Blueprint service). Restart-safe storage is therefore
NOT proven; correlation stays OFF in production.

Fail-closed code on this branch: `TEMPORAL_CORRELATION_ENABLED=true`
alone does nothing. Registration, the starter client, and the activity
all require explicit absolute `TEMPORAL_CORRELATION_DB_PATH` and
`TEMPORAL_USAGE_STATE_PATH` whose parents exist, are writable, and sit
under a mounted volume (e.g. a Render disk at `/var/data`). The old
implicit `data/temporal_correlation.db` default is removed.
`TEMPORAL_CORRELATION_ALLOW_NONMOUNTED=true` is a local-test escape
only — never set it in production.

Activation sequence (separate founder taps, spending approval for any
disk): attach persistent disk to worker -> set both paths under its
mount -> set `TEMPORAL_CORRELATION_ENABLED=true` on worker + starter
-> observe one genuine paper signal -> verify workflow_id/run_id
against Temporal history. Until then proof is OPEN, no genuine
workflow/run ID claimed. Paper $369/-$600, shadow observe-only, no
broker access.
