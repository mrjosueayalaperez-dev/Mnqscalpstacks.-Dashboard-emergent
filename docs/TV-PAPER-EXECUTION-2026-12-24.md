# TV Paper execution + phone alerts — Dec 24, 2026
Founder tap: build, PR for tap. NOT merged/deployed/armed by this PR.

## Honest route (verified)
TradingView Paper Trading has NO inbound API/webhook to place orders in
the TV Paper account. Pine strategy alerts POST outbound to a server;
that server (our dashboard paper bridge) is where paper execution can
happen. TV Paper = manual mirror from the phone alert (one tap Buy/Sell,
confirm 1 MNQ/stop/TP1). Browser click-automation of TV Paper panel is
NOT built: fragile, session-bound, ToS risk.
Current state: TV Paper connected flat (Dec 24 browser check, ES1!
layout TZAT3lzi, no positions/orders); backend webhook BUY/SELL/CLOSE
= 410 human-read (PR #119); Discord unconfigured (founder-hands).

## This PR
- `backend/tv_paper_execution.py`: pure gate, default OFF (armed flag),
  secret verify (constant-time, fail-closed), 1 MNQ only, $369/trade
  ($2/pt), -$600/day stop, position/dedup/stale/levels refusal,
  EN/ES phone-alert payload, can_place_orders=false.
- `pine/MQ_StrategyB_TV_Paper_Alert.pine`: Strategy B EMA8/21+VWAP
  confirmed-bar alert_message JSON (placeholder secret only).
- Tests 8/8. No server.py change, no 410 re-enable, no arm in this PR.

## Founder steps after merge tap (separate taps)
1. Merge + deploy after flat (separate tap).
2. Set DISCORD_WEBHOOK_URL on Render himself (never chat) -> phone push
   every entry/exit; dashboard SignalAlertsPanel already live (#146).
3. TV: add Pine to MNQ chart, create alert (Order fills only), message
   `{{strategy.order.alert_message}}`, webhook URL = backend endpoint,
   replace secret placeholder himself. Webhooks need paid plan + 2FA.
4. Separate arm tap: wire gate to paper bridge + set armed flag;
   verify flat, $369/-$600, kill OFF before first session.
Rollback: delete branch pre-merge; revert merge post-merge.
No live/Apex/Tradovate. Paper only. No profit promises.
