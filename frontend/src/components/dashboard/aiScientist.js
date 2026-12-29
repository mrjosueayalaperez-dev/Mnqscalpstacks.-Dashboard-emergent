// M&Q AI Scientist v0.1 (Dec 26, 2026) — RESEARCH ONLY.
// Reuses Phase VII Research Lab (researchLab.js); does not duplicate it.
// Strategy B frozen/unchanged, only approved operational signal strategy.
// No live/broker/arm/orders, no auto-apply, no recurring AI expense:
// this module is deterministic local logic over supplied evidence only.
// Delayed/simulated/proxy labeled; missing/leakage/duplicate/excess-risk
// rejected. No fabricated performance: promotion needs 60 sessions +
// 200 observations/candidate (Zelator Phase 2.2), MNQ/ES separate.
//
// Repair Dec 26 (MNQ 1. independent acceptance, 7 failures): strict
// evidence validation is now integrated into BOTH the experiment and
// challenger paths (previously validateObservations was not called by
// either). Duplicate, mixed-symbol, invalid-timestamp, overlapping and
// unverified records are rejected; any rejection propagates
// UNVERIFIABLE and suppresses performance/comparability. Promotion
// eligibility requires 200 UNIQUE out-of-sample observations AND 60
// qualifying sessions, single symbol. A8/A9 council status is only
// verifiable with explicit timestamped evidence records from each.
const lab = require('./researchLab');

const SAFEGUARDS = { tradePermission: false, canPlaceOrders: false,
  can_place_orders: false, autoApply: false, execution: 'NONE',
  researchOnly: true, paperOnly: true, brokerAccess: false,
  accountArming: false, strategyBUnchanged: true,
  maxPlannedRiskPerTrade: 369, dailyMaxLoss: -600, contracts: 1,
  recurringAiExpense: false, adoptionRequiresFounderApproval: true };
const PROMOTION = { minSessions: 60, minObservationsPerCandidate: 200,
  separateBySymbol: true, status: 'BLOCKED' };
// Honest Phase 2/2.1/2.2 record (Dec 26, 2026 evidence package).
const PHASE2_EVIDENCE = {
  journalEntriesRecovered: 23068, executions: 30, exits: 30,
  pairedTradesSample: 30, requiredObservations: 200, requiredSessions: 60,
  zelatorVerdict: 'FAIL', candidatePromotion: 'BLOCKED',
  phantomRestartRecoveryExcluded: true,
  unverifiedManualCloseUsd: 150, unverifiedManualCloseIncluded: false,
  discrepanciesOpen: 'D1-D6 founder adjudication owed',
  dataLabel: 'DELAYED / SIMULATED — not real-time CME',
  note: 'Sample insufficient; no candidate promoted; no performance claimed' };
const FROZEN_STRATEGY_B = { name: 'Strategy B (frozen)', symbol: 'MNQ',
  contracts: 1, maxPlannedRiskPerTrade: 369, dailyMaxLoss: -600,
  mutableByScientist: false };
const COMPONENTS = [
  { id: 'ai-researcher', en: 'AI Researcher — documented hypotheses from verified observations', es: 'Investigador IA — hipótesis documentadas desde observaciones verificadas', status: 'LOGIC_READY_NO_LIVE_FEED' },
  { id: 'ai-scientist', en: 'AI Scientist — tests hypotheses on historical/replay data', es: 'Científico IA — prueba hipótesis con datos históricos/replay', status: 'LOGIC_READY_SUPPLIED_DATA_ONLY' },
  { id: 'experiment-engine', en: 'Experiment Engine — chronological train / out-of-sample', es: 'Motor de Experimentos — entrenamiento cronológico / fuera de muestra', status: 'LOGIC_READY' },
  { id: 'strategy-challenger', en: 'Strategy Challenger — vs frozen Strategy B', es: 'Retador de Estrategia — vs Estrategia B congelada', status: 'INSUFFICIENT_SAMPLE' },
  { id: 'research-council', en: 'Research Council — A8 validation, A9 watch-only compliance', es: 'Consejo de Investigación — validación A8, cumplimiento A9 solo observación', status: 'LOGIC_READY' },
  { id: 'research-dashboard', en: 'Research Dashboard — experiments, evidence, failures, founder decisions EN/ES', es: 'Panel de Investigación — experimentos, evidencia, fallos, decisiones del fundador EN/ES', status: 'THIS_PANEL' },
];

