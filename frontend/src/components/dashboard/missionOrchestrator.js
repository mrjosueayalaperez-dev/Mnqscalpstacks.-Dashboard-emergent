// Phase IX — Autonomous Intelligence Operations Center.
// Agent Mission Orchestrator inside MNQ AI Connect architecture.
// Autonomy = independent analysis/investigation only. No autonomous order
// placement, no risk-rule modification, no live-money trading, no strategy
// self-modification. Paper only: 1 MNQ, $369/trade, -$600 daily.
// Everything operates on supplied, timestamped evidence; missing evidence
// is named, never invented. Delayed/proxy data is never labeled real-time CME.
const LIMITS = { maxPlannedRiskPerTrade: 369, dailyMaxLoss: -600, contracts: 1,
  paperOnly: true, canPlaceOrders: false, tradePermission: false,
  autonomousTradingAuthority: false, autoApply: false, selfModification: false,
  founderApprovalRequired: true };
const CAPABILITIES = [
  { id: 'mission-control', name: 'Mission Control (A1 Director via Connect)', status: 'LOGIC_ONLY_NO_MISSIONS_WIRED' },
  { id: 'predictive-intelligence', name: 'Predictive Intelligence (calibrated only)', status: 'UNAVAILABLE_NO_CALIBRATED_CONDITIONS_WIRED' },
  { id: 'autonomous-investigations', name: 'Autonomous Investigations', status: 'LOGIC_ONLY_NO_INVESTIGATIONS_WIRED' },
  { id: 'intelligence-council', name: 'Intelligence Council', status: 'LOGIC_ONLY_NO_COUNCIL_WIRED' },
  { id: 'self-diagnostic', name: 'Self-Diagnostic Operations', status: 'WIRED_CLIENT_EVIDENCE_TIMINGS' },
  { id: 'founder-decision-center', name: 'Founder Decision Center', status: 'WIRED_BOUNDED_JOURNAL_TAIL' },
];
const AGENTS = ['A1','A2','A3','A4','A5','A6','A7','A8','A9'];
const MIN_CALIBRATION = 20;
function feedLabel(feed) {
  if (!feed || !feed.source) return 'FEED UNVERIFIED — not real-time CME';
  if (feed.liveCme === true && feed.source === 'CME') return 'CME real-time (as supplied)';
  if (/proxy|SPX500|CFD/i.test(feed.source)) return 'SPX500 CFD proxy — not ES/MES futures, not real-time CME';
  return 'Delayed supplied tape — not real-time CME';
}
const round2 = n => Math.round(n * 100) / 100;

// --- 1. Mission Control ----------------------------------------------------
// A1 Director assigns investigations through Connect and tracks progress.
// A mission needs id, question, timestamp, source, and known assignees;
// unknown agents / missing provenance are rejected, not silently fixed.
function createMission(m) {
  if (!m || !m.id || !m.question || !m.time || !m.source)
    return { ok: false, reason: 'mission id/question/time/source required' };
  const assignees = (m.assignees || []).filter(a => AGENTS.includes(a) || a === 'ENFORCER' || a === 'TEACHER');
  if (!assignees.length) return { ok: false, reason: 'at least one known assignee required' };
  return { ok: true, mission: { id: m.id, question: m.question, time: m.time,
    source: m.source, trigger: m.trigger || 'FOUNDER_REQUEST', assignedBy: 'A1',
    coordinatedVia: 'MNQ AI Connect', assignees, status: 'ASSIGNED',
    evidence: [], disagreements: [], decisions: [], ...LIMITS } };
}
function trackMission(mission, updates = []) {
  if (!mission || !mission.id) return { status: 'NO_MISSION', ...LIMITS };
  const evidence = [...(mission.evidence || [])];
  updates.forEach(u => {
    if (u && u.agent && u.time && u.source && u.finding)
      evidence.push({ agent: u.agent, time: u.time, source: u.source,
        finding: u.finding, verified: u.verified === true });
  });
  const reported = new Set(evidence.map(e => e.agent));
  const pending = (mission.assignees || []).filter(a => !reported.has(a));
  return { ...mission, evidence, pendingAssignees: pending,
    status: pending.length ? 'IN_PROGRESS' : 'EVIDENCE_COMPLETE', ...LIMITS };
}

