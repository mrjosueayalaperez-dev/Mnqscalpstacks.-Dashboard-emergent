// MNQ Intelligence Core — Phase VI central brain, inside MNQ AI Connect.
// Founder > Intelligence Core > Connect > Enforcer/Teacher > A1-A9.
// Paper only. Read-only. Learning proposes; it never self-modifies strategy,
// risk limits, or trading permissions. Nothing here invents market data,
// agent findings, or outcomes: every capability works only on supplied,
// timestamped evidence and labels what is missing or unverifiable.
const LIMITS = { maxPlannedRiskPerTrade: 369, dailyMaxLoss: -600, contracts: 1,
  paperOnly: true, canPlaceOrders: false, tradePermission: false,
  autoApply: false, selfModification: false,
  strategyChangeRequiresFounderApproval: true };
const HIERARCHY = [
  { layer: 'Founder', role: 'Vision, authority, decisions — Josue Ayala-Perez, final authority' },
  { layer: 'MNQ Intelligence Core', role: 'Persistent memory, reasoning, learning' },
  { layer: 'MNQ AI Connect', role: 'Communication, coordination, verification, oversight' },
  { layer: 'Enforcer', role: 'Operational intelligence — Teach / Watch / Command' },
  { layer: 'Teacher', role: 'Educational intelligence — Lesson / Coach / Research' },
  { layer: 'A1-A9', role: 'Research, analysis, validation, protection — read-only' },
];
const CAPABILITIES = [
  { id: 'permanent-memory', name: 'Permanent memory', status: 'IN_MEMORY_ONLY_NOT_DURABLE' },
  { id: 'collaborative-reasoning', name: 'Collaborative reasoning', status: 'LOGIC_ONLY_SUPPLIED_EVIDENCE' },
  { id: 'replay-laboratory', name: 'Market replay laboratory (no hindsight)', status: 'IMPORT_ONLY_PHASE15_PANEL' },
  { id: 'intelligence-evolution', name: 'Intelligence evolution metrics', status: 'UNAVAILABLE_NO_VERIFIED_SAMPLE_WIRED' },
  { id: 'founder-briefing', name: 'Founder briefing', status: 'WIRED_JOURNAL_TAIL_COUNTS' },
];
const INTELLIGENCES = ['Enforcer', 'Teacher', 'A1', 'A2', 'A3', 'A4', 'A5',
  'A6', 'A7', 'A8', 'A9', 'Connect'];
function feedLabel(feed) {
  if (!feed || !feed.source) return 'FEED UNVERIFIED — not real-time CME';
  if (feed.liveCme === true && feed.source === 'CME') return 'CME real-time (as supplied)';
  if (/proxy|SPX500|CFD/i.test(feed.source)) return 'SPX500 CFD proxy — not ES/MES futures, not real-time CME';
  return 'Delayed supplied tape — not real-time CME';
}

// --- 1. Permanent memory -------------------------------------------------
// Specialized memory per intelligence + one shared knowledge base, over a
// caller-supplied durable store {read():array, write(records)}. Without a
// store it is in-memory and labeled non-durable — persistence is never
// claimed without one. Records need provenance: owner, kind, timestamp,
// source. Only verified findings enter the shared base; unverified records
// stay in the owner's specialized memory, labeled.
const FORBIDDEN_KEYS = /strategy|risk|permission|secret|password|api[_-]?key|dailyMaxLoss|maxPlannedRisk|tradePermission/i;
const MEMORY_KINDS = ['session', 'conversation', 'mistake', 'discovery', 'finding', 'lesson'];
function sanitize(rec) {
  if (!rec || typeof rec !== 'object') return null;
  const out = {};
  Object.entries(rec).forEach(([k, v]) => { if (!FORBIDDEN_KEYS.test(k)) out[k] = v; });
  return out;
}
function createIntelligenceMemory(store) {
  const durable = !!(store && typeof store.read === 'function' && typeof store.write === 'function');
  let records = durable ? (store.read() || []) : [];
  return { durable,
    remember(entry) {
      const clean = sanitize(entry);
      if (!clean || !INTELLIGENCES.includes(clean.owner))
        return { recorded: false, reason: 'owner must be Enforcer/Teacher/A1-A9/Connect' };
      if (!MEMORY_KINDS.includes(clean.kind))
        return { recorded: false, reason: 'kind must be one of ' + MEMORY_KINDS.join('/') };
      if (!clean.timestamp || !clean.source || !clean.summary)
        return { recorded: false, reason: 'timestamp, source and summary required (provenance)' };
      const record = { ...clean, verified: clean.verified === true,
        shared: clean.verified === true, // only verified enters shared base
        recordedAt: clean.recordedAt || null };
      records.push(record);
      if (durable) store.write(records);
      return { recorded: true, durable, shared: record.shared, count: records.length };
    },
    specialized(owner) { return records.filter(r => r.owner === owner); },
    sharedBase() { return records.filter(r => r.shared); },
    recall(query) {
      const q = String(query || '').toLowerCase();
      if (!q) return [];
      return records.filter(r => JSON.stringify(r).toLowerCase().includes(q));
    },
    contradictions() {
      // Same topic, opposing verified conclusions -> surface, never resolve silently.
      const byTopic = {};
      records.filter(r => r.shared && r.topic && r.conclusion).forEach(r => {
        (byTopic[r.topic] = byTopic[r.topic] || new Set()).add(r.conclusion); });
      return Object.entries(byTopic).filter(([, s]) => s.size > 1)
        .map(([topic, s]) => ({ topic, conclusions: [...s], resolution: 'FOUNDER_REVIEW' }));
    },
    apply() { return { applied: false,
      reason: 'NO_SELF_MODIFICATION — founder approval + separate PR required' }; } };
}

