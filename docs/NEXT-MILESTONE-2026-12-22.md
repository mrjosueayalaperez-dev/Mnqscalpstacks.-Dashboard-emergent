# Next Milestone — Dec 22, 2026 (branch+PR, NOT merged/deployed)

## Architecture audit (existing, reused)
- `stage1/ninjatrader_addon/ShadowExecutionAddOn.cs`: Sim101 compile-time
  constant, no live-account path. **Not compiled in NinjaTrader 8** — needs
  founder Windows desktop. Independent 15:40 ET hard-flatten = backstop.
- `stage1/host_agent/host_agent.py`: Sim101 enforced, $369 cap, flatten
  15:30 primary / 15:40 hard. **DISCREPANCY: daily_loss default $300** —
  must reconcile to founder -$600 before any integration test (adapter in
  this PR enforces -600; host default change is a separate reviewed edit).
- Chart `displaySignal.js`: TP1/TP2 are display offsets, NOT Strategy B.
  New `chartOverlay.js` draws TP only from validated strategy values.
- Pipeline: PR #120 acceptance merged (not deployed); setup_tier/
  boundary_agents journaled in code (bot_b.py) but outer tier not yet
  visible in live journal — deployed e2e evidence still owed.

## Built in this PR
- `backend/ninjatrader_paper_adapter.py` — pure Sim101/1MNQ/$369/-$600/
  heartbeat/preview/reconcile/emergency-stop gate. No credentials, no live path.
- `frontend/.../chartOverlay.js` — entry/fill, stop, official target,
  validated TP1/TP2, INNER/OUTER, tier, stale removal on close.
- `frontend/.../agentStateCard.js` — click card from actual state only.
- Tests: backend 9, frontend 4.

## Status
BUILT yes · TESTED unit (see PR) · COMPILED AddOn NO · DEPLOYED no ·
OPERATIONAL no change · INDEPENDENTLY VALIDATED no.
Paper only, $369/-$600, Apex manual-only, broker disconnected.
Next: founder Windows compile + Sim101 handshake; host $300→$600 edit;
wire overlay/card into SignalChart/AgentContextPanel; device acceptance.