// --- 2. Predictive Intelligence --------------------------------------------
// Estimates are shown only when calibrated on >=20 verified outcomes with
// stated method; otherwise INSUFFICIENT_DATA and no probability is claimed.
// A prediction is never a trade signal and carries no order authority.
function predictOpportunity({ conditions = null, calibration = null } = {}) {
  if (!conditions || !conditions.instrument || !conditions.regime)
    return { capability: 'predictive-intelligence', status: 'NO_CONDITIONS_SUPPLIED',
      probability: null, ...LIMITS };
  if (!calibration || typeof calibration.verifiedOutcomes !== 'number'
      || calibration.verifiedOutcomes < MIN_CALIBRATION || !calibration.method
      || typeof calibration.hitRate !== 'number')
    return { capability: 'predictive-intelligence', status: 'INSUFFICIENT_DATA',
      probability: null, conditions,
      note: 'needs ' + MIN_CALIBRATION + ' verified outcomes + stated method; no probability claimed',
      ...LIMITS };
  return { capability: 'predictive-intelligence', status: 'CALIBRATED_ESTIMATE',
    conditions, probability: round2(calibration.hitRate),
    calibration: { verifiedOutcomes: calibration.verifiedOutcomes, method: calibration.method },
    note: 'Calibrated estimate only — not a signal, not a profit promise, no order authority',
    ...LIMITS };
}

// --- 3. Autonomous Investigations ------------------------------------------
// Triggers from supplied journal/system events create missions automatically
// (analysis only). Unknown triggers / missing provenance create nothing.
const INVESTIGATION_TRIGGERS = {
  MISSED_ENTRY: ['A8','A5','A3','A9'],
  LATE_ENTRY: ['A8','A5','A9'],
  INVALID_TARGET: ['A8','A1','A9'],
  STALE_FEED: ['A2','A9'],
  AGENT_DISCONNECTED: ['A1','A9'],
  JOURNAL_GAP: ['A8','A9'],
};
function autonomousInvestigations({ events = [] } = {}) {
  const missions = [], ignored = [];
  events.forEach(e => {
    if (!e || !INVESTIGATION_TRIGGERS[e.type] || !e.time || !e.source) {
      ignored.push({ type: e && e.type, reason: 'unknown trigger or missing time/source' }); return; }
    const r = createMission({ id: 'auto-' + e.type.toLowerCase() + '-' + e.time,
      question: 'Investigate ' + e.type + (e.detail ? ': ' + e.detail : ''),
      time: e.time, source: e.source, trigger: e.type,
      assignees: INVESTIGATION_TRIGGERS[e.type] });
    if (r.ok) missions.push(r.mission); else ignored.push({ type: e.type, reason: r.reason });
  });
  return { capability: 'autonomous-investigations', missions, ignored, ...LIMITS };
}

// --- 4. Intelligence Council -----------------------------------------------
// Teacher/Enforcer/agents compare supplied findings; disagreements are kept
// visible, only verified findings enter the consolidated recommendation,
// and the recommendation is a proposal for the founder — never auto-applied.
function intelligenceCouncil({ findings = [] } = {}) {
  const valid = findings.filter(f => f && f.agent && f.claim && f.time && f.source);
  const verified = valid.filter(f => f.verified === true);
  const byClaim = {};
  valid.forEach(f => { (byClaim[f.claim] = byClaim[f.claim] || []).push(f); });
  const disagreements = Object.entries(byClaim)
    .filter(([, fs]) => new Set(fs.map(f => f.position)).size > 1)
    .map(([claim, fs]) => ({ claim, positions: fs.map(f => ({ agent: f.agent, position: f.position })) }));
  return { capability: 'intelligence-council',
    chair: 'ENFORCER', validator: 'A8', compliance: 'A9', educator: 'TEACHER',
    findingsConsidered: valid.length, verifiedFindings: verified.length,
    disagreements,
    recommendation: verified.length
      ? { status: 'PROPOSAL_FOR_FOUNDER', basedOn: verified.map(f => f.claim),
          autoApply: false }
      : { status: 'NO_VERIFIED_FINDINGS', basedOn: [], autoApply: false },
    ...LIMITS };
}

