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
// Fixed audit inventory from the original XVII-B independent audit. A
// missing row does not mean resolved; duplicated or unknown rows cannot
// shrink the denominator. Browser props are never a verification source.
const AUDIT_IDS = Object.freeze([
  "DELAYED_PROXY_SOURCE_NOT_PROMOTED_BY_BOOLEAN", "INVALID_TIMESTAMP_REJECTED",
  "NONFINITE_PRICE_REJECTED", "DUAL_MARKET_NOT_CLAIMED_IF_EMPTY",
  "DUPLICATE_SNAPSHOT_NOT_SILENTLY_OVERRIDDEN", "ES_RISK_NOT_GRANTED_BY_BOOLEAN",
  "ALL_ENGINES_MUST_ADDRESS_SAME_EVIDENCE", "MALFORMED_EVIDENCE_ID_FAILS_CLOSED",
  "UNSIGNED_VALIDATION_NOT_PROMOTED_TO_TEACHER", "UNSIGNED_PAPER_RESULT_NOT_LEARNED",
  "AGENT_PRESENCE_NOT_INDEPENDENT_VALIDATION", "NO_PREVENTION_PROOF_FROM_EMPTY_MISSIONS",
  "NO_DOUBLE_COUNTED_MISSIONS",
]);
const digest = (s) => typeof s === "string" && /^[a-f0-9]{64}$/.test(s);

// The two Vercel blockers Zelator identified Dec 23, 2026, and their fix.
function buildRepairs() {
  return [
    { id: "case-conflict", file: "tickerSwitch.js vs TickerSwitch.js",
      fix: "logic renamed to tickerSwitchLogic.js; imports updated; old file deleted",
      status: "HISTORICAL_FIX_DEC23_BUILD_NOT_REVERIFIED_HERE" },
    { id: "hook-dep", file: "TraderIntelligence.js:661",
      fix: "t.thinking added to useCallback dependency array",
      status: "HISTORICAL_FIX_DEC23_BUILD_NOT_REVERIFIED_HERE" },
  ];
}

// This UI is an informational observer, not a trust root. A claimed
// validator name, signature-looking string, or verified=true is not proof.
// The signed offline tools remain separate and must not be bypassed.
function certification(evidence) {
  const ev = evidence && typeof evidence === "object" ? evidence : {};
  const rows = COMPONENTS.map(([id,label]) => ({
    id,label,status: Object.hasOwn(ev,id) && ev[id] ?
      "REPORTED_PENDING_AUTHENTICATED_REVIEW" : "UNVERIFIABLE",pass:false,
  }));
  return {rows,passCount:0,total:rows.length,certified:false,verdict:"NOT_CERTIFIED",boundaries:BOUNDARIES};
}
function phasePackages(supplied) {
  const s = supplied && typeof supplied === "object" ? supplied : {};
  return PHASE_PACKAGES.map(phase => {
    const p = Object.hasOwn(s,phase) ? s[phase] : null;
    const described = p && digest(p.sha256) && typeof p.testLog === "string" && p.testLog.trim();
    return {phase,status:described?"REPORTED_PACKAGE_UNVERIFIED":"NOT_FOUND_OR_UNVERIFIED",
      integrated:false, ...(described?{sha256:p.sha256}:{})};
  });
}
function auditGaps(gaps) {
  const list = Array.isArray(gaps)?gaps:[];
  const rows=AUDIT_IDS.map(id=>({
    id,reported:list.some(g=>g?.id===id),status:"INDEPENDENT_REVIEW_PENDING",closed:false,
  }));
  return {status:"OPEN_GAPS_PENDING_INDEPENDENT_REVIEW",total:AUDIT_IDS.length,closed:0,
    open:[...AUDIT_IDS],rows,unknown: list.filter(g=>!AUDIT_IDS.includes(g?.id)).length};
}
function sim101State(sim) {
  if (!sim||sim.compiled!==true) return {status:"UNCOMPILED_OR_UNVERIFIED",reconciled:false,orderSubmission:false};
  return {status:sim.connected===true?"REPORTED_CONNECTED_UNVERIFIED":"REPORTED_COMPILED_UNVERIFIED",
    reconciled:false,orderSubmission:false};
}
function apply() {
  return { applied: false, reason: "NO_SELF_MODIFICATION",
    detail: "Certification is evidence + independent PASS; founder approval required." };
}

module.exports = { BOUNDARIES, COMPONENTS, PHASE_PACKAGES, AUDIT_IDS, buildRepairs,
  certification, phasePackages, auditGaps, sim101State, apply };
