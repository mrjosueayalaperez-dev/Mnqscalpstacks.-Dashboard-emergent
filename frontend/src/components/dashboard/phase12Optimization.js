// Phase XII — Intelligence Optimization (Dec 23, 2026).
// Benchmarking, continuous learning, market adaptation, execution
// reconciliation, collective-intelligence consistency and performance
// optimization for the three intelligences (Scout/Analyst/Guardian), the
// nine agents (A1-A9), Enforcer and Teacher. Supplied, timestamped,
// verified evidence only: accuracy rates need a minimum verified sample,
// mistakes become knowledge only after independent validation, regime
// adaptation is a proposal (never an unauthorized strategy change),
// reconciliation is UNVERIFIABLE without NinjaTrader simulation records,
// disagreements stay visible (no majority vote), and latency claims need
// supplied timings. Paper only: 1 MNQ, $369/trade, -$600 daily (founder
// Dec 17, 2026 ruling). Nothing here can place orders, modify risk or
// strategy, or self-apply a change; adoption needs founder approval and a
// separate PR. Delayed/proxy data is never labeled real-time CME.
const LIMITS = { maxPlannedRiskPerTrade: 369, dailyMaxLoss: -600, contracts: 1,
  paperOnly: true, canPlaceOrders: false, canModifyRisk: false,
  canModifyStrategy: false, tradePermission: false, autoApply: false,
  autonomousTradingAuthority: false, forecastIsSignal: false };

const CAPABILITIES = ['intelligence-benchmarking', 'continuous-learning',
  'market-adaptation', 'execution-reconciliation', 'collective-intelligence',
  'performance-optimization'];

const INTELLIGENCES = ['SCOUT', 'ANALYST', 'GUARDIAN'];
const AGENTS = ['A1', 'A2', 'A3', 'A4', 'A5', 'A6', 'A7', 'A8', 'A9'];
const CHARACTERS = ['ENFORCER', 'TEACHER'];
const PARTICIPANTS = [...INTELLIGENCES, ...AGENTS, ...CHARACTERS];

const MIN_BENCHMARK = 10;      // verified outcomes before an accuracy rate
const MIN_CATEGORY = 5;        // verified outcomes before a weakness claim
const PRICE_TOLERANCE = 0.25;  // one MNQ/ES tick for reconciliation matches
const DEFAULT_LATENCY_BUDGET_MS = 2000;

const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const supplied = (r) => Boolean(r && r.time && r.source);
const verifiedRecord = (r) => supplied(r) && r.verified === true;

function feedLabel(feed) {
  if (feed && feed.liveCme === true && /CME/i.test(String(feed.source || '')))
    return `${feed.source} (real-time CME, as supplied)`;
  if (feed && feed.source)
    return `${feed.source} — delayed/proxy, not real-time CME`;
  return 'FEED UNVERIFIED — not real-time CME';
}

// 1. Intelligence benchmarking: accuracy + weaknesses per intelligence,
// from supplied verified outcome records only. No rate below the sample
// guard; unverified/unsourced records are counted as rejected, not scored.
function intelligenceBenchmark(input) {
  const records = (input && input.records) || [];
  if (!records.length)
    return { capability: 'intelligence-benchmarking', status: 'NO_RECORDS_SUPPLIED',
      benchmarks: [], rejected: 0, ...LIMITS };
  const byName = {};
  let rejected = 0;
  records.forEach((r) => {
    const name = String((r && (r.intelligence || r.agent)) || '').toUpperCase();
    const correct = r && (r.correct === true || r.outcome === 'CORRECT') ? true
      : r && (r.correct === false || r.outcome === 'INCORRECT') ? false : null;
    if (!PARTICIPANTS.includes(name) || correct === null || !verifiedRecord(r)) {
      rejected += 1; return;
    }
    const b = byName[name] || (byName[name] =
      { intelligence: name, evaluated: 0, correct: 0, categories: {} });
    b.evaluated += 1; if (correct) b.correct += 1;
    const cat = String(r.category || 'UNSPECIFIED').toUpperCase();
    const c = b.categories[cat] || (b.categories[cat] = { evaluated: 0, correct: 0 });
    c.evaluated += 1; if (correct) c.correct += 1;
  });
  const benchmarks = Object.values(byName).map((b) => {
    const enough = b.evaluated >= MIN_BENCHMARK;
    const weaknesses = Object.entries(b.categories)
      .filter(([, c]) => c.evaluated >= MIN_CATEGORY && c.correct / c.evaluated < 0.5)
      .map(([category, c]) => ({ category, evaluated: c.evaluated,
        accuracy: c.correct / c.evaluated }));
    return { intelligence: b.intelligence, evaluated: b.evaluated,
      status: enough ? 'MEASURED' : 'INSUFFICIENT_DATA',
      accuracy: enough ? b.correct / b.evaluated : null,
      weaknesses, minSample: MIN_BENCHMARK };
  }).sort((a, b) => a.intelligence.localeCompare(b.intelligence));
  return { capability: 'intelligence-benchmarking',
    status: benchmarks.some((b) => b.status === 'MEASURED')
      ? 'BENCHMARKED_FROM_VERIFIED_RECORDS' : 'INSUFFICIENT_DATA',
    benchmarks, rejected, feed: feedLabel(input && input.feed), ...LIMITS };
}