// --- 2. Collaborative reasoning ------------------------------------------
// Agents investigate one question together from supplied claims only. Each
// claim can be challenged by another intelligence; A8 validates, A9 checks
// compliance, Connect coordinates. Output separates validated findings,
// challenged/unresolved claims, and missing evidence. No claim is invented
// and no majority vote turns an unvalidated claim into a finding.
function collaborativeReasoning({ question = null, claims = [], challenges = [] } = {}) {
  const challengedIds = new Set(challenges.map(c => c && c.claimId).filter(Boolean));
  const validated = [], unresolved = [], missingEvidence = [];
  claims.forEach(c => {
    if (!c || !c.id || !c.by || !c.statement) { missingEvidence.push('malformed claim'); return; }
    if (!c.evidence || !c.timestamp) {
      unresolved.push({ id: c.id, by: c.by, statement: c.statement,
        reason: 'no timestamped evidence supplied' });
      missingEvidence.push(c.id + ': evidence/timestamp'); return; }
    if (challengedIds.has(c.id) && c.a8Validated !== true) {
      unresolved.push({ id: c.id, by: c.by, statement: c.statement,
        reason: 'challenged and not A8-validated',
        challengedBy: challenges.filter(x => x.claimId === c.id).map(x => x.by) });
      return; }
    if (c.a8Validated === true && c.a9Compliant !== false) validated.push(
      { id: c.id, by: c.by, statement: c.statement, evidence: c.evidence, timestamp: c.timestamp });
    else unresolved.push({ id: c.id, by: c.by, statement: c.statement,
      reason: c.a9Compliant === false ? 'A9 compliance objection' : 'awaiting A8 validation' });
  });
  if (!claims.length) missingEvidence.push('no claims supplied — nothing to reason over');
  return { capability: 'collaborative-reasoning', question,
    coordinator: 'MNQ AI Connect', validator: 'A8', compliance: 'A9',
    validatedFindings: validated, unresolved, missingEvidence,
    verdict: validated.length && !unresolved.length ? 'VALIDATED'
      : validated.length ? 'PARTIALLY_VALIDATED' : 'UNVERIFIABLE',
    ...LIMITS };
}

// --- 3. Market replay laboratory -----------------------------------------
// Reconstruct a session from supplied timestamped events. No hindsight:
// stateAt(T) exposes only events at or before T; later outcomes are
// structurally invisible until the cursor passes them. Missed-opportunity
// investigation replays what was knowable at each decision point.
function createReplay(events) {
  const timeline = (events || []).filter(e => e && e.time)
    .slice().sort((a, b) => Date.parse(a.time) - Date.parse(b.time));
  return { eventCount: timeline.length,
    stateAt(time) {
      const t = Date.parse(time);
      const visible = timeline.filter(e => Date.parse(e.time) <= t);
      return { cursor: time, visibleCount: visible.length,
        hiddenFutureCount: timeline.length - visible.length,
        events: visible, hindsightBiasGuard: true,
        note: 'Only information available at the cursor is exposed.' };
    },
    investigateMissed() {
      // A missed entry is knowable only from its own timestamped record.
      return timeline.filter(e => e.qualified && /PAUSED|POSITION_ALREADY_OPEN|BLOCKED/i.test(e.reason || ''))
        .map(e => ({ time: e.time, instrument: e.instrument || 'MNQ', reason: e.reason,
          knowableAt: e.time, evidence: e.evidence || null,
          classification: e.evidence ? 'MISSED_QUALIFIED' : 'UNVERIFIABLE' }));
    },
    outcomeAfter(time) {
      // Explicitly separate: outcomes are revealed only when asked by name,
      // never mixed into stateAt.
      const t = Date.parse(time);
      return timeline.filter(e => Date.parse(e.time) > t && e.outcome)
        .map(e => ({ time: e.time, outcome: e.outcome }));
    } };
}

