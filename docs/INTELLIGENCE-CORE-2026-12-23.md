# MNQ Intelligence Core — Phase VI (Dec 23, 2026)

Central brain inside the existing MNQ AI Connect architecture — not a new
disconnected project. Hierarchy: Founder (final authority) → Intelligence
Core (persistent memory, reasoning, learning) → MNQ AI Connect
(communication, coordination, verification) → Enforcer (operational) /
Teacher (educational) → A1–A9 (read-only).

## Five capabilities (this PR)
1. **Permanent memory** — specialized memory per intelligence (Enforcer,
   Teacher, A1–A9, Connect) + shared knowledge base. Provenance required
   (owner/kind/timestamp/source); only verified records enter the shared
   base; contradictions surface for founder review, never silently resolved.
   Durable only via caller-supplied store; in-memory default labeled
   non-durable. Strategy/risk/permission/secret keys stripped.
2. **Collaborative reasoning** — supplied claims investigated together;
   challenges, A8 validation, A9 compliance, Connect coordination.
   Validated findings separated from unresolved claims and missing evidence.
   No majority vote creates a finding; nothing is invented.
3. **Market replay laboratory** — session reconstruction from supplied
   timestamped events with a hindsight guard: `stateAt(T)` exposes only
   events at/before T. Missed entries classified from their own records.
4. **Intelligence evolution** — per-intelligence accuracy/usefulness from
   verified outcomes only, claimed only at n≥10; otherwise
   `INSUFFICIENT_DATA` with no percentage.
5. **Founder briefing** — Enforcer greeting with counts computed from
   supplied journal evidence (EN/ES); Teacher lessons only from validated
   scenarios, simulated only.

## Boundaries
Paper only, 1 MNQ, $369/trade, −$600 daily, `canPlaceOrders=false`.
Learning accumulates knowledge and proposes; it cannot change strategy
rules, risk limits, or trading permissions (`apply()` always refuses).
Delayed/proxy feeds never labeled real-time CME. Data-quality and
verification blockers (delayed tape, unsigned agent reports, A8
discrepancies, Sim101 uncompiled) are not resolved by this PR.

## Honest gaps / follow-ups
- Panel not wired into `Dashboard.js`; durable backend memory store wiring,
  live journal/reasoning feed into the briefing, and device acceptance owed.
- Zelator independent PASS/FAIL pending. BUILT ≠ DEPLOYED ≠ VALIDATED.

Knowledge Is the Legacy.