// 2. Continuous learning: only independently validated mistakes become
// reusable knowledge. Records are sanitized (strategy/risk/permission
// keys stripped), stored as proposals; apply() always refuses — learning
// never self-modifies operational logic.
const FORBIDDEN_KEYS = /strategy|risk|permission|order|live|secret|key|password/i;
function sanitize(record) {
  const out = {};
  Object.entries(record || {}).forEach(([k, v]) => {
    if (!FORBIDDEN_KEYS.test(k)) out[k] = v;
  });
  return out;
}
function continuousLearning(input) {
  const mistakes = (input && input.mistakes) || [];
  if (!mistakes.length)
    return { capability: 'continuous-learning', status: 'NO_MISTAKES_SUPPLIED',
      knowledge: [], rejected: [], ...LIMITS };
  const knowledge = [], rejected = [];
  mistakes.forEach((m) => {
    const validated = m && m.validated === true && m.validatedBy &&
      ['A8', 'ZELATOR', 'FOUNDER'].includes(String(m.validatedBy).toUpperCase());
    if (!verifiedRecord(m) || !validated || !m.lesson) {
      rejected.push({ id: (m && m.id) || null,
        reason: !verifiedRecord(m) ? 'UNVERIFIED_OR_UNSOURCED'
          : !validated ? 'NOT_INDEPENDENTLY_VALIDATED' : 'NO_LESSON_SUPPLIED' });
      return;
    }
    knowledge.push({ ...sanitize({ id: m.id || null, time: m.time,
      source: m.source, intelligence: m.intelligence || m.agent || null,
      category: m.category || 'UNSPECIFIED', lesson: m.lesson,
      validatedBy: String(m.validatedBy).toUpperCase() }),
      status: 'PROPOSAL_FOR_FOUNDER', autoApply: false });
  });
  return { capability: 'continuous-learning',
    status: knowledge.length ? 'KNOWLEDGE_PROPOSED' : 'NO_VALIDATED_MISTAKES',
    knowledge, rejected,
    apply: () => ({ applied: false, reason: 'NO_SELF_MODIFICATION' }),
    ...LIMITS };
}

// 3. Market adaptation: detect a regime shift from supplied verified
// regime observations and propose an adaptation. A proposal only —
// Strategy B, risk and permissions never change without founder approval.
function marketAdaptation(input) {
  const obs = ((input && input.observations) || []).filter(verifiedRecord);
  if (obs.length < 2)
    return { capability: 'market-adaptation', status: 'INSUFFICIENT_DATA',
      currentRegime: null, proposal: null, ...LIMITS };
  const regimes = obs.map((o) => String(o.regime || 'UNKNOWN').toUpperCase());
  const current = regimes[regimes.length - 1];
  const prior = regimes.slice(0, -1);
  const priorDominant = prior.sort((a, b) =>
    prior.filter((r) => r === b).length - prior.filter((r) => r === a).length)[0];
  const shifted = current !== 'UNKNOWN' && priorDominant &&
    current !== priorDominant;
  return { capability: 'market-adaptation',
    status: shifted ? 'REGIME_SHIFT_PROPOSAL' : 'NO_SHIFT_DETECTED',
    currentRegime: current, priorRegime: priorDominant || null,
    observations: obs.length, feed: feedLabel(input && input.feed),
    proposal: shifted ? { kind: 'ADAPTATION_PROPOSAL_FOR_FOUNDER',
      from: priorDominant, to: current, autoApply: false,
      strategyChangeAuthorized: false,
      note: 'Recognition only — no unauthorized strategy modification.' } : null,
    ...LIMITS };
}

