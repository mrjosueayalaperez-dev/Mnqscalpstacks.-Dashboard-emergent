# Temporal/Render audit — Dec 28, 2026 (paper only)

Paper only: 1 MNQ, $369/trade, -$600/day. No merge/deploy/arm/live/spend
in this PR; founder merge + separate backend AND worker deploy taps.

## Live evidence (read-only, Dec 28 ~5:44 PM ET)
- Backend `/api/deployment`: git_commit `9ddb4a95700db4b041684b65d947f4530c22fed0`
  (PR #176 merge, Dec 26), branch main, PAPER, $369/-$600, Sim101
  compiled=false connected=false live_orders=false.
- GitHub main at audit: `f182286` (PR #177), then `aad18bc1090bface7d18815efeca7da7bd92d1f8`
  (PR #178 merge) during the audit. Backend is therefore BEHIND main;
  #176 touched no Temporal files, so it did not itself sync backend/worker.
- `/api/health`: ok, PAPER, automation_paused=false, position_flat=true.
- `/api/e2e-proof`: proven 2/9 IN_PROGRESS_NOT_100. Temporal
  CONFIGURED_NOT_PROVEN: temporal_enabled=true, worker_flag_on_this_service=false,
  heartbeat proof 2026-12-18T09:27:31Z note=manual, fresh=false.
  Correlation OPEN: verified 0, uncorrelated 198, store_checked=false.
- `/api/agent-context`: paper_only, trade_permission=false, A1 ATTENTION
  (A8 UNVERIFIABLE, A9 UNSAFE-STATE), feed STALE delayed Yahoo NQ=F.

## Defects fixed here
1. Backend/worker commit sync was unprovable: heartbeat proof carried only
   host/ts/note, and e2e-proof read PROVEN on any fresh doc (manual starter,
   stale-commit worker). Proof now carries worker git_commit + genuine
   workflow_id/run_id from activity.info(); read_proof fresh=True only when
   <24h AND genuine UUID run_id AND worker commit == backend commit, with
   invalid_reasons otherwise.
2. `TEMPORAL_CORRELATION_ALLOW_NONMOUNTED=true` (local-test escape) was
   honored in production, defeating the mounted-disk gate. Now ignored on
   Render/production and reported as a blocker.

## Not fixed — blockers / founder taps
- Worker service is not in render.yaml (web only, autoDeploy=false, no disk);
  worker commit/deploy state has no endpoint evidence until this proof lands
  and both services deploy the same commit.
- PR #180 (51e33a5, open) self-heartbeat: budget.record runs AFTER
  execute_workflow with no budget.check first, so an exhausted budget still
  burns heartbeat actions; also based on f182286, behind aad18bc.
- Correlation: start_correlation() has no caller in signal flow; journal is a
  separate SQLite DB on the worker, bridge journal never stamped, and
  store_checked requires the DB path on the API service — a Render disk
  attaches to one service, so cross-service store check is structurally
  false. Restart-safe correlation needs the disk (spending tap) or a move
  to Mongo (shared store, like heartbeat proof).
- Usage budget: per-process estimate (API and worker count separately),
  resets on restart without TEMPORAL_USAGE_STATE_PATH on mounted storage,
  never blocks when no cap/rate env is set, not exposed on any endpoint.
- Restart recovery: Temporal workflows are durable server-side and the
  worker resumes polling; correlation/usage local state is not restart-safe
  without the disk. Operator/risk state persists via Mongo (server.py).

## Tests
Staged authored tests: test_temporal_sync_proof_dec28 9/9, py_compile OK.
Cloned repo code not executed; founder/CI repo-suite run owed.