function registerHypothesis(h) {
  const problems = [];
  if (!h || !h.id) problems.push('id required');
  if (!h || !h.description) problems.push('description required');
  if (!h || !h.observation || !h.observation.source || !h.observation.time)
    problems.push('verified observation source+time required');
  if (h && h.observation && h.observation.time &&
      !Number.isFinite(Date.parse(h.observation.time)))
    problems.push('observation timestamp invalid');
  if (h && h.plannedRisk !== undefined &&
      (typeof h.plannedRisk !== 'number' || !Number.isFinite(h.plannedRisk)
       || h.plannedRisk < 0 || h.plannedRisk > 369))
    problems.push('planned risk exceeds $369 cap');
  if (h && h.symbol && !['MNQ', 'ES'].includes(h.symbol))
    problems.push('symbol must be MNQ or ES (separate samples)');
  return { ok: !problems.length, problems,
    hypothesis: problems.length ? null : { ...h, status: 'REGISTERED_RESEARCH_ONLY' },
    ...SAFEGUARDS };
}

// Reject missing evidence, invalid timestamps, duplicates, future leakage
// (feature known at/after outcome), excess planned risk.
function validateObservations(observations = []) {
  const valid = [], rejected = [], seen = new Set();
  observations.forEach((o, i) => {
    const reject = reason => rejected.push({ index: i, reason });
    if (!o || !o.id || !o.source || !o.time) return reject('missing id/source/time evidence');
    if (seen.has(o.id)) return reject('duplicate observation id');
    seen.add(o.id);
    const t = Date.parse(o.time);
    if (!Number.isFinite(t)) return reject('invalid timestamp');
    if (o.featureTime || o.outcomeTime) {
      const f = Date.parse(o.featureTime), out = Date.parse(o.outcomeTime);
      if (!Number.isFinite(f) || !Number.isFinite(out) || f >= out)
        return reject('FUTURE_DATA_LEAKAGE feature at/after outcome');
    }
    if (o.plannedRisk !== undefined &&
        (typeof o.plannedRisk !== 'number' || !Number.isFinite(o.plannedRisk)
         || o.plannedRisk < 0 || o.plannedRisk > 369))
      return reject('planned risk exceeds $369 cap');
    valid.push(o);
  });
  return { valid, rejected, ...SAFEGUARDS };
}

const parseTs = v => (typeof v === 'string' && v.trim() ? Date.parse(v) : NaN);

// STRICT evidence validation for experiment/challenger records.
// Every record must carry: unique id, single expected symbol,
// verified===true, source, session identifier (sessionId or
// sessionDate), valid signalTime < entryTime < exitTime, finite PnL,
// plannedRisk within $369. Duplicate ids AND duplicate content
// fingerprints, mixed symbols, invalid timestamps, overlapping
// holding periods and unverified records are all rejected. Any
// rejection makes the whole evidence set UNVERIFIABLE — callers must
// propagate that and suppress performance/comparability claims.
function validateEvidenceRecords(records = [], { symbol = 'MNQ' } = {}) {
  const rejected = [], seenIds = new Set(), seenPrints = new Set();
  const candidates = [];
  (Array.isArray(records) ? records : []).forEach((r, i) => {
    const reject = reason => rejected.push({ index: i, id: r && r.id, reason });
    if (!r || typeof r !== 'object') return reject('missing record');
    if (!r.id) return reject('missing record id evidence');
    if (seenIds.has(r.id)) return reject('duplicate record id');
    seenIds.add(r.id);
    if (!r.symbol) return reject('missing symbol evidence');
    if (r.symbol !== symbol)
      return reject('mixed-symbol record: ' + r.symbol + ' in ' + symbol + ' sample');
    if (r.verified !== true) return reject('unverified record');
    if (!r.source) return reject('missing source evidence');
    const session = r.sessionId || r.sessionDate;
    if (!session) return reject('missing session evidence');
    const signal = parseTs(r.signalTime), entry = parseTs(r.entryTime),
      exit = parseTs(r.exitTime);
    if (![signal, entry, exit].every(Number.isFinite))
      return reject('invalid timestamp');
    if (!(signal < entry && entry < exit))
      return reject('LOOKAHEAD: signal/entry/exit not strictly chronological');
    if (r.featureTime || r.outcomeTime) {
      const f = parseTs(r.featureTime), o = parseTs(r.outcomeTime);
      if (!Number.isFinite(f) || !Number.isFinite(o) || f >= o)
        return reject('FUTURE_DATA_LEAKAGE feature at/after outcome');
    }
    const pnl = typeof r.grossPnl === 'number' ? r.grossPnl : r.pnl;
    if (!Number.isFinite(pnl)) return reject('missing finite pnl evidence');
    if (typeof r.plannedRisk !== 'number' || !Number.isFinite(r.plannedRisk)
        || r.plannedRisk < 0 || r.plannedRisk > 369)
      return reject('planned risk missing or exceeds $369 cap');
    const print = [r.symbol, entry, exit, pnl].join('|');
    if (seenPrints.has(print)) return reject('duplicate record content');
    seenPrints.add(print);
    candidates.push({ ...r, _entry: entry, _exit: exit, _session: String(session) });
  });
  // Overlapping holding periods (one position at a time): sorted by
  // entry, a record entering before the prior exit overlaps.
  candidates.sort((a, b) => a._entry - b._entry || a._exit - b._exit);
  const valid = [];
  let lastExit = -Infinity;
  candidates.forEach(r => {
    if (r._entry < lastExit) {
      rejected.push({ id: r.id, reason: 'overlapping record: entry before prior exit' });
      return;
    }
    lastExit = r._exit;
    valid.push(r);
  });
  const sessions = new Set(valid.map(r => r._session));
  return { valid, rejected, uniqueObservations: valid.length,
    qualifyingSessions: sessions.size, symbol,
    status: rejected.length ? 'UNVERIFIABLE' : 'VERIFIED',
    ...SAFEGUARDS };
}