// 4. Execution reconciliation: six-chart markers vs NinjaTrader
// simulation records. Without NT records this is UNVERIFIABLE (Sim101
// AddOn uncompiled) — never claimed reconciled. TP2 is analytical /
// display-only, not a journal or NT fill field.
function executionReconciliation(input) {
  const markers = (input && input.chartMarkers) || [];
  const nt = (input && input.ninjaTraderRecords) || null;
  if (!nt || !nt.length)
    return { capability: 'execution-reconciliation', status: 'UNVERIFIABLE',
      reason: 'NO_NINJATRADER_SIMULATION_RECORDS_SUPPLIED',
      chartMarkers: markers.length, matched: 0, discrepancies: [],
      tp2: 'ANALYTICAL_DISPLAY_ONLY_NOT_A_FILL_FIELD', ...LIMITS };
  const discrepancies = [];
  let matched = 0;
  const used = new Set();
  markers.forEach((m) => {
    const idx = nt.findIndex((r, i) => !used.has(i) && r &&
      String(r.instrument || 'MNQ').toUpperCase() ===
        String(m.instrument || 'MNQ').toUpperCase() &&
      String(r.side || '').toUpperCase() === String(m.side || '').toUpperCase() &&
      num(r.price) !== null && num(m.price) !== null &&
      Math.abs(r.price - m.price) <= PRICE_TOLERANCE);
    if (idx >= 0) { used.add(idx); matched += 1; }
    else discrepancies.push({ kind: 'CHART_MARKER_WITHOUT_NT_RECORD',
      marker: { instrument: m.instrument || 'MNQ', side: m.side || null,
        price: num(m.price), role: m.role || null } });
  });
  nt.forEach((r, i) => {
    if (!used.has(i)) discrepancies.push({ kind: 'NT_RECORD_WITHOUT_CHART_MARKER',
      record: { instrument: r.instrument || 'MNQ', side: r.side || null,
        price: num(r.price) } });
  });
  return { capability: 'execution-reconciliation',
    status: discrepancies.length ? 'DISCREPANCIES_FOUND' : 'RECONCILED',
    chartMarkers: markers.length, ninjaTraderRecords: nt.length,
    matched, discrepancies, simulationOnly: true,
    tp2: 'ANALYTICAL_DISPLAY_ONLY_NOT_A_FILL_FIELD', ...LIMITS };
}

// 5. Collective intelligence: do Scout/Analyst/Guardian, A1-A9, Enforcer
// and Teacher exchange consistent evidence? Same evidenceId must carry
// the same conclusion; conflicts stay visible, missing participants are
// named, and there is no majority-vote override.
function collectiveIntelligence(input) {
  const findings = ((input && input.findings) || []).filter(supplied);
  if (!findings.length)
    return { capability: 'collective-intelligence', status: 'NO_FINDINGS_SUPPLIED',
      present: [], missing: PARTICIPANTS.slice(), conflicts: [], ...LIMITS };
  const present = [...new Set(findings.map((f) =>
    String(f.participant || f.intelligence || f.agent || '').toUpperCase())
    .filter((p) => PARTICIPANTS.includes(p)))];
  const byEvidence = {};
  findings.forEach((f) => {
    if (!f.evidenceId || !f.conclusion) return;
    const list = byEvidence[f.evidenceId] || (byEvidence[f.evidenceId] = []);
    list.push({ participant: String(f.participant || f.intelligence || f.agent || '')
      .toUpperCase(), conclusion: String(f.conclusion).toUpperCase(),
      verified: f.verified === true });
  });
  const conflicts = Object.entries(byEvidence)
    .filter(([, list]) => new Set(list.map((x) => x.conclusion)).size > 1)
    .map(([evidenceId, list]) => ({ evidenceId, positions: list,
      resolution: 'INVESTIGATION_REQUIRED_NO_MAJORITY_VOTE' }));
  const missing = PARTICIPANTS.filter((p) => !present.includes(p));
  return { capability: 'collective-intelligence',
    status: conflicts.length ? 'CONFLICTS_VISIBLE'
      : missing.length ? 'INCOMPLETE_PARTICIPATION' : 'CONSISTENT_EVIDENCE',
    present, missing, conflicts, autoApply: false, ...LIMITS };
}