// --- 4. Intelligence evolution -------------------------------------------
// Measure each intelligence over time from supplied verified outcomes only.
// Accuracy needs a minimum sample; below it the honest label is
// INSUFFICIENT_DATA, never a percentage dressed as knowledge.
const MIN_SAMPLE = 10;
function intelligenceEvolution({ outcomes = [] } = {}) {
  const byAgent = {};
  outcomes.forEach(o => {
    if (!o || !o.agent || o.verified !== true || typeof o.correct !== 'boolean') return;
    const a = byAgent[o.agent] = byAgent[o.agent] || { n: 0, correct: 0, useful: 0, first: o.time || null, last: o.time || null };
    a.n += 1; if (o.correct) a.correct += 1; if (o.useful === true) a.useful += 1;
    if (o.time) a.last = o.time;
  });
  const agents = {};
  INTELLIGENCES.forEach(id => {
    const a = byAgent[id];
    if (!a || a.n < MIN_SAMPLE) agents[id] = { sample: a ? a.n : 0,
      status: 'INSUFFICIENT_DATA', accuracy: null,
      note: 'needs ' + MIN_SAMPLE + ' verified outcomes before accuracy is claimed' };
    else agents[id] = { sample: a.n, status: 'MEASURED',
      accuracy: Math.round((a.correct / a.n) * 1000) / 10,
      usefulness: Math.round((a.useful / a.n) * 1000) / 10,
      window: { first: a.first, last: a.last } };
  });
  return { capability: 'intelligence-evolution', minSample: MIN_SAMPLE, agents,
    unverifiedOutcomesIgnored: outcomes.filter(o => !o || o.verified !== true).length,
    ...LIMITS };
}

// --- 5. Founder briefing ---------------------------------------------------
// Enforcer presents the overnight review from supplied findings only;
// Teacher lessons come only from validated scenarios. Counts in the
// greeting are computed from the supplied evidence, never scripted.
function founderBriefing({ date = null, overnight = {}, reasoning = null,
    evolution = null, feed = null } = {}) {
  const executions = (overnight.executions || []).length;
  const exits = overnight.exits || [];
  const pnl = Math.round(exits.reduce((s, x) => s + (Number(x.pnl) || 0), 0) * 100) / 100;
  const missed = (overnight.rejections || [])
    .filter(r => r && r.qualified && /PAUSED|POSITION_ALREADY_OPEN|BLOCKED/i.test(r.reason || ''));
  const validated = reasoning ? reasoning.validatedFindings.length : 0;
  const unresolved = reasoning ? reasoning.unresolved.length : 0;
  const lessons = reasoning ? reasoning.validatedFindings.map(f => ({
    lesson: 'Validated scenario: ' + f.statement, source: f.id,
    forUniversity: true, simulatedOnly: true })) : [];
  const greetingEn = 'Good morning, Josue. I have reviewed the overnight paper session: '
    + executions + ' execution(s), ' + exits.length + ' exit(s), realized $' + pnl
    + ' from supplied journal exits. ' + missed.length + ' potential missed entr'
    + (missed.length === 1 ? 'y' : 'ies') + ', ' + validated + ' validated finding(s), '
    + unresolved + ' unresolved item(s) for your review.';
  const greetingEs = 'Buenos días, Josue. Revisé la sesión paper de la noche: '
    + executions + ' ejecución(es), ' + exits.length + ' salida(s), realizado $' + pnl
    + ' de salidas del diario suministradas. ' + missed.length + ' posible(s) entrada(s) perdida(s), '
    + validated + ' hallazgo(s) validado(s), ' + unresolved + ' punto(s) sin resolver para su revisión.';
  return { title: 'MNQ Intelligence Core — Founder Briefing', date,
    feed: feedLabel(feed), greetingEn, greetingEs,
    overnight: { executions, exits: exits.length, realizedPnl: pnl,
      pnlSource: 'supplied journal exits only' },
    missedEntries: missed.map(m => ({ time: m.time || null, reason: m.reason })),
    validatedFindings: validated, unresolvedItems: unresolved,
    evolutionMeasured: evolution
      ? Object.entries(evolution.agents).filter(([, a]) => a.status === 'MEASURED').map(([id]) => id)
      : [],
    teacherLessons: lessons,
    recommendations: unresolved
      ? [{ proposal: 'Resolve unresolved items before any strategy discussion',
           requiresFounderApproval: true, autoApply: false }]
      : [{ proposal: 'No change proposed — no unresolved adverse evidence supplied',
           requiresFounderApproval: true, autoApply: false }],
    ...LIMITS };
}

module.exports = { LIMITS, HIERARCHY, CAPABILITIES, INTELLIGENCES, MEMORY_KINDS,
  MIN_SAMPLE, feedLabel, createIntelligenceMemory, collaborativeReasoning,
  createReplay, intelligenceEvolution, founderBriefing };
