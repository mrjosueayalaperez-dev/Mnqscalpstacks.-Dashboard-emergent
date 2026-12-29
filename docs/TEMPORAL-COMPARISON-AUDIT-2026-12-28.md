# Priority 3 Temporal + Priority 4 three-way comparison — Dec 28, 2026

Paper only: 1 MNQ, $369/trade, −$600/day, Strategy B frozen. PR only;
no merge/deploy/arm/live/secrets/spend in this run. Live read-only GETs
Dec 28 ~5:39 PM ET against the Render backend (commit 9ddb4a9) +
source read at main f182286.

## Temporal state (verified live)

- `/api/e2e-proof`: proven **2/9**, verdict `IN_PROGRESS_NOT_100`.
  Temporal leg `CONFIGURED_NOT_PROVEN`: `temporal_enabled=true` on the
  API service, `worker_flag_on_this_service=false` (expected — worker
  is a separate service), heartbeat proof ts **2026-12-18T09:27Z**,
  age ~911,547s (~10.5 days), `fresh=false`.
- Correlation leg `OPEN`: verified 0, stamped-unverified 0,
  uncorrelated 198 of the 200-row journal window, `store_checked=false`,
  latest null. **0 correlated pairs.** No journal row carries a
  Temporal workflow/run stamp.
- Why: (1) correlation is default OFF and fail-closed without a
  persistent disk (`TEMPORAL_CORRELATION_DB_PATH` +
  `TEMPORAL_USAGE_STATE_PATH` on mounted storage; no disk = spending
  tap, not approved); (2) `start_correlation()` has **no caller** in
  the signal flow — the starter is library-only, so even with flags
  on, nothing would start a correlation workflow from a paper signal.
  Wiring that call site is a separate founder-approved change.
- Usage budget: estimate only. State is per-process memory unless
  `TEMPORAL_USAGE_STATE_PATH` points at persistent storage, so it
  resets on every restart (API restarted Dec 26) and the API/worker
  processes count separately. If neither
  `TEMPORAL_MONTHLY_ACTION_BUDGET` nor
  `TEMPORAL_ACTION_RATE_USD_PER_MILLION` is set, `action_budget=0`
  and the guard records but never blocks. Budget status is not
  exposed on any endpoint — console usage is the only truth.
  Credits are infrastructure, not trading capital.
- `TEMPORAL_ENABLED=true` on the API means TV webhook ingest routes
  through TvIngestWorkflow with **no local fallback** (503 when
  Temporal is unreachable). Signals health shows 55 processed since
  the Dec 26 restart, last Dec 28 21:32Z — consistent with the worker
  polling, but stale heartbeat proof cannot prove it. That ambiguity
  is the defect fixed below.
- e2e window artifact: simulated-fill / stop / target / time legs
  read the last 200 journal rows (all Dec 24 rejections), so they
  read OPEN despite 30 complete historical trades in the journal.
  Evidence fields disclose `in_window`; status alone understates
  history. Not changed here — semantics are a founder call.

## Defect fixed in this PR: heartbeat proof can never stay fresh

The only HeartbeatWorkflow starter was the manual one-shot CLI
(`temporal.start_heartbeat`). Nothing re-ran it, so proof went stale
Dec 18 and the <24h freshness rule could never pass again without a
human running the CLI daily.

Fix: worker self-heartbeat loop (`backend/temporal/heartbeat_loop.py`,
wired in `worker.py`). The worker starts a HeartbeatWorkflow through
Temporal at startup and every
`TEMPORAL_HEARTBEAT_INTERVAL_SECONDS` (default 6h, floor 5m, 0
disables). Proof is still written by the heartbeat activity executing
on the task queue — a fresh proof means the worker genuinely polled;
this process never writes the proof doc directly. Failures log and
retry next interval; proof staying stale is the honest signal. Each
heartbeat charges the usage-budget estimate. Takes effect only after
founder merge + worker deploy/restart (separate taps).

## Three-way comparison (TV Paper vs Sim101 vs Command Center)