// --- 5. Self-Diagnostic Operations -----------------------------------------
// Detects problems from supplied health evidence only; absent evidence is
// UNVERIFIABLE, never assumed healthy.
function selfDiagnostic({ feed = null, agents = null, journal = null,
    signals = null, ninjaTrader = null, dashboard = null, now = null } = {}) {
  const issues = [], unverifiable = [];
  if (!feed || typeof feed.ageSeconds !== 'number') unverifiable.push('feed freshness');
  else if (feed.ageSeconds > 120) issues.push({ code: 'STALE_FEED', ageSeconds: feed.ageSeconds,
    label: feedLabel(feed) });
  if (!agents) unverifiable.push('agent connectivity');
  else AGENTS.forEach(a => { if (!agents[a] || agents[a].connected !== true)
    issues.push({ code: 'AGENT_DISCONNECTED', agent: a }); });
  if (!journal || typeof journal.gapCount !== 'number') unverifiable.push('journal completeness');
  else if (journal.gapCount > 0) issues.push({ code: 'JOURNAL_GAP', gapCount: journal.gapCount });
  if (!signals || typeof signals.maxDelaySeconds !== 'number') unverifiable.push('signal delay');
  else if (signals.maxDelaySeconds > 60) issues.push({ code: 'DELAYED_SIGNAL',
    maxDelaySeconds: signals.maxDelaySeconds });
  if (!ninjaTrader || !dashboard) unverifiable.push('NinjaTrader-vs-dashboard reconciliation');
  else if (ninjaTrader.positionQty !== dashboard.positionQty
      || ninjaTrader.dailyPnl !== dashboard.dailyPnl)
    issues.push({ code: 'NT_DASHBOARD_DISCREPANCY',
      ninjaTrader: { qty: ninjaTrader.positionQty, pnl: ninjaTrader.dailyPnl },
      dashboard: { qty: dashboard.positionQty, pnl: dashboard.dailyPnl },
      note: 'Sim101 vs dashboard — investigate, do not auto-correct' });
  return { capability: 'self-diagnostic', checkedAt: now, issues, unverifiable,
    status: issues.length ? 'ISSUES_FOUND' : (unverifiable.length ? 'PARTIALLY_UNVERIFIABLE' : 'HEALTHY_AS_SUPPLIED'),
    feed: feedLabel(feed), ...LIMITS };
}

// --- 6. Founder Decision Center --------------------------------------------
// Verified findings + proposals + evidence + decisions awaiting founder.
// Nothing here executes; every item needs an explicit founder decision.
function founderDecisionCenter({ council = null, diagnostic = null, missions = [] } = {}) {
  const decisions = [];
  if (council && council.recommendation && council.recommendation.status === 'PROPOSAL_FOR_FOUNDER')
    decisions.push({ kind: 'COUNCIL_PROPOSAL', basedOn: council.recommendation.basedOn,
      requires: 'FOUNDER_APPROVAL' });
  if (diagnostic && diagnostic.issues)
    diagnostic.issues.forEach(i => decisions.push({ kind: 'DIAGNOSTIC_ISSUE', issue: i.code,
      requires: 'FOUNDER_REVIEW' }));
  (missions || []).filter(m => m && m.status === 'EVIDENCE_COMPLETE')
    .forEach(m => decisions.push({ kind: 'MISSION_COMPLETE', missionId: m.id,
      question: m.question, requires: 'FOUNDER_REVIEW' }));
  return { capability: 'founder-decision-center', decisionsAwaitingFounder: decisions,
    count: decisions.length, autoExecute: false, ...LIMITS };
}

function operationsSection({ missions, diagnostic, decisions, feed, lang } = {}) {
  const es = lang === 'es';
  return { title: es ? 'Centro de Operaciones de Inteligencia Autónoma'
      : 'Autonomous Intelligence Operations Center',
    feed: feedLabel(feed),
    missions: Array.isArray(missions) ? missions.length : 'NO_MISSIONS_SUPPLIED',
    diagnosticStatus: diagnostic ? diagnostic.status : 'NO_DIAGNOSTIC_SUPPLIED',
    decisionsAwaiting: decisions ? decisions.count : 'NO_DECISIONS_SUPPLIED',
    note: es ? 'Autonomía = análisis, nunca órdenes. Solo paper $369/-$600.'
      : 'Autonomy = analysis, never orders. Paper only $369/-$600.' };
}

module.exports = { LIMITS, CAPABILITIES, AGENTS, MIN_CALIBRATION, feedLabel,
  createMission, trackMission, predictOpportunity, autonomousInvestigations,
  intelligenceCouncil, selfDiagnostic, founderDecisionCenter, operationsSection };
