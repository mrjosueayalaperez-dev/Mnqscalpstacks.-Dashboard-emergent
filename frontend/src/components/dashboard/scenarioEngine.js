// Phase X — Predictive Intelligence & Market Simulation Engine.
// First build: Market Scenario Engine. Forecasts are possibilities to
// evaluate, never confirmed signals and never order authority. Everything
// operates on supplied, timestamped, provenance-carrying evidence; levels
// are never invented and probabilities are claimed only with calibration.
// Paper only: 1 MNQ, $369/trade, -$600 daily. Delayed/proxy data is never
// labeled real-time CME; ES remains monitor/teach until its own feed and
// instrument-specific risk approval exist.
const LIMITS = { maxPlannedRiskPerTrade: 369, dailyMaxLoss: -600, contracts: 1,
  paperOnly: true, canPlaceOrders: false, tradePermission: false,
  forecastIsSignal: false, autoApply: false, selfModification: false,
  founderApprovalRequired: true };
const CAPABILITIES = [
  { id: 'market-scenario-engine', name: 'Market Scenario Engine (MNQ + ES)', status: 'LOGIC_ONLY_NO_STRUCTURE_WIRED' },
  { id: 'probability-intelligence', name: 'Probability Intelligence (calibrated only)', status: 'UNAVAILABLE_NO_CALIBRATION_SUPPLIED' },
  { id: 'virtual-trading-laboratory', name: 'Virtual Trading Laboratory (supplied decisions)', status: 'LOGIC_ONLY_NO_DECISIONS_WIRED' },
  { id: 'three-intelligence-collaboration', name: 'Scout / Analyst / Guardian collaboration', status: 'UNAVAILABLE_NO_SCOUT_ANALYST_GUARDIAN_FINDINGS_WIRED' },
  { id: 'predictive-chart-overlay', name: 'Predictive Chart Overlay (forecast, not signal)', status: 'LOGIC_ONLY_NO_SETUP_WIRED_NOT_ON_CHART' },
  { id: 'intelligence-scoreboard', name: 'Intelligence Scoreboard (measured accuracy)', status: 'UNAVAILABLE_NO_VERIFIED_OUTCOMES_WIRED' },
];
const INSTRUMENTS = ['MNQ', 'ES'];
const MIN_CALIBRATION = 20;
const MIN_SCOREBOARD = 10;
const MAX_VIRTUAL_DECISIONS = 100000;
const round4 = n => Math.round(n * 10000) / 10000;
const isNum = n => typeof n === 'number' && Number.isFinite(n);

function feedLabel(feed) {
  if (!feed || !feed.source) return 'FEED UNVERIFIED — not real-time CME';
  if (feed.liveCme === true && feed.source === 'CME') return 'CME real-time (as supplied)';
  if (/proxy|SPX500|CFD/i.test(feed.source)) return 'SPX500 CFD proxy — not ES/MES futures, not real-time CME';
  return 'Delayed supplied tape — not real-time CME';
}

