// MNQ Strategy Research & Development Laboratory — Phase VII.
// Isolated from operational execution: experiments run on supplied,
// timestamped evidence / isolated paper records only. Strategy B is never
// modified here; adoption of any experimental strategy requires founder
// approval and a separate PR. Nothing invents market data, patterns,
// backtest fills, or performance. Delayed/proxy data is never labeled
// real-time CME, and backtests on it are labeled accordingly.
const LIMITS = { maxPlannedRiskPerTrade: 369, dailyMaxLoss: -600, contracts: 1,
  paperOnly: true, isolatedFromExecution: true, canPlaceOrders: false,
  tradePermission: false, operationalStrategyModified: false,
  autoApply: false, selfModification: false,
  adoptionRequiresFounderApproval: true };
const CAPABILITIES = [
  { id: 'strategy-discovery', name: 'Strategy Discovery Engine', status: 'LOGIC_ONLY_NO_OBSERVATIONS_WIRED' },
  { id: 'historical-backtesting', name: 'Historical Backtesting Engine', status: 'LOGIC_ONLY_NO_RECORDS_WIRED' },
  { id: 'market-regime', name: 'Market Regime Intelligence', status: 'SEPARATE_PANEL_OBSERVE_ONLY_LAB_NOT_FED' },
  { id: 'strategy-challenger', name: 'Strategy Challenger (isolated paper)', status: 'LOGIC_ONLY_NO_CHALLENGER_WIRED' },
  { id: 'research-council', name: 'Research Council', status: 'LOGIC_ONLY_NO_COUNCIL_REVIEW_WIRED' },
];
const MIN_SAMPLE = 10;
function feedLabel(feed) {
  if (!feed || !feed.source) return 'FEED UNVERIFIED — not real-time CME';
  if (feed.liveCme === true && feed.source === 'CME') return 'CME real-time (as supplied)';
  if (/proxy|SPX500|CFD/i.test(feed.source)) return 'SPX500 CFD proxy — not ES/MES futures, not real-time CME';
  return 'Delayed supplied tape — not real-time CME';
}
const round2 = n => Math.round(n * 100) / 100;

// --- 1. Strategy Discovery -------------------------------------------------
// Recurring patterns are counted from supplied timestamped observations
// only. A pattern becomes a *hypothesis* (never a strategy) only with a
// minimum sample and at least one verified outcome; otherwise it stays
// INSUFFICIENT_DATA. No pattern is invented from absent data.
function discoverPatterns({ observations = [] } = {}) {
  const byPattern = {}; const rejected = [];
  observations.forEach(o => {
    if (!o || !o.pattern || !o.time || !o.source) { rejected.push('missing pattern/time/source'); return; }
    const p = byPattern[o.pattern] = byPattern[o.pattern] ||
      { pattern: o.pattern, n: 0, verifiedOutcomes: 0, wins: 0, instruments: new Set(), sources: new Set() };
    p.n += 1; p.instruments.add(o.instrument || 'MNQ'); p.sources.add(o.source);
    if (o.verifiedOutcome === true && typeof o.win === 'boolean') {
      p.verifiedOutcomes += 1; if (o.win) p.wins += 1; }
  });
  const patterns = Object.values(byPattern).map(p => ({
    pattern: p.pattern, observations: p.n, verifiedOutcomes: p.verifiedOutcomes,
    instruments: [...p.instruments], sources: [...p.sources],
    status: p.verifiedOutcomes >= MIN_SAMPLE ? 'HYPOTHESIS_READY_FOR_BACKTEST'
      : 'INSUFFICIENT_DATA',
    winRate: p.verifiedOutcomes >= MIN_SAMPLE
      ? round2((p.wins / p.verifiedOutcomes) * 100) : null,
    note: p.verifiedOutcomes >= MIN_SAMPLE
      ? 'Hypothesis only — backtest + Research Council + founder approval before any use'
      : 'needs ' + MIN_SAMPLE + ' verified outcomes; no rate claimed' }));
  return { capability: 'strategy-discovery', patterns,
    rejectedObservations: rejected.length, ...LIMITS };
}

