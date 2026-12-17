# Temporal worker activation — founder checklist (paper only)

Status: **activation-ready, NOT activated.** `TEMPORAL_ENABLED=false` (API)
and `TEMPORAL_WORKER_ENABLED` unset (worker refuses to poll). Nothing in
this document merges, deploys, enables, purchases, or upgrades anything.
The founder merges the PR, does the taps below by hand, and flips the last
switch only after the heartbeat proof.

Rules that do not move:

- **Paper only.** `TvIngestWorkflow` ingests/displays signals and writes
  audit records. It never routes orders, never touches Apex/Tradovate,
  and the webhook secret never reaches the workflow.
- **The $150 is Temporal infrastructure credit, not trading capital.**
  No purchases, no plan upgrades. The usage-budget guard estimates
  consumption, alerts at 50/75/90% of the estimated monthly action
  budget, and refuses new workflow starts at 100% (API answers 503) so
  credits cannot silently run into a paid overage. Temporal's console
  meter is the truth; the guard is an early-warning estimate.
- **Secrets by founder hand only.** The API key is created in Temporal
  Cloud and pasted directly into Render. It never goes in chat, git,
  screenshots, or this repo. Same for `MONGO_URL` / `DB_NAME`.

## What is already built (verified in code)

| Piece | Where | Behaviour |
|---|---|---|
| Env checklist | `backend/temporal/activation.py` `validate_env()` | Cloud-shaped config (tmprl.cloud address or API key) must be complete: address with port, non-`default` namespace, `TEMPORAL_TLS=true`, API key or mTLS pair. Problems name variables, never values. |
| Worker gate | `backend/temporal/worker.py` | Refuses to poll unless `TEMPORAL_WORKER_ENABLED=true` and the checklist passes; logs namespace, task queue, identity, budget status. |
| API switch | `backend/temporal/ingest_client.py` | OFF unless `TEMPORAL_ENABLED=true`; duplicate TradingView deliveries attach to the original workflow id (no second insert, no second Discord message). |
| Budget guard | `temporal/activation.py` `UsageBudget` | Charges an estimated actions-per-workflow once per new workflow id (duplicates free), persists across restarts when `TEMPORAL_USAGE_STATE_PATH` is set, alerts 50/75/90%, hard-refuses at 100%. |
| Tests | `backend/tests/test_temporal_activation.py` | Switch defaults, checklist cases, budget cap/alerts, duplicate-not-double-charged, restart persistence, duplicate-delivery + history replay. Existing: `test_temporal_heartbeat.py`, `test_temporal_tv_ingest.py`. |

Known limits, stated plainly:

- The budget counter is an estimate. Without `TEMPORAL_USAGE_STATE_PATH`
  on a persistent disk it resets when the API restarts (logged as a
  warning). `TEMPORAL_BUDGET_FAIL_CLOSED=true` refuses starts if state
  cannot persist.
- `backend/requirements.txt` (API image) does **not** install
  `temporalio`; the API imports it lazily. Before `TEMPORAL_ENABLED=true`
  the API service must install it too (add `temporalio==1.35.0` — same pin
  as `backend/temporal/requirements.txt` — in the same PR that flips the
  switch, or the first enabled webhook 503s). The worker needs **both**
  requirement files (Discord/market-feed imports come from the backend).
- The worker is deliberately **not** in `render.yaml`: adding it to the
  Blueprint could create a paid Render service on sync. Creating it is a
  founder tap (step 3), with the price seen before confirming.

## Env checklist

API service (existing Render web service) and worker service get the same
Temporal block; only the switches differ.

| Var | API | Worker | Value / notes |
|---|---|---|---|
| `TEMPORAL_ENABLED` | ✅ | — | `false` until step 5, then `true` (founder hand, last) |
| `TEMPORAL_WORKER_ENABLED` | — | ✅ | `true` only on the worker, after step 3 |
| `TEMPORAL_ADDRESS` | ✅ | ✅ | `<namespace>.<account>.tmprl.cloud:7233` (from Temporal Cloud namespace page) |
| `TEMPORAL_NAMESPACE` | ✅ | ✅ | `<namespace>.<account>` |
| `TEMPORAL_TASK_QUEUE` | ✅ | ✅ | `mnq-birthcell-main` (identical on both) |
| `TEMPORAL_TLS` | ✅ | ✅ | `true` |
| `TEMPORAL_API_KEY` | ✅ | ✅ | Namespace-scoped service-account key; Render only |
| `TEMPORAL_CREDIT_BUDGET_USD` | ✅ | ✅ | `150` |
| `TEMPORAL_ACTION_RATE_USD_PER_MILLION` | ✅ | — | Read it off the Temporal Cloud plan/billing page at activation; do not guess |
| `TEMPORAL_MONTHLY_ACTION_BUDGET` | optional | — | Hard action cap; overrides the dollar estimate |
| `TEMPORAL_EST_ACTIONS_PER_WORKFLOW` | optional | — | Default `12`; tune after first week of console usage |
| `TEMPORAL_USAGE_STATE_PATH` | optional | — | Path on a persistent disk, e.g. `/var/data/temporal-usage.json` |
| `TEMPORAL_BUDGET_FAIL_CLOSED` | optional | — | `true` recommended once a state path exists |
| `MONGO_URL`, `DB_NAME` | already set | ✅ | Worker needs the same database as the API (founder types; never in chat) |
| `DISCORD_WEBHOOK_URL` | already set | ✅ | Same value as API, for ingest notifications |
| `SIGNAL_WEBHOOK_SECRET` | already set | — | API only; never reaches the workflow |

