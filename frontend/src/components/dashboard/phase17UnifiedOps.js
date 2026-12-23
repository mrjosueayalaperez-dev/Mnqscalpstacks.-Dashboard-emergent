"use strict";
/**
 * Phase XVII — Unified Intelligence Operations (Dec 23, 2026).
 * Brings together: MNQ+ES simultaneous monitoring, Scout/Analyst/Guardian,
 * A1-A9, Teacher/Enforcer, MNQ AI Connect oversight, and continuous
 * learning from verified paper results. Pure logic over SUPPLIED evidence
 * only — nothing invented, delayed/proxy never labeled real-time CME,
 * ES monitor/teach-only without instrument-specific risk approval,
 * disagreements trigger investigation (no majority vote), learning is
 * proposal-only. Paper only: 1 MNQ, $369/trade, -$600 daily.
 * canPlaceOrders=false, canModifyRisk=false, canModifyStrategy=false.
 */
const BOUNDARIES = Object.freeze({
  paperOnly: true, quantity: 1, instrument: "MNQ",
  maxPlannedRiskPerTrade: 369, dailyMaxLoss: -600,
  canPlaceOrders: false, canModifyRisk: false,
  canModifyStrategy: false, autoApply: false,
});
const ENGINES = ["SCOUT", "ANALYST", "GUARDIAN"];
const AGENTS = ["A1","A2","A3","A4","A5","A6","A7","A8","A9"];
const CHARACTERS = ["ENFORCER", "TEACHER"];
const arr = (v) => (Array.isArray(v) ? v : []);
const hasProvenance = (r) => Boolean(r && r.source && r.timestamp);
const FORBIDDEN = /risk|strategy|permission|order|live|secret|key/i;
function sanitize(obj) {
  if (!obj || typeof obj !== "object") return obj;
  const out = {};
  for (const [k, v] of Object.entries(obj)) {
    if (FORBIDDEN.test(k)) continue;
    out[k] = v && typeof v === "object" ? sanitize(v) : v;
  }
  return out;
}

/** 1. MNQ + ES simultaneous monitoring from supplied snapshots. */
function monitorInstruments(snapshots, opts) {
  const o = opts || {};
  const bySymbol = {};
  for (const s of arr(snapshots)) {
    if (s && (s.symbol === "MNQ" || s.symbol === "ES")) bySymbol[s.symbol] = s;
  }
  const view = (symbol) => {
    const s = bySymbol[symbol];
    if (!s || !hasProvenance(s)) {
      return { symbol, status: "AWAITING_FEED", price: null,
        label: "No supplied timestamped snapshot — nothing invented." };
    }
    const delayed = s.liveCme !== true;
    return {
      symbol, status: delayed ? "DELAYED_LABELED" : "LIVE_CME_SUPPLIED",
      price: typeof s.price === "number" ? s.price : null,
      source: s.source, timestamp: s.timestamp,
      label: delayed
        ? "Delayed/proxy supplied data — never real-time CME."
        : "Real-time CME as supplied and labeled by source.",
      role: symbol === "ES" && o.esRiskApproved !== true
        ? "MONITOR_TEACH_ONLY" : "PAPER_ELIGIBLE",
    };
  };
  const mnq = view("MNQ"), es = view("ES");
  return { status: mnq.status === "AWAITING_FEED" && es.status === "AWAITING_FEED"
      ? "NO_SNAPSHOTS_SUPPLIED" : "MONITORING_SUPPLIED",
    mnq, es, simultaneous: true, boundaries: BOUNDARIES };
}

/** 2. Three engines: independent findings before consolidation. */
function threeEngines(findings) {
  const supplied = arr(findings).filter(
    (f) => f && ENGINES.includes(f.engine) && hasProvenance(f));
  const present = ENGINES.filter((e) => supplied.some((f) => f.engine === e));
  const missing = ENGINES.filter((e) => !present.includes(e));
  // Same evidenceId, differing conclusions => investigation, no majority.
  const byEvidence = {};
  for (const f of supplied) {
    if (!f.evidenceId) continue;
    (byEvidence[f.evidenceId] = byEvidence[f.evidenceId] || []).push(f);
  }
  const disagreements = Object.entries(byEvidence)
    .filter(([, fs]) => new Set(fs.map((f) => f.conclusion)).size > 1)
    .map(([evidenceId, fs]) => ({ evidenceId,
      conclusions: fs.map((f) => ({ engine: f.engine, conclusion: f.conclusion })),
      resolution: "INVESTIGATION_REQUIRED_NO_MAJORITY_VOTE" }));
  const guardianBlock = supplied.some(
    (f) => f.engine === "GUARDIAN" && f.conclusion === "REJECT");
  return {
    status: !supplied.length ? "NO_FINDINGS_SUPPLIED"
      : missing.length ? "PARTIAL_ENGINES" : "ALL_ENGINES_REPORTED",
    present, missing, disagreements,
    consolidated: disagreements.length || guardianBlock
      ? "WITHHELD_PENDING_INVESTIGATION"
      : present.length === 3 ? "PROPOSAL_FOR_FOUNDER" : "INCOMPLETE",
    autoApply: false, boundaries: BOUNDARIES,
  };
}