// Promotion eligibility: 200 unique OOS + 60 qualifying sessions,
// verified single-symbol evidence only. Eligibility is NOT promotion:
// promotion stays BLOCKED pending A8/A9 + founder approval.
function promotionEligibility(evidence) {
  const eligible = !!evidence && evidence.status === 'VERIFIED'
    && evidence.uniqueObservations >= PROMOTION.minObservationsPerCandidate
    && evidence.qualifyingSessions >= PROMOTION.minSessions;
  return { eligible, promotion: 'BLOCKED',
    requiredOos: PROMOTION.minObservationsPerCandidate,
    requiredSessions: PROMOTION.minSessions,
    uniqueObservations: evidence ? evidence.uniqueObservations : 0,
    qualifyingSessions: evidence ? evidence.qualifyingSessions : 0,
    note: eligible
      ? 'Eligible for A8/A9 review + founder decision — not promoted, not auto-applied'
      : 'Not eligible: needs 200 unique OOS observations and 60 qualifying sessions',
    ...SAFEGUARDS };
}

// Chronological split only — never shuffled. Optional purge gap (ms)
// between train end and OOS start to prevent boundary leakage.
function chronologicalSplit(records = [], { oosFraction = 0.3, purgeMs = 0 } = {}) {
  const sorted = [...records]
    .filter(r => r && Number.isFinite(Date.parse(r.entryTime || r.time)))
    .sort((a, b) => Date.parse(a.entryTime || a.time) - Date.parse(b.entryTime || b.time));
  const cut = Math.max(0, Math.floor(sorted.length * (1 - oosFraction)));
  const train = sorted.slice(0, cut);
  let oos = sorted.slice(cut);
  if (purgeMs > 0 && train.length) {
    const boundary = Date.parse(train[train.length - 1].entryTime || train[train.length - 1].time) + purgeMs;
    oos = oos.filter(r => Date.parse(r.entryTime || r.time) >= boundary);
  }
  const noOverlap = !train.length || !oos.length ||
    Date.parse(train[train.length - 1].entryTime || train[train.length - 1].time) <
    Date.parse(oos[0].entryTime || oos[0].time);
  return { train, oos, chronological: true, shuffled: false, noOverlap, ...SAFEGUARDS };
}

