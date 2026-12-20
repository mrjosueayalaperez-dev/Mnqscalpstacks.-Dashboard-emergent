# Tape delay — lawful route (Dec 19, 2026)

Paper only. No purchase made or authorized by this document.

## Why the tape is 10 minutes behind

CME real-time data is licensed. There is no lawful free real-time CME
API for a server: CME sells/licenses it (direct MDP/API under an
Information Licensing Agreement, or 300+ licensed distributors), and
every free surface is delayed by design — TradingView CME futures are
10-minute delayed without a real-time entitlement, and Yahoo NQ=F is
the same ~10-minute delayed CME print. Scraping TradingView/Yahoo/
Capital.com internals or extracting prices from the CAPITALCOM:US100
CFD embed would violate terms and is not done. The US100 embed stays a
labeled visual proxy only; it never feeds the machine tape.

So "fix the delay for free" has exactly one lawful shape: use an
entitlement the founder already holds, delivered through a feature
built for it — TradingView webhook alerts from his own account to his
own server (already the ingest route: `POST /api/signals/tradingview`,
secret-authenticated).

## The route, in order (all $0 unless the founder separately approves)

1. **Check the entitlement already on the account (founder eyes, 1 min).**
   Open the MNQ1! chart: if the symbol shows a delayed ("D") badge,
   the account is on delayed CME and webhook prices will also be
   ~10m old — the measured-delay label will say so honestly. If there
   is no D badge, the account already has real-time CME and step 3
   makes the dashboard tape near-real-time at no cost.
2. **Broker-data verification (free if it applies).** TradingView
   unlocks real-time CME for 7 days at a time (renewed on each login)
   when a connected live broker account already carries CME data.
   Plus500 and NinjaTrader are both on TradingView's supported list.
   Founder caveats: Plus500US needed a T4 account (creation failed
   Dec 17 — retry is founder-hands), the NinjaTrader account is $0
   with no data subscription, and Tradovate is OUT for Muse/AI and
   must not be used for this. Connecting a broker in the Trading
   Panel is founder-hands only; Muse never signs in or trades there.
3. **Tape alert (Pine below).** One indicator alert on MNQ1! 1m sends
   a `PRICE` webhook with the forming bar at most once per 15 seconds
   (TradingView stops an alert that fires >15 times in 3 minutes;
   15s = 12 per 3 minutes, safely under). Webhooks need a paid
   TradingView plan + 2FA — already true for the existing signal
   alerts. Essential/Plus alerts expire after 2 months: re-create
   before expiry or the tape silently falls back to Yahoo delayed
   (and the label will show it).
4. **Only if 1–2 fail, founder decision, not bought here:**
   TradingView CME Group real-time bundle was listed at $7/mo
   non-professional (Dec 2026, on top of a paid plan). Non-professional
   status is personal/non-commercial use; displaying that tape to
   students would be redistribution and needs its own licensing
   answer before any student-facing use. Databento etc. remain the
   paid API route already researched ($199/mo class) — deferred.

## What the code now does (this PR)

- Measured delay everywhere: `price_as_of` (the print's own epoch from
  Yahoo `regularMarketTime` or the alert's bar-open time) and
  `delay_seconds` on `/api/futures/mnq`, `/api/market/data-mode`,
  `/api/operator/candles`, and the WebSocket snapshot.
- Honest labels: `REAL-TIME` only for a TradingView print ≤180s old
  with `TV_DATA_MODE=realtime`; otherwise `DELAYED ~Xm` measured, and
  `STALE · <age> old` beyond 15 minutes (a Friday print on Saturday
  no longer reads "DELAYED 10m / stale:false").
- TV PRICE webhooks may carry the 1m bar; it is upserted into the bar
  cache and Yahoo refreshes merge instead of rolling fresher TV bars
  back, so chart/indicators/Strategy B share the price tape.
- Freshness/exit gates judge the print's age, not fetch time.

Set `TV_DATA_MODE=realtime` on Render **only after** step 1 or 2
proves the account's CME data is real-time; the measured label still
downgrades automatically if prints arrive old.

## Pine tape indicator (founder adds to MNQ1! 1m, one alert)

Paste in Pine Editor, Add to chart, then Create Alert → condition
"M&Q Tape PRICE" → "Any alert() function call" → Webhook URL =
the backend `/api/signals/tradingview` URL. Replace the secret
placeholder with the existing webhook secret (founder-hands; never
commit it).

```pine
//@version=6
indicator("M&Q Tape PRICE", overlay=true)
// Sends the forming 1m bar to the paper dashboard at most every 15s.
// TradingView stops alerts firing >15x/3min; 15s stays under that.
secret = input.string("PASTE_WEBHOOK_SECRET", "Webhook secret")
varip int lastSent = 0
bool due = barstate.isrealtime and (lastSent == 0 or timenow - lastSent >= 15000)
if due
    lastSent := timenow
    msg = '{"secret":"' + secret + '","action":"PRICE","symbol":"MNQ1!",' +
          '"interval":"1","price":' + str.tostring(close) +
          ',"bar_time":' + str.tostring(time) +
          ',"open":' + str.tostring(open) +
          ',"high":' + str.tostring(high) +
          ',"low":' + str.tostring(low) +
          ',"close":' + str.tostring(close) +
          ',"volume":' + str.tostring(nz(volume)) +
          ',"source":"MQ Tape PRICE"}'
    alert(msg, alert.freq_all)
plot(close, "MNQ close", color=color.orange)
```

Notes: `time` is the bar-open epoch (ms) — that is what makes the
measured delay honest on a delayed account. On a real-time account
the tape is ≤15s + webhook transit behind the market, versus ~600s
today. Paper only; this alert places no orders.
