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
// A browser-supplied field never proves feed origin, signature, role authority,
// or a completed independent review. The offline XIII–XVIII tools verify
// signed artifacts independently; this display never promotes imports.
const txt = (v) => typeof v === "string" && v.trim().length > 0 && v.length <= 256;
const stamp = (v) => typeof v === "string" &&
  /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?(?:Z|[+-]\d{2}:\d{2})$/.test(v) &&
  Number.isFinite(Date.parse(v));
const hasProvenance = (r) => Boolean(r && txt(r.source) && stamp(r.timestamp));
const digest = (v) => typeof v === "string" && /^[a-f0-9]{64}$/.test(v);
const finitePrice = (v) => typeof v === "number" && Number.isFinite(v) && v > 0;
const contractMatches = (s, symbol) => typeof s.contract === "string" &&
  new RegExp("^" + symbol + "(?:[HMUZ]\\d{2,4}| \\d{2}-\\d{2})$").test(s.contract);
const AGE_MS = 120000, SKEW_MS = 30000;
function freshness(timestamp, clock) {
  if (!stamp(timestamp)) return "INVALID_TIMESTAMP";
  const age = clock - Date.parse(timestamp);
  return age < 0 ? "FUTURE" : age > AGE_MS ? "STALE" : "FRESH";
}
// Only allow-listed identifiers leave observation-only views; raw text is not
// a lesson or memory record. Kept for API compatibility, never used to promote.
function sanitize() { return {}; }
function monitorInstruments(snapshots, opts) {
  const clock = Number.isFinite(opts?.now) ? opts.now : Date.now();
  const view = (symbol) => {
    const list = arr(snapshots).filter(s => s?.symbol === symbol);
    const role = symbol === "ES" ? "MONITOR_TEACH_ONLY" : "PAPER_MONITOR_ONLY";
    const s = list[0];
    const missing = (reason) => ({ symbol, role, status: "AWAITING_FEED", price: null,
      reason, label: "No eligible timestamped observation — nothing invented." });
    if (list.length !== 1) return missing(list.length ? "DUPLICATE_OR_CONFLICT" : "MISSING");
    if (!hasProvenance(s) || !finitePrice(s.price) || !contractMatches(s, symbol) || !digest(s.sourceSha256))
      return missing("INVALID_PROVENANCE_CONTRACT_OR_PRICE");
    const f = freshness(s.timestamp, clock);
    if (f === "FUTURE") return missing(f);
    return { symbol, role, status: f === "STALE" ? "STALE_UNVERIFIED_OBSERVATION" :
      "UNVERIFIED_OBSERVATION", price: s.price, contract: s.contract, source: s.source,
      timestamp: s.timestamp, sourceSha256: s.sourceSha256, freshness: f,
      label: "Supplied observation only — origin not independently verified; never real-time CME." };
  };
  const mnq = view("MNQ"), es = view("ES");
  const simultaneous = mnq.freshness === "FRESH" && es.freshness === "FRESH" &&
    Math.abs(Date.parse(mnq.timestamp) - Date.parse(es.timestamp)) <= SKEW_MS;
  return { status: mnq.status === "AWAITING_FEED" && es.status === "AWAITING_FEED"
      ? "NO_SNAPSHOTS_SUPPLIED" : simultaneous ? "SIMULTANEOUS_UNVERIFIED_OBSERVATIONS" :
        "PARTIAL_OR_STALE_OBSERVATIONS", mnq, es, simultaneous, boundaries: BOUNDARIES };
}
function threeEngines(findings, opts) {
  const clock = Number.isFinite(opts?.now) ? opts.now : Date.now();
  const raw = arr(findings);
  const supplied = raw.filter(f => f && ENGINES.includes(f.engine) && hasProvenance(f) &&
    digest(f.evidenceId) && txt(f.cycleId) && ["WAIT","REJECT","OBSERVE","PROPOSE"].includes(f.conclusion) &&
    freshness(f.timestamp, clock) === "FRESH");
  const present = ENGINES.filter(e => supplied.some(f => f.engine === e));
  const missing = ENGINES.filter(e => !present.includes(e));
  const byEvidence = new Map();
  for (const f of supplied) {
    const key = JSON.stringify([f.evidenceId, f.cycleId]);
    const fs = byEvidence.get(key) || []; fs.push(f); byEvidence.set(key, fs);
  }
  const disagreements = [...byEvidence.values()].filter(fs => new Set(fs.map(f=>f.conclusion)).size>1)
    .map(fs => ({ evidenceId: fs[0].evidenceId, cycleId: fs[0].cycleId,
      resolution: "INVESTIGATION_REQUIRED_NO_MAJORITY_VOTE" }));
  const guardianBlock = raw.some(f => f?.engine === "GUARDIAN" && f.conclusion === "REJECT");
  const duplicate = supplied.length !== present.length;
  const consistent = supplied.length === 3 && present.length === 3 && !duplicate &&
    byEvidence.size === 1 && Math.max(...supplied.map(f=>Date.parse(f.timestamp))) -
    Math.min(...supplied.map(f=>Date.parse(f.timestamp))) <= SKEW_MS;
  return { status: !supplied.length ? "NO_FINDINGS_SUPPLIED" : consistent ?
    "ALL_ENGINES_REPORTED_UNVERIFIED" : "PARTIAL_OR_CONFLICTING_ENGINES",
    present, missing, disagreements, invalid: raw.length - supplied.length, duplicate,
    consolidated: guardianBlock || disagreements.length || duplicate || (present.length===3&&!consistent)
      ? "WITHHELD_PENDING_INVESTIGATION" : consistent ?
        "AWAITING_AUTHENTICATED_REVIEW" : "INCOMPLETE", autoApply:false, boundaries:BOUNDARIES };
}
function nineAgents(reports, opts) {
  const clock = Number.isFinite(opts?.now) ? opts.now : Date.now();
  const raw = arr(reports);
  const valid = raw.filter(r => r && AGENTS.includes(r.agent) && hasProvenance(r));
  const present = [], stale = [], duplicate = [], unverified = [];
  for (const a of AGENTS) {
    const rows = valid.filter(r=>r.agent===a);
    if (rows.length>1) duplicate.push(a);
    else if (rows.length===1) {
      if (freshness(rows[0].timestamp, clock)!=="FRESH") stale.push(a);
      else { present.push(a); unverified.push(a); }
    }
  }
  return { status: !raw.length ? "NO_REPORTS_SUPPLIED" : present.length===9 ?
    "ALL_NINE_PRESENT_UNVERIFIED" : "PARTIAL_OR_UNVERIFIED_AGENTS",
    present, stale, duplicate, unverified, missing:AGENTS.filter(a=>!present.includes(a)),
    invalid: raw.length-valid.length, a8Validates:false, a9Protects:false,
    tradePermission:false, boundaries:BOUNDARIES };
}
function characters() {
  return {status:"NO_VALIDATED_EVIDENCE_SUPPLIED",participants:CHARACTERS,
    oneSpeakerAtATime:true,evidenceId:null,validationStatus:"UNVERIFIED",
    lessonFromValidatedOnly:true,boundaries:BOUNDARIES};
}
function connectOversight(missions) {
  const raw=arr(missions), ids=new Map();
  const valid=raw.filter(m=>m && txt(m.id) && hasProvenance(m) &&
    ["PROPOSED","VALIDATED","REJECTED"].includes(m.state));
  for(const m of valid){const ms=ids.get(m.id)||[];ms.push(m);ids.set(m.id,ms);}
  const unique=[...ids.values()].filter(ms=>ms.length===1).map(ms=>ms[0]);
  const count=st=>unique.filter(m=>m.state===st).length;
  return {status:unique.length?"UNVERIFIED_MISSION_OBSERVATIONS":"NO_MISSIONS_SUPPLIED",
    proposed:count("PROPOSED"),validated:0,rejected:0,
    reportedValidated:count("VALIDATED"),reportedRejected:count("REJECTED"),
    duplicateIds:[...ids.values()].filter(ms=>ms.length>1).length,
    conflicts:[...ids.values()].filter(ms=>new Set(ms.map(m=>m.state)).size>1).length,
    untraceable:raw.length-valid.length,unauthorizedActionsPrevented:null,boundaries:BOUNDARIES};
}
function continuousLearning(results) {
  return {status:"NO_VERIFIED_PAPER_RESULTS_SUPPLIED",accepted:0,
    rejectedUnverified:arr(results).length,knowledge:[],autoApply:false,
    apply(){return {ok:false,reason:"NO_SELF_MODIFICATION"};},boundaries:BOUNDARIES};
}

/** Unified EN/ES section summary for the Command Center grid. */
function phase17Section(input) {
  const i = input || {};
  const es = i.lang === "es";
  const monitoring = monitorInstruments(i.snapshots, i);
  const engines = threeEngines(i.engineFindings, i);
  const agents = nineAgents(i.agentReports, i);
  const chars = characters(i.sharedEvidence);
  const oversight = connectOversight(i.missions);
  const learning = continuousLearning(i.paperResults);
  const feed = (es ? "Datos retrasados/proxy etiquetados — nunca CME en tiempo real."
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