// --- 1. Market Scenario Engine ---------------------------------------------
// Bullish / bearish / sideways scenarios from verified supplied structure.
// Requires instrument, price, INNER boundaries, timestamp, source, and
// verified=true; otherwise AWAITING_DATA. Trigger/invalidation levels come
// only from supplied INNER/OUTER boundaries — never invented. ES scenarios
// are monitor/teach only without instrument-specific ES risk approval.
function marketScenarios({ structure = null, feed = null } = {}) {
  const base = { capability: 'market-scenario-engine', feed: feedLabel(feed), ...LIMITS };
  if (!structure || !INSTRUMENTS.includes(structure.instrument)
      || !isNum(structure.price) || !structure.inner
      || !isNum(structure.inner.high) || !isNum(structure.inner.low)
      || structure.inner.high <= structure.inner.low
      || !structure.time || !structure.source || structure.verified !== true)
    return { ...base, status: 'AWAITING_DATA', scenarios: [],
      note: 'needs verified instrument/price/INNER boundaries/time/source; nothing invented' };
  const { instrument, price, inner } = structure;
  const outer = structure.outer && isNum(structure.outer.high) && isNum(structure.outer.low)
    && structure.outer.high >= inner.high && structure.outer.low <= inner.low
    ? structure.outer : null;
  const width = inner.high - inner.low;
  const positionInRange = round4((price - inner.low) / width);
  const esGate = instrument === 'ES' && structure.esRiskApproved !== true;
  const scenarios = [
    { kind: 'BULLISH', condition: 'completed close above ' + (outer ? 'OUTER' : 'INNER') + ' high',
      triggerLevel: outer ? outer.high : inner.high, invalidationLevel: inner.low,
      probability: null },
    { kind: 'BEARISH', condition: 'completed close below ' + (outer ? 'OUTER' : 'INNER') + ' low',
      triggerLevel: outer ? outer.low : inner.low, invalidationLevel: inner.high,
      probability: null },
    { kind: 'SIDEWAYS', condition: 'price remains inside INNER range',
      triggerLevel: null, range: { high: inner.high, low: inner.low },
      invalidationLevel: null, probability: null },
  ];
  return { ...base, status: 'SCENARIOS_FROM_SUPPLIED_STRUCTURE', instrument,
    price, time: structure.time, source: structure.source,
    trend: structure.trend || 'NOT_SUPPLIED', positionInRange,
    outerSupplied: !!outer, scenarios,
    executionEligibility: esGate ? 'MONITOR_TEACH_ONLY_ES_RISK_NOT_APPROVED'
      : 'PAPER_EVALUATION_ONLY_NOT_A_SIGNAL',
    note: 'Scenarios are possibilities, not predictions of the future and not signals' };
}

// --- 2. Probability Intelligence -------------------------------------------
// Scenario probabilities only from supplied calibration: >=20 verified
// outcomes, stated method, and counts for all three kinds. Otherwise the
// scenarios stay unweighted and no probability is claimed.
function scenarioProbabilities({ scenarios = null, calibration = null } = {}) {
  const base = { capability: 'probability-intelligence', ...LIMITS };
  if (!scenarios || scenarios.status !== 'SCENARIOS_FROM_SUPPLIED_STRUCTURE')
    return { ...base, status: 'NO_SCENARIOS_SUPPLIED', probabilities: null };
  const counts = calibration && calibration.counts;
  const total = counts && ['BULLISH', 'BEARISH', 'SIDEWAYS']
    .reduce((s, k) => s + (isNum(counts[k]) ? counts[k] : NaN), 0);
  if (!calibration || !calibration.method || !isNum(total) || total < MIN_CALIBRATION)
    return { ...base, status: 'INSUFFICIENT_DATA', probabilities: null,
      note: 'needs ' + MIN_CALIBRATION + ' verified outcomes + stated method; scenarios unweighted' };
  const probabilities = {};
  ['BULLISH', 'BEARISH', 'SIDEWAYS'].forEach(k => { probabilities[k] = round4(counts[k] / total); });
  return { ...base, status: 'CALIBRATED_ESTIMATE', probabilities,
    calibration: { verifiedOutcomes: total, method: calibration.method },
    note: 'Calibrated estimate only — accuracy is measured on the scoreboard, not promised' };
}