// --- 2. Historical Backtesting ---------------------------------------------
// Evaluates a hypothesis against supplied historical records. Guards:
// signal must precede entry (no lookahead), fees+slippage assumptions must
// be stated or the result is UNVERIFIABLE, data source is labeled, and
// performance is reported with sample size — never as a profit promise.
function backtest({ hypothesis = null, records = [], assumptions = null, feed = null } = {}) {
  const problems = [];
  if (!hypothesis || !hypothesis.id || !hypothesis.description)
    problems.push('hypothesis id + description required');
  if (!assumptions || typeof assumptions.feesPerTrade !== 'number'
      || typeof assumptions.slippagePerTrade !== 'number')
    problems.push('feesPerTrade and slippagePerTrade assumptions required');
  const valid = [], invalid = [];
  records.forEach(r => {
    if (!r || !r.signalTime || !r.entryTime || typeof r.grossPnl !== 'number') {
      invalid.push({ reason: 'missing signalTime/entryTime/grossPnl' }); return; }
    if (Date.parse(r.signalTime) >= Date.parse(r.entryTime)) {
      invalid.push({ reason: 'LOOKAHEAD: signal not before entry', signalTime: r.signalTime }); return; }
    if (typeof r.plannedRisk === 'number' && r.plannedRisk > LIMITS.maxPlannedRiskPerTrade) {
      invalid.push({ reason: 'planned risk exceeds $369 cap', plannedRisk: r.plannedRisk }); return; }
    valid.push(r);
  });
  if (problems.length || !valid.length) return { capability: 'historical-backtesting',
    hypothesis, status: 'UNVERIFIABLE', problems,
    validRecords: valid.length, invalidRecords: invalid,
    dataSource: feedLabel(feed), performance: null, ...LIMITS };
  const cost = assumptions.feesPerTrade + assumptions.slippagePerTrade;
  const nets = valid.map(r => r.grossPnl - cost);
  const wins = nets.filter(n => n > 0).length;
  let equity = 0, peak = 0, maxDrawdown = 0;
  nets.forEach(n => { equity += n; peak = Math.max(peak, equity);
    maxDrawdown = Math.min(maxDrawdown, equity - peak); });
  return { capability: 'historical-backtesting', hypothesis,
    status: valid.length >= MIN_SAMPLE ? 'MEASURED' : 'INSUFFICIENT_DATA',
    dataSource: feedLabel(feed), assumptions,
    validRecords: valid.length, invalidRecords: invalid,
    performance: { sample: valid.length, netPnl: round2(nets.reduce((a, b) => a + b, 0)),
      winRate: valid.length >= MIN_SAMPLE ? round2((wins / valid.length) * 100) : null,
      maxDrawdown: round2(maxDrawdown),
      note: 'Historical supplied records only — not a profit promise, not live performance' },
    ...LIMITS };
}

// --- 3. Market Regime Intelligence -----------------------------------------
// Transparent thresholds on supplied metrics; missing metrics = UNKNOWN,
// never guessed. Performance by regime comes only from supplied trades
// carrying a regime label.
function classifyRegime(metrics) {
  if (!metrics || typeof metrics.trendStrength !== 'number'
      || typeof metrics.volatility !== 'number')
    return { regime: 'UNKNOWN', reason: 'trendStrength + volatility metrics required' };
  if (metrics.volatility >= 0.8) return { regime: 'VOLATILE', metrics };
  if (Math.abs(metrics.trendStrength) >= 0.6)
    return { regime: metrics.trendStrength > 0 ? 'TRENDING_UP' : 'TRENDING_DOWN', metrics };
  return { regime: 'RANGING', metrics };
}
function regimePerformance({ trades = [] } = {}) {
  const by = {};
  trades.forEach(t => {
    if (!t || !t.regime || typeof t.pnl !== 'number' || t.verified !== true) return;
    const r = by[t.regime] = by[t.regime] || { n: 0, pnl: 0, wins: 0 };
    r.n += 1; r.pnl += t.pnl; if (t.pnl > 0) r.wins += 1; });
  const regimes = {};
  Object.entries(by).forEach(([k, r]) => { regimes[k] = { sample: r.n,
    netPnl: round2(r.pnl),
    winRate: r.n >= MIN_SAMPLE ? round2((r.wins / r.n) * 100) : null,
    status: r.n >= MIN_SAMPLE ? 'MEASURED' : 'INSUFFICIENT_DATA' }; });
  return { capability: 'market-regime', regimes,
    unverifiedTradesIgnored: trades.filter(t => !t || t.verified !== true).length,
    ...LIMITS };
}