function runExperiment({ hypothesis = null, records = [], assumptions = null, feed = null } = {}) {
  const reg = registerHypothesis(hypothesis);
  if (!reg.ok) return { status: 'REJECTED', problems: reg.problems,
    performance: null, promotion: 'BLOCKED', ...SAFEGUARDS };
  const symbol = hypothesis.symbol || 'MNQ';
  // Strict evidence gate BEFORE any measurement; UNVERIFIABLE propagates.
  const evidence = validateEvidenceRecords(records, { symbol });
  if (!assumptions || typeof assumptions.feesPerTrade !== 'number'
      || typeof assumptions.slippagePerTrade !== 'number')
    return { status: 'UNVERIFIABLE', hypothesisId: hypothesis.id, symbol,
      problems: ['feesPerTrade and slippagePerTrade assumptions required'],
      evidenceStatus: 'UNVERIFIABLE', performance: null,
      invalidRecords: evidence.rejected, promotion: 'BLOCKED',
      dataLabel: lab.feedLabel(feed), ...SAFEGUARDS };
  if (evidence.status === 'UNVERIFIABLE')
    return { status: 'UNVERIFIABLE', hypothesisId: hypothesis.id, symbol,
      evidenceStatus: 'UNVERIFIABLE', performance: null,
      performanceNote: 'UNVERIFIABLE evidence — performance not claimed',
      invalidRecords: evidence.rejected,
      uniqueObservations: evidence.uniqueObservations,
      qualifyingSessions: evidence.qualifyingSessions,
      promotion: 'BLOCKED', dataLabel: lab.feedLabel(feed), ...SAFEGUARDS };
  const { train, oos, noOverlap } = chronologicalSplit(evidence.valid);
  const trainResult = lab.backtest({ hypothesis, records: train, assumptions, feed });
  const oosResult = lab.backtest({ hypothesis, records: oos, assumptions, feed });
  if (trainResult.status === 'UNVERIFIABLE' || oosResult.status === 'UNVERIFIABLE')
    return { status: 'UNVERIFIABLE', hypothesisId: hypothesis.id, symbol,
      evidenceStatus: 'UNVERIFIABLE', performance: null,
      invalidRecords: [...(trainResult.invalidRecords || []), ...(oosResult.invalidRecords || [])],
      promotion: 'BLOCKED', dataLabel: lab.feedLabel(feed), ...SAFEGUARDS };
  const oosEvidence = { status: 'VERIFIED',
    uniqueObservations: oos.length,
    qualifyingSessions: new Set(oos.map(r => r._session)).size };
  const eligibility = promotionEligibility(oosEvidence);
  const insufficient = !eligibility.eligible;
  return { status: insufficient ? 'INSUFFICIENT_DATA' : 'MEASURED_RESEARCH_ONLY',
    hypothesisId: hypothesis.id, symbol,
    evidenceStatus: 'VERIFIED',
    trainSample: trainResult.validRecords, oosSample: oosResult.validRecords,
    uniqueOosObservations: oosEvidence.uniqueObservations,
    qualifyingSessions: oosEvidence.qualifyingSessions,
    requiredOos: PROMOTION.minObservationsPerCandidate,
    requiredSessions: PROMOTION.minSessions, noOverlap,
    promotionEligible: eligibility.eligible,
    dataLabel: lab.feedLabel(feed),
    // Suppress performance claims below promotion sample — honest, not hidden:
    performance: insufficient ? null : oosResult.performance,
    performanceNote: insufficient
      ? 'INSUFFICIENT_DATA: performance not claimed below 200 unique OOS observations and 60 qualifying sessions'
      : 'Historical supplied records only — not a profit promise',
    invalidRecords: [...(trainResult.invalidRecords || []), ...(oosResult.invalidRecords || [])],
    promotion: 'BLOCKED', ...SAFEGUARDS };
}

function challengerVsFrozenB({ strategyB = null, challenger = null } = {}) {
  const symbol = FROZEN_STRATEGY_B.symbol;
  const bEvidence = validateEvidenceRecords(
    strategyB && Array.isArray(strategyB.trades) ? strategyB.trades : [], { symbol });
  const cEvidence = validateEvidenceRecords(
    challenger && Array.isArray(challenger.trades) ? challenger.trades : [], { symbol });
  const unverifiable = bEvidence.status === 'UNVERIFIABLE'
    || cEvidence.status === 'UNVERIFIABLE'
    || !strategyB || !challenger;
  const bElig = promotionEligibility(bEvidence);
  const cElig = promotionEligibility(cEvidence);
  const comparable = !unverifiable && bElig.eligible && cElig.eligible;
  const cmp = comparable
    ? lab.challengerComparison({ strategyB, challenger })
    : { capability: 'strategy-challenger', isolatedPaperOnly: true,
        strategyB: { name: (strategyB && strategyB.name) || 'Strategy B',
          sample: bEvidence.uniqueObservations,
          qualifyingSessions: bEvidence.qualifyingSessions,
          status: bEvidence.status },
        challenger: { name: (challenger && challenger.name) || 'challenger',
          sample: cEvidence.uniqueObservations,
          qualifyingSessions: cEvidence.qualifyingSessions,
          status: cEvidence.status },
        comparable: false,
        verdict: unverifiable
          ? 'UNVERIFIABLE — rejected evidence on one or both sides; not comparable'
          : 'NOT_COMPARABLE — needs 200 unique observations and 60 qualifying sessions on both sides',
        operationalStrategyUnchanged: true };
  return { ...cmp, comparable,
    evidenceStatus: unverifiable ? 'UNVERIFIABLE' : 'VERIFIED',
    invalidRecords: [...bEvidence.rejected, ...cEvidence.rejected],
    promotionEligible: comparable,
    frozen: FROZEN_STRATEGY_B, promotion: 'BLOCKED',
    ...SAFEGUARDS };
}

