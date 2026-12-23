// Phase XIX — Operational Integration & Certification (Dec 23, 2026).
// Stop adding isolated modules: repair the frontend production build,
// integrate what exists, and certify only on evidence. A component is
// PASS only with verified evidence AND independent validation
// (Zelator/founder); otherwise PENDING/UNVERIFIABLE — no unsupported
// green. Paper only: 1 MNQ, $369/-$600, no order/risk/strategy authority.
"use strict";

const BOUNDARIES = Object.freeze({
  paperOnly: true, quantity: 1, maxPlannedRisk: 369, dailyMaxLoss: -600,
  canPlaceOrders: false, canModifyRisk: false, canModifyStrategy: false,
  autoApply: false, independentPassIssued: false,
});

const COMPONENTS = [
  ["scoutAnalystGuardian", "Scout/Analyst/Guardian coordinated independent analysis"],
  ["agentsA1A9", "A1-A9 authenticated reports and oversight"],
  ["enforcer", "Enforcer evidence-grounded dashboard assistance"],
  ["teacher", "Teacher validated simulator instruction"],
  ["connect", "MNQ AI Connect security, accountability, monitoring"],
  ["ninjaTraderSim101", "NinjaTrader Sim101 paper-trading integration"],
  ["sixCharts", "Six charts entry/stop/TP1/TP2 visualization"],
  ["intelligenceMemory", "Intelligence memory verified learning, no self-modification"],
  ["frontendBuild", "Frontend production build (Vercel)"],
  ["desktopMobile", "Desktop and mobile validation"],
];

const PHASE_PACKAGES = ["XIII", "XIV", "XV", "XVI", "XVII", "XVIII"];
const VALIDATORS = ["zelator", "founder"];

// The two Vercel blockers Zelator identified Dec 23, 2026, and their fix.
function buildRepairs() {
  return [
    { id: "case-conflict", file: "tickerSwitch.js vs TickerSwitch.js",
      fix: "logic renamed to tickerSwitchLogic.js; imports updated; old file deleted",
      status: "FIXED_IN_THIS_PR_PENDING_BUILD" },
    { id: "hook-dep", file: "TraderIntelligence.js:661",
      fix: "t.thinking added to useCallback dependency array",
      status: "FIXED_IN_THIS_PR_PENDING_BUILD" },
  ];
}

// evidence: { [componentId]: { verified, validator, source, timestamp } }
function certification(evidence) {
  const ev = evidence && typeof evidence === "object" ? evidence : {};
  const rows = COMPONENTS.map(([id, label]) => {
    const e = ev[id];
    if (!e || e.verified !== true || !e.source || !e.timestamp)
      return { id, label, status: "UNVERIFIABLE", pass: false };
    if (!VALIDATORS.includes(e.validator))
      return { id, label, status: "PENDING_INDEPENDENT_VALIDATION", pass: false };
    return { id, label, status: "PASS", pass: true, validator: e.validator };
  });
  const passCount = rows.filter((r) => r.pass).length;
  return {
    rows, passCount, total: rows.length,
    certified: passCount === rows.length,
    verdict: passCount === rows.length ? "CERTIFIED" : "NOT_CERTIFIED",
    boundaries: BOUNDARIES,
  };
}

// Phases XIII-XVIII packages: supplied with hash+tests, else NOT_FOUND.
// Zelator's 186-test / Phase XVIII 30-test claims stay unverified until
// the packages are delivered with SHA-256 and test logs.
function phasePackages(supplied) {
  const s = supplied && typeof supplied === "object" ? supplied : {};
  return PHASE_PACKAGES.map((phase) => {
    const p = s[phase];
    if (!p || !p.sha256 || !p.testLog)
      return { phase, status: "NOT_FOUND_OR_UNVERIFIED", integrated: false };
    return { phase, status: p.merged ? "MERGED" : "DELIVERED_UNMERGED",
      integrated: p.merged === true, sha256: p.sha256 };
  });
}

// The 13 Phase XVII-B audit gaps close only with evidence + validator.
function auditGaps(gaps) {
  const list = Array.isArray(gaps) ? gaps : [];
  if (!list.length)
    return { status: "NO_GAPS_SUPPLIED", total: 0, closed: 0, open: [] };
  const rows = list.map((g) => {
    const closed = Boolean(g && g.evidence && VALIDATORS.includes(g.validator));
    return { id: (g && g.id) || "unknown", closed,
      status: closed ? "CLOSED" : "OPEN" };
  });
  return { status: rows.every((r) => r.closed) ? "ALL_CLOSED" : "OPEN_GAPS",
    total: rows.length, closed: rows.filter((r) => r.closed).length,
    open: rows.filter((r) => !r.closed).map((r) => r.id) };
}

// Sim101: connection alone never enables order submission.
function sim101State(sim) {
  if (!sim || sim.compiled !== true)
    return { status: "UNCOMPILED", reconciled: false, orderSubmission: false };
  if (sim.connected !== true)
    return { status: "COMPILED_NOT_CONNECTED", reconciled: false, orderSubmission: false };
  return { status: sim.reconciled === true ? "RECONCILED" : "CONNECTED_UNRECONCILED",
    reconciled: sim.reconciled === true, orderSubmission: false };
}

function apply() {
  return { applied: false, reason: "NO_SELF_MODIFICATION",
    detail: "Certification is evidence + independent PASS; founder approval required." };
}

module.exports = { BOUNDARIES, COMPONENTS, PHASE_PACKAGES, buildRepairs,
  certification, phasePackages, auditGaps, sim101State, apply };
