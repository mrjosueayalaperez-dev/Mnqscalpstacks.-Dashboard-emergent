# Bounded journal-window reads (Dec 24, 2026)

Paper only. No trading logic, strategy, risk ($369/−$600), arming,
orders, broker, Apex, Tradovate, or TradingView behavior changed.
Read-only surface only (`mode=ro` SQLite SELECTs, as before).

## Problem

`_journal_rows_by_kind` in `backend/paper_bridge_api.py` selected
**every** EXECUTION/EXIT/REJECTION row with no `LIMIT`, then
JSON-parsed and redacted each row per request. With the journal past
22,5xx rows (mostly routine `NOT_QUALIFIED` rejections),
`/signal-alerts` measured 4.4–5.8 s against health's 0.4–0.6 s
(Phase II, Dec 24), adding CPU/memory pressure on the 512 MB Render
backend (7 OOM restarts 11:03–11:53 AM ET Dec 24; this PR does not
by itself prove OOM is cured — that proof is post-merge/deploy
memory metrics).

## Fix

Bounded at the query level: newest N rows **per kind**
(`ORDER BY seq DESC LIMIT ?`), merged back into ascending seq order,
so caller order/dedup semantics are unchanged within the window.
Only window rows are parsed/redacted, however large the journal
grows.

| Caller | Window | Semantics |
|---|---|---|
| `/signal-alerts` | newest 200 EXECUTION + 200 EXIT + 200 blocked REJECTION (reason filtered in SQL via `json_extract`) | **Identical response**: alerts clamp to 200, so per-kind 200 provably contains every returnable alert; `routine_rejections_not_alerted` stays exact all-time via a row-free SQL `COUNT(*)` |
| `/trade-markers` | newest 1,000 EXECUTION + 1,000 EXIT | Capped marker list (≤200) unchanged; `markers_total`/complete counts are window-scoped, disclosed in additive `journal_window` field |
| `/pnl-sessions` | newest 2,000 EXIT | Day/overnight/calendar counters and bridge counter identical for dates inside the window (~200 days at ~10 exits/day); `exits_considered` window-scoped, disclosed in additive `journal_window` field |

Malformed-JSON rows are skipped exactly as before (`json_valid`
guard in SQL filters; parse-skip in Python). Missing DB/table still
reads as empty. Redaction unchanged.

## Honest limits

- Does not prove the OOM is cured. Other memory consumers may
  exist; proof is Render memory metrics after merge + deploy.
- No `(kind, seq)` index exists yet; SQLite scans the seq PK and
  stops at the limit, materializing only window rows. Adding the
  index in the bridge writer is a possible follow-up, deliberately
  not in this isolated PR.
- P&L/marker totals older than the window are no longer counted;
  the response discloses the window instead of silently truncating.
- Local latency sanity (22,500-row seeded journal): alerts read
  0.026 s vs 0.151 s unbounded locally; production numbers will
  differ and must be measured after deploy.

## Tests

`backend/tests/test_journal_window_dec24.py` — 7 tests: bounded
per-kind + order, SQL reason filter + exact routine count,
signal-alerts byte-identical to the unbounded oracle, pnl counters
+ disclosure, markers capped + disclosed, missing DB/empty kinds,
read-only file-hash proof. Existing signal-alerts and pnl-sessions
suites pass unchanged.
