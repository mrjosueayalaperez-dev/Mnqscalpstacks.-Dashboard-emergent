// M&Q AI Scientist v0.1 (Dec 26, 2026) — RESEARCH ONLY.
// Reuses Phase VII Research Lab (researchLab.js); does not duplicate it.
// Strategy B frozen/unchanged, only approved operational signal strategy.
// No live/broker/arm/orders, no auto-apply, no recurring AI expense:
// this module is deterministic local logic over supplied evidence only.
// Delayed/simulated/proxy labeled; missing/leakage/duplicate/excess-risk
// rejected. No fabricated performance: promotion needs 60 sessions +
// 200 observations/candidate (Zelator Phase 2.2), MNQ/ES separate.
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
  if (h && typeof h.plannedRisk === 'number' && h.plannedRisk > 369)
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
    if (o.featureTime && o.outcomeTime &&
        Date.parse(o.featureTime) >= Date.parse(o.outcomeTime))
      return reject('FUTURE_DATA_LEAKAGE feature at/after outcome');
    if (typeof o.plannedRisk === 'number' && o.plannedRisk > 369)
      return reject('planned risk exceeds $369 cap');
    valid.push(o);
  });
  return { valid, rejected, ...SAFEGUARDS };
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
    performance: null, ...SAFEGUARDS };
  const { train, oos, noOverlap } = chronologicalSplit(records);
  const trainResult = lab.backtest({ hypothesis, records: train, assumptions, feed });
  const oosResult = lab.backtest({ hypothesis, records: oos, assumptions, feed });
  const insufficient = oosResult.validRecords < PROMOTION.minObservationsPerCandidate;
  return { status: insufficient ? 'INSUFFICIENT_DATA' : 'MEASURED_RESEARCH_ONLY',
    hypothesisId: hypothesis.id, symbol: hypothesis.symbol || 'MNQ',
    trainSample: trainResult.validRecords, oosSample: oosResult.validRecords,
    requiredOos: PROMOTION.minObservationsPerCandidate, noOverlap,
    dataLabel: lab.feedLabel(feed),
    // Suppress performance claims below promotion sample — honest, not hidden:
    performance: insufficient ? null : oosResult.performance,
    performanceNote: insufficient
      ? 'INSUFFICIENT_DATA: performance not claimed below 200 OOS observations'
      : 'Historical supplied records only — not a profit promise',
    invalidRecords: [...(trainResult.invalidRecords || []), ...(oosResult.invalidRecords || [])],
    promotion: 'BLOCKED', ...SAFEGUARDS };
}

function challengerVsFrozenB({ strategyB = null, challenger = null } = {}) {
  const cmp = lab.challengerComparison({ strategyB, challenger });
  return { ...cmp, frozen: FROZEN_STRATEGY_B, promotion: 'BLOCKED',
    ...SAFEGUARDS };
}

function researchCouncilReview({ proposal = null, claims = [], challenges = [] } = {}) {
  const council = lab.researchCouncil({ proposal, claims, challenges });
  return { ...council, a8Validator: true, a9WatchOnly: true,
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
  COMPONENTS, registerHypothesis, validateObservations, chronologicalSplit,
  runExperiment, challengerVsFrozenB, researchCouncilReview, scientistSection };