/** 3. Nine agents: presence/ack from supplied reports, missing named. */
function nineAgents(reports) {
  const supplied = arr(reports).filter(
    (r) => r && AGENTS.includes(r.agent) && hasProvenance(r));
  const present = AGENTS.filter((a) => supplied.some((r) => r.agent === a));
  return {
    status: !supplied.length ? "NO_REPORTS_SUPPLIED"
      : present.length === 9 ? "ALL_NINE_REPORTED" : "PARTIAL_AGENTS",
    present, missing: AGENTS.filter((a) => !present.includes(a)),
    a8Validates: present.includes("A8"), a9Protects: present.includes("A9"),
    tradePermission: false, boundaries: BOUNDARIES,
  };
}

/** 4. Teacher/Enforcer: shared validated evidence, one speaker. */
function characters(shared) {
  const s = shared || {};
  const validated = s.validationStatus === "VALIDATED" && hasProvenance(s);
  return {
    status: validated ? "SHARED_VALIDATED_EVIDENCE" : "NO_VALIDATED_EVIDENCE_SUPPLIED",
    participants: CHARACTERS, oneSpeakerAtATime: true,
    evidenceId: validated ? (s.evidenceId || null) : null,
    validationStatus: validated ? "VALIDATED" : "UNVERIFIED",
    lessonFromValidatedOnly: true, boundaries: BOUNDARIES,
  };
}

/** 5. Connect oversight: proposed/validated/rejected, traceable. */
function connectOversight(missions) {
  const supplied = arr(missions).filter((m) => m && m.id && hasProvenance(m));
  const count = (st) => supplied.filter((m) => m.state === st).length;
  return {
    status: supplied.length ? "OVERSIGHT_SUPPLIED" : "NO_MISSIONS_SUPPLIED",
    proposed: count("PROPOSED"), validated: count("VALIDATED"),
    rejected: count("REJECTED"),
    untraceable: arr(missions).length - supplied.length,
    unauthorizedActionsPrevented: true, boundaries: BOUNDARIES,
  };
}

/** 6. Continuous learning from verified paper results only. */
function continuousLearning(results) {
  const verified = arr(results).filter((r) => r && r.verified === true
    && r.paper === true && hasProvenance(r)
    && ["A8", "ZELATOR", "FOUNDER"].includes(r.validatedBy));
  const knowledge = verified.map((r) => sanitize({
    finding: r.finding, outcome: r.outcome, source: r.source,
    timestamp: r.timestamp, validatedBy: r.validatedBy,
  }));
  return {
    status: verified.length ? "KNOWLEDGE_PROPOSED" : "NO_VERIFIED_PAPER_RESULTS_SUPPLIED",
    accepted: verified.length,
    rejectedUnverified: arr(results).length - verified.length,
    knowledge, autoApply: false,
    apply() { return { ok: false, reason: "NO_SELF_MODIFICATION" }; },
    boundaries: BOUNDARIES,
  };
}

/** Unified EN/ES section summary for the Command Center grid. */
function phase17Section(input) {
  const i = input || {};
  const es = i.lang === "es";
  const monitoring = monitorInstruments(i.snapshots, i);
  const engines = threeEngines(i.engineFindings);
  const agents = nineAgents(i.agentReports);
  const chars = characters(i.sharedEvidence);
  const oversight = connectOversight(i.missions);
  const learning = continuousLearning(i.paperResults);
  const feed = i.feed && i.feed.label ? i.feed.label
    : (es ? "Datos retrasados/proxy etiquetados — nunca CME en tiempo real."
          : "Delayed/proxy data labeled — never real-time CME.");
  return {
    title: es ? "Fase XVII — Operaciones de Inteligencia Unificadas"
              : "Phase XVII — Unified Intelligence Operations",
    subtitle: es
      ? "MNQ+ES · Scout/Analyst/Guardian · A1–A9 · Enforcer/Teacher · Connect · solo paper $369/-$600"
      : "MNQ+ES · Scout/Analyst/Guardian · A1–A9 · Enforcer/Teacher · Connect · paper only $369/-$600",
    feed,
    statuses: {
      monitoring: monitoring.status, engines: engines.status,
      agents: agents.status, characters: chars.status,
      oversight: oversight.status, learning: learning.status,
    },
    monitoring, engines, agents, characters: chars, oversight, learning,
    pendingFounderDecisions: [
      engines.consolidated === "PROPOSAL_FOR_FOUNDER"
        ? "Engine proposal awaiting founder decision" : null,
      learning.accepted ? "Validated knowledge proposal awaiting founder approval" : null,
      "Zelator independent PASS/FAIL pending — not validated",
    ].filter(Boolean),
    boundaries: BOUNDARIES,
  };
}

module.exports = { BOUNDARIES, ENGINES, AGENTS, CHARACTERS, sanitize,
  monitorInstruments, threeEngines, nineAgents, characters,
  connectOversight, continuousLearning, phase17Section };