// --- 4. Strategy Challenger --------------------------------------------------
// Experimental strategies run in isolated paper records alongside Strategy B
// without touching it. Comparison uses supplied verified results for both;
// the challenger can never place orders, change risk, or auto-adopt.
function challengerComparison({ strategyB = null, challenger = null } = {}) {
  const summarize = s => {
    if (!s || !Array.isArray(s.trades)) return null;
    const v = s.trades.filter(t => t && t.verified === true && typeof t.pnl === 'number');
    return { name: s.name || 'unnamed', sample: v.length,
      netPnl: round2(v.reduce((a, t) => a + t.pnl, 0)),
      winRate: v.length >= MIN_SAMPLE
        ? round2((v.filter(t => t.pnl > 0).length / v.length) * 100) : null,
      status: v.length >= MIN_SAMPLE ? 'MEASURED' : 'INSUFFICIENT_DATA' }; };
  const b = summarize(strategyB), c = summarize(challenger);
  const comparable = !!(b && c && b.status === 'MEASURED' && c.status === 'MEASURED');
  return { capability: 'strategy-challenger', isolatedPaperOnly: true,
    strategyB: b, challenger: c, comparable,
    verdict: comparable
      ? 'COMPARABLE — present to Research Council; adoption requires founder approval'
      : 'NOT_COMPARABLE — insufficient verified sample on one or both sides',
    operationalStrategyUnchanged: true, ...LIMITS };
}

// --- 5. Research Council -----------------------------------------------------
// Enforcer + A1-A9 investigate a proposal from supplied claims/challenges;
// A8 validates, A9 checks compliance. Output is a founder-facing finding
// set with proposals only — the council cannot adopt or execute anything.
function researchCouncil({ proposal = null, claims = [], challenges = [] } = {}) {
  const challenged = new Set(challenges.map(x => x && x.claimId).filter(Boolean));
  const validated = [], unresolved = [], missing = [];
  claims.forEach(cl => {
    if (!cl || !cl.id || !cl.by || !cl.statement) { missing.push('malformed claim'); return; }
    if (!cl.evidence || !cl.timestamp) {
      unresolved.push({ id: cl.id, by: cl.by, reason: 'no timestamped evidence' });
      missing.push(cl.id + ': evidence/timestamp'); return; }
    if (challenged.has(cl.id) && cl.a8Validated !== true) {
      unresolved.push({ id: cl.id, by: cl.by, reason: 'challenged, not A8-validated',
        challengedBy: challenges.filter(x => x.claimId === cl.id).map(x => x.by) }); return; }
    if (cl.a8Validated === true && cl.a9Compliant !== false)
      validated.push({ id: cl.id, by: cl.by, statement: cl.statement, evidence: cl.evidence });
    else unresolved.push({ id: cl.id, by: cl.by,
      reason: cl.a9Compliant === false ? 'A9 compliance objection' : 'awaiting A8 validation' });
  });
  if (!claims.length) missing.push('no claims supplied');
  return { capability: 'research-council', proposal,
    chair: 'Enforcer', validator: 'A8', compliance: 'A9',
    validatedFindings: validated, unresolved, missingEvidence: missing,
    recommendation: validated.length && !unresolved.length
      ? { action: 'PRESENT_TO_FOUNDER', autoApply: false,
          note: 'Adoption requires founder approval + separate PR; lab cannot adopt' }
      : { action: 'CONTINUE_RESEARCH', autoApply: false,
          note: 'Unresolved or missing evidence — no adoption proposed' },
    ...LIMITS };
}

function labSection({ discovery, backtestResult, regimes, challenger, council, feed, lang } = {}) {
  const es = lang === 'es';
  return { title: es ? 'Laboratorio de Investigación y Desarrollo de Estrategias MNQ'
      : 'MNQ Strategy Research & Development Laboratory',
    feed: feedLabel(feed), isolated: true,
    experiments: (discovery ? discovery.patterns.length : 0),
    hypothesesReady: discovery
      ? discovery.patterns.filter(p => p.status === 'HYPOTHESIS_READY_FOR_BACKTEST').length : 0,
    backtestStatus: backtestResult ? backtestResult.status : 'NO_BACKTEST_SUPPLIED',
    regimesMeasured: regimes
      ? Object.values(regimes.regimes).filter(r => r.status === 'MEASURED').length : 0,
    challengerVerdict: challenger ? challenger.verdict : 'NO_CHALLENGER_SUPPLIED',
    councilAction: council ? council.recommendation.action : 'NO_COUNCIL_REVIEW_SUPPLIED',
    note: es ? 'Aislado de la ejecución operativa · solo paper · adopción requiere aprobación del fundador'
      : 'Isolated from operational execution · paper only · adoption requires founder approval',
    ...LIMITS };
}

module.exports = { LIMITS, CAPABILITIES, MIN_SAMPLE, feedLabel,
  discoverPatterns, backtest, classifyRegime, regimePerformance,
  challengerComparison, researchCouncil, labSection };
