// Phase VI 6.1 + 6.2 — Coordinated Intelligence & Performance Optimization.
// Paper only. Read-only. Founder approval mandatory for strategy/risk change.
const LIMITS = { maxPlannedRiskPerTrade: 369, dailyMaxLoss: -600, contracts: 1,
  paperOnly: true, canPlaceOrders: false, tradePermission: false };
const ROADMAP = [
  { id: '6.1', name: 'Intelligence coordination', owner: 'A1 Director / Connect', status: 'LOGIC_ONLY_SUPPLIED_EVIDENCE' },
  { id: '6.2', name: 'Market performance intelligence', owner: 'A8 Validator', status: 'LOGIC_ONLY_SUPPLIED_EVIDENCE' },
  { id: '6.3', name: 'System integrity', owner: 'A9 Sentinel / Connect', status: 'NEXT' },
  { id: '6.4', name: 'NinjaTrader simulation integration', owner: 'Moose', status: 'BLOCKED_SIM101_COMPILE' },
  { id: '6.5', name: 'Continuous learning', owner: 'Connect', status: 'PARTIAL_MORNING_BRIEFING' },
  { id: '6.6', name: 'Advanced AI personalities', owner: 'Enforcer/Teacher', status: 'NEXT' },
];
const RESPONSIBILITIES = { Enforcer: 'Operational intelligence', Teacher: 'Education and coaching',
  A1: 'Agent coordination', A8: 'Performance investigation', A9: 'Protection and compliance',
  Connect: 'Communication, verification and oversight', Founder: 'Final authority' };
const AGENT_IDS = ['A1','A2','A3','A4','A5','A6','A7','A8','A9'];
function feedLabel(feed) {
  if (!feed || !feed.source) return 'FEED UNVERIFIED — not real-time CME';
  if (feed.liveCme === true && feed.source === 'CME') return 'CME real-time (as supplied)';
  if (/proxy|SPX500|CFD/i.test(feed.source)) return 'SPX500 CFD proxy — not ES/MES futures, not real-time CME';
  return 'Delayed supplied tape — not real-time CME';
}
// 6.1: one shared, timestamped evidence packet every agent reads from.
function sharedEvidencePacket({ evidence = [], agentReports = [], createdAt = null } = {}) {
  const byId = {}; agentReports.forEach(r => { if (r && r.agent) byId[r.agent] = r; });
  const missing = AGENT_IDS.filter(id => !byId[id]);
  const unsigned = AGENT_IDS.filter(id => byId[id] && !(byId[id].signed && byId[id].timestamp));
  const flags = [];
  if (byId.A8 && /DISCREPANCY|UNVERIFIABLE/i.test(byId.A8.status || '')) flags.push('A8_DISCREPANCY');
  if (byId.A9 && /VIOLATION/i.test(byId.A9.status || '')) flags.push('A9_VIOLATION');
  const verified = missing.length === 0 && unsigned.length === 0 && flags.length === 0;
  return { phase: 'VI-6.1', createdAt, evidenceCount: evidence.length,
    agentsReporting: AGENT_IDS.filter(id => byId[id]), missing, unsigned, flags,
    connectVerification: verified ? 'VERIFIED' : 'UNVERIFIABLE',
    enforcerReads: true, teacherReads: true, readOnly: true, ...LIMITS };
}
// 6.2: A8 independently compares paper executions vs supplied market history.
function a8PerformanceReview({ executions = [], exits = [], rejections = [] } = {}) {
  const findings = { missedEntries: [], lateEntries: [], invalidTargets: [],
    prematureExits: [], validExecutions: [], unverifiable: [] };
  rejections.forEach(r => {
    if (r && r.qualified && /PAUSED|POSITION_ALREADY_OPEN|BLOCKED/i.test(r.reason || ''))
      findings.missedEntries.push({ time: r.time || null, reason: r.reason, instrument: r.instrument || 'MNQ' });
  });
  executions.forEach(e => {
    if (!e || e.entry == null || e.stop == null || e.target == null) {
      findings.unverifiable.push({ time: (e && e.time) || null, reason: 'missing entry/stop/target' }); return; }
    const width = e.operativeWidth || null;
    const targetDistance = Math.abs(e.target - e.entry);
    let ok = true;
    if (width && targetDistance > 2 * width) { ok = false;
      findings.invalidTargets.push({ time: e.time || null, entry: e.entry, target: e.target,
        targetDistance, operativeWidth: width, reason: 'target beyond 2x operative width (stale/far)' }); }
    if (e.signalTime && e.time) {
      const lagSec = (Date.parse(e.time) - Date.parse(e.signalTime)) / 1000;
      if (Number.isFinite(lagSec) && lagSec > 120) { ok = false;
        findings.lateEntries.push({ time: e.time, signalTime: e.signalTime, lagSec }); } }
    if (ok) findings.validExecutions.push({ time: e.time || null, entry: e.entry });
  });
  exits.forEach(x => {
    if (x && /TIME|MANUAL/i.test(x.reason || '') && x.targetReached === false && x.stopReached === false)
      findings.prematureExits.push({ time: x.time || null, reason: x.reason, pnl: x.pnl ?? null });
    else if (x && x.reason == null) findings.unverifiable.push({ time: x.time || null, reason: 'exit without reason' });
  });
  return { phase: 'VI-6.2', validator: 'A8', independent: true, findings,
    counts: Object.fromEntries(Object.entries(findings).map(([k, v]) => [k, v.length])),
    canPlaceOrders: false, strategyChangeRequiresFounderApproval: true };
}
function recommendationsFrom(review) {
  const c = review.counts, recs = [];
  if (c.missedEntries) recs.push({ proposal: 'Arm sharp / alert on qualified-while-paused', evidence: c.missedEntries + ' missed qualified', requiresFounderApproval: true });
  if (c.invalidTargets) recs.push({ proposal: 'Keep stale-target fix; audit far targets nightly', evidence: c.invalidTargets + ' invalid targets', requiresFounderApproval: true });
  if (c.lateEntries) recs.push({ proposal: 'Investigate signal-to-execution lag', evidence: c.lateEntries + ' late entries', requiresFounderApproval: true });
  if (c.unverifiable) recs.push({ proposal: 'Close journal evidence gaps before trusting metrics', evidence: c.unverifiable + ' unverifiable', requiresFounderApproval: true });
  if (!recs.length) recs.push({ proposal: 'No change proposed — insufficient adverse evidence', evidence: '0 adverse findings', requiresFounderApproval: true });
  return recs;
}
// Morning briefing: overnight, missed + why, agent performance, proposals.
function morningBriefing({ date = null, overnight = {}, agentReports = [], feed = null } = {}) {
  const packet = sharedEvidencePacket({ evidence: overnight.evidence || [], agentReports, createdAt: date });
  const review = a8PerformanceReview(overnight);
  const pnl = (overnight.exits || []).reduce((s, x) => s + (Number(x.pnl) || 0), 0);
  return { title: 'MNQ Command Center — Morning Briefing', phase: 'VI', date,
    feed: feedLabel(feed),
    overnight: { executions: (overnight.executions || []).length, exits: (overnight.exits || []).length,
      realizedPnl: Math.round(pnl * 100) / 100, pnlSource: 'supplied journal exits only' },
    missed: review.findings.missedEntries,
    whyMissed: [...new Set(review.findings.missedEntries.map(m => m.reason))],
    a8Review: review, agentPerformance: packet,
    recommendations: recommendationsFrom(review),
    greetingEn: 'Good morning, Josue. Overnight paper review ready — evidence first, no strategy change without your approval.',
    greetingEs: 'Buenos días, Josue. Revisión paper de la noche lista — evidencia primero, ningún cambio de estrategia sin su aprobación.',
    ...LIMITS, strategyChangeRequiresFounderApproval: true };
}
module.exports = { LIMITS, ROADMAP, RESPONSIBILITIES, feedLabel,
  sharedEvidencePacket, a8PerformanceReview, recommendationsFrom, morningBriefing };
