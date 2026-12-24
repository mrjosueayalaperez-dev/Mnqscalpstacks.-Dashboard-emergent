# Render stabilization — indexes + poll guards (Dec 24, 2026)

PAPER ONLY. No strategy/risk/P&L/order/arm/live change. Companion to
PR #155 (bounded journal windows) — disjoint files, no duplication.
Merge/deploy are separate founder taps; nothing here proves the OOM
cured until Render memory is observed after deploy.

## Evidence (live, read-only, Dec 24 ~21:00 UTC, sequential gentle probes)

Backend: single uvicorn worker (Procfile `--workers 1`), 512 MB,
sync FastAPI endpoints (default thread pool), no gzip middleware.

| Endpoint | Live time | Bytes | Pollers |
|---|---|---|---|
| `/api/health` | 0.40–0.45 s | 101 | — |
| `/api/paper-bridge/status` | 1.89–3.40 s | 133,812 | PaperBridgePanel 5 s, DomPanel 10 s, analyst hook 15 s, + one-shot panels |
| `/api/paper-bridge/journal?limit=50` | 0.41–0.44 s | 130,813 | one-shot (Connect/Phase11, limit 50–200) |
| `/api/paper-bridge/signal-alerts?limit=30` | 4.89 s, then 20.86 s | 11,292 | SignalAlertsPanel 30 s |
| `/api/paper-bridge/pnl-sessions` | 0.59–0.71 s | 1,398 | one-shot |
| `/api/paper-bridge/trade-markers?limit=12` | 0.41–0.50 s | 6,802 | one-shot |
| `/api/agent-context` | 1.69 s | 54,388 | one-shot |
| `/api/e2e-proof` | 1.41 s | 2,414 | one-shot |

Journal seq ≈ 23,068; records_journaled 22,590. Root-cause chain:
unbounded journal read+JSON-parse+redact per signal-alerts poll
(#155 bounds this) × several status pollers × `setInterval` with no
in-flight guard (a >5 s status read stacks concurrent duplicates)
× kind-filtered queries full-SCANning 22.5k rows (no `(kind, seq)`
index existed) × one worker / 512 MB. Established earlier Dec 24:
7 OOM kills 11:03–11:53 ET, CPU saturated.

## #155 sufficiency assessment

Necessary and correctly bounded (200/kind signal-alerts identical,
1,000/kind markers, 2,000 EXIT pnl, exact routine COUNT, disclosed
windows). Not sufficient alone: (1) its queries still SCAN without a
`(kind, seq)` index — rare-kind windows and the routine COUNT walk
the rejection flood; (2) it does not touch the 5 s/10 s/15 s status
poll stacking; (3) `status()` executions queries scan+sort.
Residual after both PRs: signal-alerts still JSON-evaluates
rejections for blocked-reason/routine-count (C-side, bounded rows
returned), status payload stays ~134 KB (50 full executions), no
response cache — deliberate: cache could mask risk/position truth.

## This change

- `backend/paper_bridge.py` `_init_schema`: idempotent indexes
  `idx_bridge_journal_kind_seq (kind, seq DESC)`,
  `idx_bridge_executions_strategy_updated`,
  `idx_bridge_executions_created`,
  `idx_bridge_executions_status_created`. No `json_extract`
  expression index — one malformed entry would fail index creation
  at bridge init (verified locally). Journal content/order/P&L
  unchanged; index build over ~23k rows measured ~0.15 s locally.
- Frontend in-flight guards (cadence unchanged when healthy):
  PaperBridgePanel (5 s status), DomPanel (10 s candles/status,
  300 s lines), SignalAlertsPanel (30 s), useAnalystPanelProps
  (15 s status). A slow read now skips ticks instead of stacking
  concurrent duplicate computations on the saturated backend.

## Benchmarks (local seeded journal, honest limits)

Seed: 22,830 journal rows (22,500 routine REJECTION, 150 EXECUTION,
150 EXIT, 30 blocked), ~2.6 KB entries, 2,000 executions. Entry
size is an approximation from the live `journal?limit=50` payload;
absolute numbers will differ in production — ratios are the signal.

| Read | Before | After |
|---|---|---|
| Old unbounded signal-alerts read+parse | 736 ms median, ~121 MB traced peak | — |
| #155 bounded queries, no index | 224 ms median | — |
| #155 bounded queries + these indexes | — | 143 ms median |
| status latest-50 executions query | 10.7 ms | 0.5 ms |

EXPLAIN: kind-window and executions queries go SCAN → SEARCH USING
INDEX. Tests: `backend/tests/test_render_stabilization_dec24.py`
4/4 (index idempotence incl. malformed row, query equivalence
indexed vs unindexed, EXPLAIN index use, poller guards present +
cadences unchanged).

## Still owed / blockers

- Merge + deploy taps (this PR and #155; order-independent, disjoint
  files), then Render memory/CPU observation — only that proves OOM
  cured.
- Consider later, separately approved: status payload trim/cache
  with truth disclosure, anyio thread-pool cap, gzip, agent-context
  (54 KB/1.7 s) profiling, plan upgrade (spend = founder decision).