// --- 3. Virtual Trading Laboratory -----------------------------------------
// Runs supplied simulated Strategy B decisions (thousands supported, capped)
// across supplied conditions. No market data is generated or fabricated:
// each decision must carry provenance and a verified simulated outcome.
// Over-$369 planned risk and missing provenance are rejected, not repaired.
function virtualTradingLab({ decisions = [] } = {}) {
  const base = { capability: 'virtual-trading-laboratory', isolatedFromExecution: true, ...LIMITS };
  if (!Array.isArray(decisions) || !decisions.length)
    return { ...base, status: 'NO_DECISIONS_SUPPLIED', evaluated: 0 };
  if (decisions.length > MAX_VIRTUAL_DECISIONS)
    return { ...base, status: 'TOO_MANY_DECISIONS', evaluated: 0,
      note: 'cap ' + MAX_VIRTUAL_DECISIONS + ' per run' };
  const accepted = [], rejected = [];
  decisions.forEach((d, i) => {
    if (!d || !d.time || !d.source || d.verified !== true || !isNum(d.pnl)
        || !isNum(d.plannedRisk))
      rejected.push({ index: i, reason: 'provenance/verified outcome/pnl/plannedRisk required' });
    else if (d.plannedRisk > LIMITS.maxPlannedRiskPerTrade)
      rejected.push({ index: i, reason: 'planned risk over $369 cap' });
    else accepted.push(d);
  });
  if (!accepted.length)
    return { ...base, status: 'NO_VALID_DECISIONS', evaluated: 0, rejected };
  let equity = 0, peak = 0, maxDrawdown = 0, wins = 0;
  let streak = 0, worstLosingStreak = 0;
  const byCondition = {};
  accepted.forEach(d => {
    equity += d.pnl; if (equity > peak) peak = equity;
    if (peak - equity > maxDrawdown) maxDrawdown = peak - equity;
    if (d.pnl > 0) { wins += 1; streak = 0; }
    else if (d.pnl < 0) { streak += 1; if (streak > worstLosingStreak) worstLosingStreak = streak; }
    const c = d.condition || 'UNSPECIFIED';
    byCondition[c] = byCondition[c] || { n: 0, pnl: 0 };
    byCondition[c].n += 1; byCondition[c].pnl = round4(byCondition[c].pnl + d.pnl);
  });
  return { ...base, status: 'SIMULATED_FROM_SUPPLIED_DECISIONS',
    evaluated: accepted.length, rejected,
    netPnl: round4(equity),
    winRate: accepted.length >= MIN_SCOREBOARD ? round4(wins / accepted.length) : null,
    winRateNote: accepted.length >= MIN_SCOREBOARD ? null
      : 'win rate claimed only at n>=' + MIN_SCOREBOARD,
    maxDrawdown: round4(maxDrawdown), worstLosingStreak, byCondition,
    note: 'Simulation of supplied decisions — not live performance, not a profit promise' };
}

// --- 4. Three-Intelligence Collaboration -----------------------------------
// Scout identifies, Analyst challenges, Guardian checks risk — simultaneously,
// from supplied findings only. Guardian blocks on cap/daily-limit breach or
// unverified evidence; the outcome is a proposal, never an order.
function threeIntelligence({ scout = null, analyst = null, guardian = null } = {}) {
  const base = { capability: 'three-intelligence-collaboration', ...LIMITS };
  const roles = { scout, analyst, guardian };
  const missing = Object.entries(roles)
    .filter(([, v]) => !v || !v.time || !v.source || !v.finding)
    .map(([k]) => k);
  if (missing.length)
    return { ...base, status: 'INCOMPLETE', missing,
      note: 'all three intelligences must report with provenance' };
  const riskBlocks = [];
  if (!isNum(guardian.plannedRisk) || guardian.plannedRisk > LIMITS.maxPlannedRiskPerTrade)
    riskBlocks.push('planned risk missing or over $369 cap');
  if (isNum(guardian.dailyPnl) && guardian.dailyPnl <= LIMITS.dailyMaxLoss)
    riskBlocks.push('daily max loss -$600 reached');
  if (guardian.verified !== true) riskBlocks.push('guardian evidence unverified');
  const challenged = analyst.position === 'CHALLENGE';
  return { ...base,
    status: riskBlocks.length ? 'GUARDIAN_BLOCK'
      : challenged ? 'CHALLENGED_AWAITING_EVIDENCE' : 'PROPOSAL_FOR_FOUNDER',
    scout: scout.finding, analyst: analyst.finding, guardian: guardian.finding,
    riskBlocks, autoExecute: false,
    note: 'Simultaneous investigation only — founder decides, no order authority' };
}