## Founder-hands taps, in order

### 1. Temporal Cloud — namespace + key (your hand, ~10 min)

1. Sign in at Temporal Cloud (Google sign-in, as with your other services).
2. Confirm the account shows the **$150 infrastructure credit** and note
   its expiry date and the current plan. If it asks to upgrade or add a
   paid plan to proceed: **stop** — that is a purchase decision, not an
   activation step.
3. Create a namespace (suggested name: `mnq-paper`) with **API key**
   authentication, region closest to the Render backend (US East /
   Virginia area). Note the namespace id (`mnq-paper.<account>`) and
   endpoint (`mnq-paper.<account>.tmprl.cloud:7233`) shown on the
   namespace page.
4. Create a **namespace-scoped service account** for this namespace only
   (least privilege; not an account-admin key), then create its API key.
   The key secret is shown once: copy it straight into Render in step 2/3
   (or your password manager). Never paste it in chat.
5. On the billing/plan page, read the per-million-Actions rate and the
   credit balance/expiry. Those two numbers go into
   `TEMPORAL_ACTION_RATE_USD_PER_MILLION` and the weekly check below.

### 2. Render — API service env (no behaviour change yet)

1. Open the existing backend web service → Environment.
2. Add the API column above with `TEMPORAL_ENABLED=false`. Save (this
   restarts the service; automation returns paused after deploys/restarts
   as usual — re-verify armed/risk-approved before the next paper session).
3. Confirm the dashboard is healthy and paper status is truthful before
   continuing. Temporal is still off; webhooks use the synchronous path.

### 3. Render — worker service (new; price seen before confirming)

1. New → **Background Worker**, same repo/branch as the backend.
2. Root directory `backend`. Build:
   `pip install -r requirements.txt -r temporal/requirements.txt`.
   Start: `python -m temporal.worker`.
3. Instance: smallest always-on option; **read the monthly price on
   screen before confirming** — this is a new paid service decision.
   One instance only.
4. Add the Worker column above, including `TEMPORAL_WORKER_ENABLED=true`
   and the same `MONGO_URL`/`DB_NAME` as the API (typed by your hand).
5. Deploy. Logs must show `worker started: namespace=… task_queue=mnq-birthcell-main`
   and the budget-status line. If it exits with `worker not
   activation-ready: …`, the message names the missing variable — fix
   that variable only.

### 4. Proof before enabling (heartbeat + duplicate + restart)

1. From a shell with the same env (or ask Muse to walk it): start one
   heartbeat (`python -m temporal.start_heartbeat manual`) and confirm
   `WorkflowExecutionCompleted` in the Temporal Cloud namespace UI.
2. Restart the worker service once; confirm it re-polls (same log line)
   and the heartbeat history is still visible — durable execution, not
   in-memory state.
3. Duplicate proof is covered by tests (same alert twice → one signal,
   one Discord message); after enabling, watch the first real duplicate
   in `signal_ingest_audit` (`duplicate: true`).

### 5. Enable the API path (last switch, founder hand)

1. Add `temporalio==1.35.0` to the API install (PR or build command) and
   deploy with `TEMPORAL_ENABLED` still `false`; confirm health.
2. Set `TEMPORAL_ENABLED=true` on the API service. Save.
3. Send one TradingView test alert; expect the same response shape as
   today, a `TvIngestWorkflow` run in the Cloud UI, one signal doc, one
   Discord message, one audit row.
4. **Rollback is one tap:** `TEMPORAL_ENABLED=false` returns webhooks to
   the synchronous path immediately. The worker can keep polling or be
   stopped (`TEMPORAL_WORKER_ENABLED=false`) independently.

## Consumption watch (credits, not capital)

- Weekly (and at every 50/75/90% guard alert in API logs): Temporal
  Cloud console → usage/billing. Record Actions used, credit balance,
  credit expiry. If projected use would exhaust the credit before
  expiry, lower `TEMPORAL_MONTHLY_ACTION_BUDGET` or disable
  (`TEMPORAL_ENABLED=false`) — never upgrade without a founder decision.
- After the first week, compare console Actions ÷ workflow runs against
  `TEMPORAL_EST_ACTIONS_PER_WORKFLOW` (default 12) and correct it so the
  guard's percentages mean something.
- Alert threshold reached ≠ emergency: it means "look at the console
  before the credit runs out", which is the whole point of the guard.

Futures trading involves substantial risk of loss and is not suitable for
all investors. This is education and structured practice, not financial
advice. Past performance is not indicative of future results.
