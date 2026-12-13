# Paper Profile vs Live-Stage Rules — Explicit Statement

**Recorded Dec 12, 2026 under the founder's finish order. Documentation only — this file changes no behavior, no constant, and no code path. The statements below need the founder's confirmation at final review.**

Two different rule sets exist in this project. They apply to different stages and must not be conflated:

## Paper profile (what runs today)

- **Max planned risk: $369 per trade**, including estimated fees/slippage, 1 MNQ contract. The stop is never widened to fit the cap; an over-limit setup is rejected and journaled. (Founder-approved Nov 21, 2026; deployed Dec 11, 2026, PR #45.)
- **Bracket ceiling: 6,000 ticks.** (Founder order Dec 11, 2026.)
- **Paper time exit: 3:30 PM ET flatten** if neither stop nor target is hit (founder ruling Dec 12, 2026: "flat at 3:30 because at four o'clock we don't have the margin to keep the position open"). Entries close 3:15 PM ET; host hard-flatten 3:40 PM ET remains the backstop. Session 9:30 AM–4:00 PM ET.
- Paper only. No live-money execution, no Apex automation, no Tradovate AI connection.

## Stage 0 / Stage 1 live-stage rules (future program, not authorized, not running)

- **Daily loss limit: $300/day** — a live-stage rule. It does not govern the paper profile above; one full $369 paper loss does not violate a paper rule. Whether any daily limit applies to paper is a separate founder decision, not made here.
- **Earlier flatten:** no entries after 3:15 PM ET, flatten 3:30 PM ET, host hard-flatten 3:40 PM ET — live-stage rules. The paper exit now matches the 3:30 PM ET flatten by founder ruling Dec 12, 2026 — the exit-time conflict is resolved, not stage-scoped.
- Live-money automation remains a separate program requiring its own authorization, proof, and venue. Nothing in this repository authorizes it.

## Why this file exists

The $369-vs-$300 pair is stage-scoped (paper vs live-stage). The 4:00 PM-vs-3:30 PM exit pair was resolved by founder ruling Dec 12, 2026: flat 3:30 PM ET, margin reason — implemented in code (B_PAPER_TIME_EXIT_ET = 15:30 ET), entries close 3:15 PM ET, host hard-flatten 3:40 PM ET backstop.