// A8/A9 verifiability: a claim is validated only with explicit,
// timestamped evidence records from A8 (status VALIDATED) AND A9
// (status COMPLIANT, watch-only). Self-asserted booleans
// (a8Validated/a9Compliant) are NOT sufficient.
function councilEvidenceRecord(rec, by, status) {
  return !!rec && rec.by === by && rec.status === status
    && typeof rec.evidence === 'string' && rec.evidence.length > 0
    && Number.isFinite(parseTs(rec.timestamp));
}
function researchCouncilReview({ proposal = null, claims = [], challenges = [] } = {}) {
  const enriched = claims.map(cl => {
    if (!cl || typeof cl !== 'object') return cl;
    const a8Ok = councilEvidenceRecord(cl.a8, 'A8', 'VALIDATED');
    const a9Ok = councilEvidenceRecord(cl.a9, 'A9', 'COMPLIANT');
    return { ...cl, a8Validated: a8Ok, a9Compliant: a9Ok,
      _a8Verifiable: a8Ok, _a9Verifiable: a9Ok };
  });
  const council = lab.researchCouncil({ proposal, claims: enriched, challenges });
  const a8Verifiable = enriched.length > 0
    && enriched.every(cl => cl && cl._a8Verifiable);
  const a9Verifiable = enriched.length > 0
    && enriched.every(cl => cl && cl._a9Verifiable);
  const presentable = council.recommendation
    && council.recommendation.action === 'PRESENT_TO_FOUNDER'
    && a8Verifiable && a9Verifiable;
  return { ...council,
    recommendation: presentable ? council.recommendation
      : { action: 'CONTINUE_RESEARCH', autoApply: false,
          note: 'A8 validation and A9 compliance must both be verifiable with timestamped evidence — no adoption proposed' },
    a8Validator: true, a8Verifiable, a9WatchOnly: true, a9Verifiable,
    a9TradePermission: false, ...SAFEGUARDS };
}

function scientistSection(lang) {
  const es = lang === 'es';
  return { title: es ? 'Científico IA M&Q v0.1 — solo investigación'
      : 'M&Q AI Scientist v0.1 — Research Only',
    components: COMPONENTS.map(c => ({ id: c.id, name: es ? c.es : c.en, status: c.status })),
    evidence: PHASE2_EVIDENCE, promotion: PROMOTION,
    failures: es
      ? ['Veredicto Zelator Fase 2.2: FAIL — promoción BLOQUEADA',
         'Muestra 30 vs 200 requeridas; 60 sesiones requeridas',
         'Cierre manual +$150 no verificado, excluido',
         'Discrepancias D1–D6 pendientes del fundador']
      : ['Zelator Phase 2.2 verdict: FAIL — promotion BLOCKED',
         'Sample 30 vs 200 required; 60 sessions required',
         'Manual +$150 close unverified, excluded',
         'Discrepancies D1–D6 awaiting founder adjudication'],
    founderDecisions: es
      ? ['Adjudicar D1–D6', 'Aprobar cualquier promoción futura (PR separado)']
      : ['Adjudicate D1–D6', 'Approve any future promotion (separate PR)'],
    note: es ? 'Estrategia B congelada · $369 / -$600 · datos retrasados/simulados etiquetados · sin órdenes'
      : 'Strategy B frozen · $369 / -$600 · delayed/simulated labeled · no orders',
    ...SAFEGUARDS };
}

module.exports = { SAFEGUARDS, PROMOTION, PHASE2_EVIDENCE, FROZEN_STRATEGY_B,
  COMPONENTS, registerHypothesis, validateObservations,
  validateEvidenceRecords, promotionEligibility, chronologicalSplit,
  runExperiment, challengerVsFrozenB, researchCouncilReview, scientistSection };
