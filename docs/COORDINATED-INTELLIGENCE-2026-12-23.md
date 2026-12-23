# Coordinated Intelligence — Evidence Investigation + Memory (Dec 23, 2026)

Founder vision: preserve the desktop Command Center design; make the
intelligence underneath it coordinated. Ask the Enforcer "Why did we miss
that entry at 9:42?" and receive a coordinated, evidence-backed answer —
not a generic AI answer. The Teacher turns the same evidence into a lesson.

## Architecture (roles, all read-only)

Founder (final authority) → MNQ AI Connect (coordination, verification,
oversight, audit) → Enforcer (Teach/Watch/Command) + Teacher
(Lesson/Coach/Research) → A1 Director, A2 Market Data, A3 DOM & Tape,
A4 Footprint & Delta, A5 Volume & Candles, A6 Gamma, A7 Cross-Market,
A8 Independent Validator, A9 Sentinel. Every agent `trade_permission=false`.

## Built

- `frontend/src/components/dashboard/coordinatedIntelligence.js` — pure logic:
  - `coordinateAgents`: rolls up supplied A1-A9 reports; unsigned/missing/
    stale reports named; A8 discrepancy and A9 violation surface; Connect
    can verify only when all reports are signed + timestamped.
  - `investigate`: classifies a moment from supplied journal events as
    EXECUTED / MISSED_QUALIFIED_BLOCKED / CORRECTLY_SKIPPED /
    LATE_OR_UNMATCHED / NO_EVIDENCE, with coordination steps
    (A1 scope → A2 feed → A5 volume/candle → A7 cross-market → A8 validation
    → A9 compliance → Connect oversight) and explicit `missingEvidence`.
  - `enforcerAnswer` (EN/ES): verdict → evidence → feed/validation labels →
    missing evidence → paper risk + next verification.
  - `teacherLesson` (EN/ES): lesson from the same evidence only.
  - Memory: `createInvestigationMemory` (sanitized — strategy/risk/
    permission/secret keys stripped), verified-simulated outcomes only,
    `summarizeInvestigations` with win rate only at n>=10.
- `frontend/src/components/dashboard/CoordinatedIntelligencePanel.js` —
  renders supplied evidence only; defaults NO_EVIDENCE / UNVERIFIABLE.
- `frontend/tests/coordinatedIntelligenceDec23.test.js` — node:test suite.

## Honest labels / known gaps (from founder screenshots, addressed not hidden)

- A8 discrepancies → validation verdict stays UNVERIFIABLE until a signed,
  discrepancy-free A8 report is supplied. Unavailable evidence ≠ PASS.
- A9 violation / daily P&L at or past -$600 → compliance step flags it.
- Connect cannot verify paper engine/persistence → named in missingEvidence
  until caller supplies verified flags from real checks.
- Delayed feed → labeled delayed; proxy/estimated never upgraded to CME.
- Signed agent reports unavailable → unsigned agents named; Connect
  oversight reports it cannot fully verify.
- Panel is not yet wired into Dashboard.js with live journal/agent-context
  props, and persistent memory storage (durable DB) is a follow-up — the
  record/summary logic is built and tested, storage wiring is not claimed.
- Screenshots and desktop/Android device acceptance: owed, not run here.

## Safety

Paper/simulation only. No order path exists in this code
(`canPlaceOrders=false`). Risk unchanged: 1 contract, $369 max planned
risk/trade, -$600 daily limit, one paper position. No live orders, no Apex
automation, no Tradovate, no TradingView execution. No merge or deployment
without founder approval.

## Status

BUILT yes · TESTED unit (see PR) · DEPLOYED no · OPERATIONAL no change ·
INDEPENDENTLY VALIDATED no (Zelator verdict pending).
Rollback: revert the PR merge commit if merged later; no data migration.