Latest complete Command Center paper trade (journal seq 22153/22524):
LONG 1 MNQ entry 28169.50 Dec 23 9:51 PM ET, stop 28088.25,
TP1 28219.00, TP2 not recorded, TIME_EXIT 28191.75 Dec 24 4:00 AM ET,
realized +$44.50. Note: +$44.50 is exactly gross (22.25 pts × $2);
all 30 journal markers' P&L equals gross points — the $4 est. fees +
$1 est. slippage in the risk profile are **not deducted** from
realized P&L, and TP/SL exits fill exactly at the bracket price.
Sim101/TV P&L (net of commissions, real slippage) will differ by
design; comparison tolerance is $1.00, so expect REVIEW, not MATCH,
until fee treatment is decided.

| Field | Command Center journal | Sim101 | TradingView Paper |
|---|---|---|---|
| Position | flat qty 0 | flat (Dec 27 screenshot), bridge offline | flat, no orders (Dec 27) |
| Latest fill | BUY 28169.50 Dec 23 9:51 PM ET | none — never connected (`compiled=false, connected=false, bridge_online=false, heartbeat_age=null, dispatched=0`) | none known; route OFF, `armed=false, secret_configured=false, recent_alerts=[]` |
| Exit | TIME_EXIT 28191.75 Dec 24 4:00 AM ET | none | none |
| Stop / TP1 / TP2 | 28088.25 / 28219.00 / not recorded | none | none (manual mirror only; no inbound API) |
| P&L | +$44.50 gross, fees not deducted | $0 / no fills | no fills known |
| Fees / slippage | est. $4 + $1 in risk math only | n/a | n/a |
| Dec 27–28 trades | none (journal latest row Dec 24 1:16 PM ET rejection; 23,068 entries) | none | none |

**Verified complete paper trade across all three legs: NO.** One leg
(Command Center simulator) has complete trades; Sim101 has never
filled; TV Paper has no fills. Nothing to match — any MATCH today
would be manufactured.

Counter reconciliation: live risk `daily_pnl=$0` (current session,
approval expired Dec 28 4:00 AM ET) vs pnl-sessions
`bridge_risk_counter=+$97.50` (latest journal EXIT row's daily_pnl,
Dec 24 carry, labeled not-session-profit) vs journal-derived
Dec 27 overnight / Dec 28 day / calendar = 0 trades, $0. All three
are consistent once labeled; the $0 is not a lost +$97.50.

Feed: supplied tape last price 28247.25, source ts Dec 24 1:14 PM ET,
age ~361,538s, `stale=true`, `live_cme=false`, label "DELAYED ~1m"
understates actual staleness (honest `stale` flag present).

## Defects fixed in this PR: comparison could manufacture MATCH

`backend/paper_comparison.py` is library-only (no endpoint/UI caller)
and previously: (1) `tv_reference=None` produced no flag — dashboard +
Sim101 exact read MATCH with no TradingView leg; (2) missing Sim101
direction did not flag; (3) qty, exit_reason, timestamps, and fees
were not reconciled at all. Now MATCH requires all three legs, and
extended fields reconcile when either side supplies them (one-sided
presence flags REVIEW; timestamp tolerance 180s for delayed tape).

## Blockers / founder actions (unchanged gates)

1. Merge tap for this PR, then worker deploy/restart tap — only then
   does heartbeat proof refresh; verify `/api/e2e-proof` fresh=true.
2. Sim101: paste AddOn → F5 compile → handshake (compiled/connected
   true, live_orders false). No fills exist to compare until then.
3. TV Paper: manual mirror only; founder-observed entry/exit values
   are the TV leg. Secret/arm are separate founder taps.
4. Correlation: persistent disk (spending tap) + flags + wiring
   `start_correlation` into the signal flow (separate PR) before any
   pair can exist. LangGraph stays later/offline.
5. Fee treatment decision: deduct est. fees/slippage from journal
   realized P&L or label it gross everywhere.