// 6. Performance optimization: supplied timings only. Flags components
// over the latency budget and redundant AI processing (same prompt hash
// computed repeatedly). Recommendations only; nothing is reconfigured.
function performanceOptimization(input) {
  const timings = ((input && input.timings) || [])
    .filter((t) => t && t.component && num(t.ms) !== null);
  if (!timings.length)
    return { capability: 'performance-optimization', status: 'NO_TIMINGS_SUPPLIED',
      overBudget: [], redundantAiCalls: [], recommendations: [], ...LIMITS };
  const budget = num(input && input.latencyBudgetMs) || DEFAULT_LATENCY_BUDGET_MS;
  const overBudget = timings.filter((t) => t.ms > budget)
    .map((t) => ({ component: t.component, ms: t.ms, budgetMs: budget }));
  const hashes = {};
  timings.forEach((t) => {
    if (t.promptHash) hashes[t.promptHash] = (hashes[t.promptHash] || 0) + 1;
  });
  const redundantAiCalls = Object.entries(hashes)
    .filter(([, n]) => n > 1)
    .map(([promptHash, calls]) => ({ promptHash, calls, avoidable: calls - 1 }));
  const recommendations = [
    ...overBudget.map((o) => `Profile ${o.component}: ${o.ms}ms over ${budget}ms budget`),
    ...redundantAiCalls.map((r) =>
      `Cache/reuse AI result for prompt ${r.promptHash}: ${r.avoidable} redundant call(s)`),
  ];
  return { capability: 'performance-optimization',
    status: recommendations.length ? 'OPTIMIZATIONS_PROPOSED' : 'WITHIN_BUDGET',
    measured: timings.length, latencyBudgetMs: budget,
    slowestMs: Math.max(...timings.map((t) => t.ms)),
    overBudget, redundantAiCalls, recommendations, autoApply: false, ...LIMITS };
}

// EN/ES section summary for the Command Center panel.
function phase12Section(input) {
  const lang = (input && input.lang) === 'es' ? 'es' : 'en';
  const bench = intelligenceBenchmark(input);
  const learn = continuousLearning(input);
  const adapt = marketAdaptation(input);
  const recon = executionReconciliation(input);
  const collective = collectiveIntelligence(input);
  const perf = performanceOptimization(input);
  return { capability: 'phase12-optimization-section', lang,
    title: lang === 'es' ? 'Fase XII — Optimización de Inteligencia'
      : 'Phase XII — Intelligence Optimization',
    subtitle: lang === 'es'
      ? 'Solo paper · $369 / -$600 · propuestas, nunca cambios automáticos'
      : 'Paper only · $369 / -$600 · proposals, never automatic changes',
    feed: feedLabel(input && input.feed),
    statuses: { benchmarking: bench.status, learning: learn.status,
      adaptation: adapt.status, reconciliation: recon.status,
      collective: collective.status, performance: perf.status },
    benchmarking: bench, learning: learn, adaptation: adapt,
    reconciliation: recon, collective, performance: perf,
    validation: 'ZELATOR_PASS_FAIL_PENDING_NOT_VALIDATED', ...LIMITS };
}

module.exports = { LIMITS, CAPABILITIES, INTELLIGENCES, AGENTS, CHARACTERS,
  PARTICIPANTS, MIN_BENCHMARK, MIN_CATEGORY, PRICE_TOLERANCE, feedLabel,
  intelligenceBenchmark, continuousLearning, marketAdaptation,
  executionReconciliation, collectiveIntelligence, performanceOptimization,
  phase12Section };