// 6.5 Continuous learning: persistent memory + proposals, NO self-modification.
const FORBIDDEN_KEYS = /strategy|risk|permission|secret|password|api[_-]?key|dailyMaxLoss|maxPlannedRisk/i;
function sanitizeMemoryRecord(rec) {
  if (!rec || typeof rec !== 'object') return null;
  const out = {};
  Object.entries(rec).forEach(([k, v]) => { if (!FORBIDDEN_KEYS.test(k)) out[k] = v; });
  return out;
}
// Storage adapter: caller supplies durable store {read():array, write(records)}.
// In-memory default is labeled non-durable; never claim persistence without store.
function createLearningMemory(store) {
  const durable = !!(store && typeof store.read === 'function' && typeof store.write === 'function');
  let records = durable ? (store.read() || []) : [];
  return { durable,
    record(entry) { const clean = sanitizeMemoryRecord(entry);
      if (!clean || !clean.date) return { recorded: false, reason: 'date required / forbidden-only record' };
      records.push({ ...clean, recordedAt: clean.recordedAt || null });
      if (durable) store.write(records);
      return { recorded: true, durable, count: records.length }; },
    all() { return records.slice(); },
    // Learning = measure + propose only. Applying is structurally impossible here.
    propose() { const byKind = {};
      records.forEach(r => { (r.findings || []).forEach(f => { byKind[f] = (byKind[f] || 0) + 1; }); });
      return Object.entries(byKind).map(([finding, count]) => ({
        proposal: 'Review recurring finding: ' + finding, evidence: count + ' recorded session(s)',
        requiresFounderApproval: true, autoApply: false, selfModification: false })); },
    apply() { return { applied: false, reason: 'NO_SELF_MODIFICATION — founder approval + separate PR required' }; } };
}
function weeklyReview(memory) {
  const records = memory && memory.all ? memory.all() : [];
  return { sessions: records.length, durable: !!(memory && memory.durable),
    proposals: memory && memory.propose ? memory.propose() : [],
    autoApply: false, selfModification: false, requiresFounderApproval: true };
}
module.exports.createLearningMemory = createLearningMemory;
module.exports.sanitizeMemoryRecord = sanitizeMemoryRecord;
module.exports.weeklyReview = weeklyReview;
