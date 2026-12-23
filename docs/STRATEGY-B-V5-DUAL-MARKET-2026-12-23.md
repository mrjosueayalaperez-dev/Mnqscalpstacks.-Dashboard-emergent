# Strategy B Intelligence V5 — Dual-Market Opportunity Engine (Dec 23, 2026)

Status: BUILT (branch/PR) · TESTED unit · NOT merged · NOT deployed ·
NOT operational · NOT independently validated. Paper only.

## What was built
- `opportunitySelectorV5.js` — MNQ + ES evaluated independently; decision
  table: qualified/waiting → evaluate qualified; both qualified → compare by
  transparent evidence score (tier, MTF agreement, real volume, validator;
  false-breakout penalty; tie → MNQ approved lane); both waiting → no trade;
  position open → monitor only (ONE paper position max across both markets);
  invalid/stale/proxy/estimated-only/risk-cap data → blocked, never qualified.
- Enforcer risk control: 1 contract, planned risk ≤ $369, daily loss −$600
  blocks new paper. ES selection requires instrument-specific ES risk
  approval (founder prerequisite) — otherwise ES is monitor/teach only.
- A1–A9 V5 responsibilities (Director compare, Market Data verify both
  feeds, DOM/Footprint only with genuine data, Volume & Candle, Gamma,
  Cross-Market, Validator, Sentinel) — all read-only, trade_permission=false.
- Intelligence Memory Engine: every setup remembered (conditions, agent
  observations as supplied — never invented, entry criteria, rejection
  reasons); outcomes accepted only when verified simulated (journal ref);
  evidence-combination summary shows win rate only at n≥10 with sample size.
  Engine confidence % is display-only, explicitly not a calibrated probability.
- `OpportunityCenterV5.js` — top-of-dashboard dual-card panel (MNQ/ES,
  AWAITING DATA default, bias, INNER/OUTER, volume source, entry/stop/TP1/TP2,
  WAIT/QUALIFIED, Enforcer + Selector lines, EN/ES explanation). Not wired
  into Dashboard.js in this PR (avoid overwriting concurrent dashboard work);
  wiring + live candidate feed are follow-up after founder merge decision.

## Honest limitations
- No real CME feed, DOM, footprint, or BigTrades connected — estimated/proxy/
  delayed are labeled and cannot qualify a setup on volume/proxy alone.
- Selector evaluates supplied candidates only; it does not generate signals,
  place orders, or connect NinjaTrader/Sim101 (separate reconcile work).
- Memory is in-memory pure logic; durable persistence is a follow-up.
- JSX render/screenshots and device acceptance not run in this environment.

Protect capital first. Identify opportunity second. Execute only after
validation. KNOWLEDGE IS THE LEGACY.
