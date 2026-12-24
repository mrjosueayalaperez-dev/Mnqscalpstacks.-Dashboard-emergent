# ES Paper — Dual Ticket (Dec 24, 2026)

Founder ruling: intelligent engines execute BOTH tickets, paper only,
same exact dollars as MNQ — **$369 max planned risk/trade, −$600 daily**.

## Instrument honesty (read this)
- Founder said **ES**. ES = **$50/point** → $369 caps the stop at
  **7.38 points** before fees. Wider ES stops are REFUSED, never resized.
- **MES** ($5/pt, 73.8pt cap) is a different instrument. It is never
  silently substituted for ES; accepted only when explicitly requested
  as MES and labeled MES.
- MNQ = $2/pt (184.5pt cap), unchanged.

## Gate (`backend/dual_ticket_paper.py`, pure decision, no orders)
- Default OFF; armed flag required (separate founder arm tap).
- **Shared** −$600 daily across MNQ+ES combined; a trade whose worst
  case would breach the shared cap is refused.
- **One position total** across both tickets.
- Qty 1, stop on correct side, dedup by signal_id.
- Feed freshness required; stale/unknown refused; delayed labeled
  NOT LIVE CME. `can_place_orders=false` everywhere.
- No live/Apex/Tradovate path. #152 six-chart fix is separate.

## Not yet wired
This PR is the gate + tests. Wiring into the paper bridge execution
path + ES journal/P&L split + arm step needs founder tap after merge.
ES delayed Yahoo feed truth limits remain; no ES live-feed claim.
