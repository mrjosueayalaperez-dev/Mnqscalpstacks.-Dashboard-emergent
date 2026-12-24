# TradingView Paper route wiring — Dec 24, 2026

Founder order: deploy/merge/finish missing, connect the TradingView
Paper route to the dashboard. PR #148 shipped the pure gate but no
routes (deploy check: gate absent from status, probed routes 404).
This wires it.

## Routes (paper-bridge router, `/api` prefix in server)
- `GET /api/paper-bridge/tv-paper/status` — armed (default OFF),
  secret/Discord configured booleans only, 1 MNQ $369/-$600 limits,
  bridge flat/qty/daily_pnl/paused, recent alerts, canPlaceOrders=false.
- `POST /api/paper-bridge/tv-paper/webhook` — Pine alert JSON with
  `secret` field or `X-TV-Paper-Secret` header. Secret fail-closed
  (401 unconfigured/mismatch, never echoed). Gate: armed flag, MNQ
  only, qty 1, dedup, stale 120s, $369 cap, -$600 day, flat required,
  valid levels. Qualified → EN/ES phone-alert payload + recent-alert
  record. Rejected → explicit reason.

## Honest execution boundary
TradingView Paper has NO inbound order API. This route does not place
orders in TV Paper and does not execute from TV prices (Dec 20 PRICE
ingestion ruling). Dashboard Strategy B execution stays in the paper
bridge under its own paused/risk-approval gates; TV Paper is the
manual mirror Josue taps from the phone alert. `executed=false`,
`can_place_orders=false` on every response.

## Founder-hands to arm (separate tap, his hand on Render, never chat)
1. `TV_PAPER_WEBHOOK_SECRET` = his chosen secret (same value in Pine).
2. `DISCORD_WEBHOOK_URL` for true phone push (still unconfigured).
3. Only when he orders arm: `TV_PAPER_EXECUTION_ARMED=true`.
4. Pine alert: Order fills only, `{{strategy.order.alert_message}}`,
   webhook URL `https://mnq-scalp-stacks-backend.onrender.com/api/paper-bridge/tv-paper/webhook`.

## Tests
`test_tv_paper_route_dec24.py` 9/9 + gate tests 8/8 = 17/17.
Rollback: revert merge commit; route disappears, gate module inert.