// --- 5. Predictive Chart Overlay -------------------------------------------
// Forecast levels for display, clearly distinguished from confirmed signals.
// Levels come only from a supplied setup; planned risk must be supplied and
// within cap; far targets (>2x operative width, when width supplied) are
// flagged, echoing the documented far-target defect. Nothing is invented.
function predictiveOverlay({ setup = null, feed = null } = {}) {
  const base = { capability: 'predictive-chart-overlay', feed: feedLabel(feed),
    label: 'FORECAST — NOT A CONFIRMED SIGNAL', ...LIMITS };
  if (!setup || !INSTRUMENTS.includes(setup.instrument)
      || !isNum(setup.entry) || !isNum(setup.stop) || !isNum(setup.tp1)
      || !setup.time || !setup.source)
    return { ...base, status: 'AWAITING_SETUP', levels: null };
  if (!isNum(setup.plannedRisk) || setup.plannedRisk > LIMITS.maxPlannedRiskPerTrade)
    return { ...base, status: 'BLOCKED_RISK', levels: null,
      note: 'planned risk must be supplied and within $369 cap' };
  const flags = [];
  if (isNum(setup.operativeWidth) && setup.operativeWidth > 0
      && Math.abs(setup.tp1 - setup.entry) > 2 * setup.operativeWidth)
    flags.push('FAR_TARGET_BEYOND_2X_OPERATIVE_WIDTH');
  if (setup.instrument === 'ES' && setup.esRiskApproved !== true)
    flags.push('ES_MONITOR_TEACH_ONLY');
  return { ...base, status: 'FORECAST_LEVELS_SUPPLIED', instrument: setup.instrument,
    levels: { entry: setup.entry, stop: setup.stop, tp1: setup.tp1,
      tp2: isNum(setup.tp2) ? setup.tp2 : null,
      tp2Note: isNum(setup.tp2) ? 'analytical/display-only unless separately validated'
        : 'TP2 not supplied — not invented',
      invalidation: isNum(setup.invalidation) ? setup.invalidation : setup.stop },
    confidence: isNum(setup.calibratedConfidence) ? setup.calibratedConfidence : null,
    confidenceNote: isNum(setup.calibratedConfidence) ? 'calibrated as supplied'
      : 'no calibrated confidence supplied — none claimed',
    flags };
}

// --- 6. Intelligence Scoreboard --------------------------------------------
// Measures whether predictions improve, from verified outcomes only:
// accuracy, false positives, missed opportunities, target accuracy, risk
// compliance. Rates claimed only at n>=10; otherwise INSUFFICIENT_DATA.
function intelligenceScoreboard({ predictions = [] } = {}) {
  const base = { capability: 'intelligence-scoreboard', ...LIMITS };
  const verified = (Array.isArray(predictions) ? predictions : [])
    .filter(p => p && p.time && p.source && p.verified === true && p.outcome);
  if (verified.length < MIN_SCOREBOARD)
    return { ...base, status: 'INSUFFICIENT_DATA', verifiedOutcomes: verified.length,
      accuracy: null,
      note: 'rates claimed only at n>=' + MIN_SCOREBOARD + ' verified outcomes' };
  const count = o => verified.filter(p => p.outcome === o).length;
  const correct = count('CORRECT'), falsePositives = count('FALSE_POSITIVE');
  const missed = count('MISSED_OPPORTUNITY');
  const targetHits = verified.filter(p => p.targetHit === true).length;
  const targetKnown = verified.filter(p => typeof p.targetHit === 'boolean').length;
  const riskKnown = verified.filter(p => typeof p.riskCompliant === 'boolean').length;
  const riskOk = verified.filter(p => p.riskCompliant === true).length;
  return { ...base, status: 'MEASURED_FROM_VERIFIED_OUTCOMES',
    verifiedOutcomes: verified.length,
    accuracy: round4(correct / verified.length),
    falsePositives, missedOpportunities: missed,
    targetAccuracy: targetKnown ? round4(targetHits / targetKnown) : null,
    riskCompliance: riskKnown ? round4(riskOk / riskKnown) : null,
    note: 'Measured history only — past accuracy does not promise future results' };
}

function scenarioSection({ scenarios, probabilities, scoreboard, feed, lang } = {}) {
  const es = lang === 'es';
  return { title: es ? 'Inteligencia Predictiva y Simulación de Mercado'
      : 'Predictive Intelligence & Market Simulation',
    feed: feedLabel(feed),
    scenarioStatus: scenarios ? scenarios.status : 'NO_SCENARIOS_SUPPLIED',
    probabilityStatus: probabilities ? probabilities.status : 'NO_PROBABILITIES_SUPPLIED',
    scoreboardStatus: scoreboard ? scoreboard.status : 'NO_SCOREBOARD_SUPPLIED',
    note: es ? 'Pronóstico no es señal. Solo paper $369/-$600.'
      : 'Forecast is not a signal. Paper only $369/-$600.' };
}

module.exports = { LIMITS, CAPABILITIES, INSTRUMENTS, MIN_CALIBRATION,
  MIN_SCOREBOARD, MAX_VIRTUAL_DECISIONS, feedLabel, marketScenarios,
  scenarioProbabilities, virtualTradingLab, threeIntelligence,
  predictiveOverlay, intelligenceScoreboard, scenarioSection };
