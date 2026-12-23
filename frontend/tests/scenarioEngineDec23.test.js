const { test } = require('node:test');
const assert = require('node:assert');
const x = require('../src/components/dashboard/scenarioEngine');

const structure = { instrument: 'MNQ', price: 27800, inner: { high: 27850, low: 27750 },
  outer: { high: 27950, low: 27650 }, trend: 'RANGING',
  time: '2026-12-23T06:30:00Z', source: 'journal', verified: true };

test('limits: forecast is not a signal, never orders', () => {
  assert.strictEqual(x.LIMITS.canPlaceOrders, false);
  assert.strictEqual(x.LIMITS.forecastIsSignal, false);
  assert.strictEqual(x.LIMITS.tradePermission, false);
  assert.strictEqual(x.LIMITS.maxPlannedRiskPerTrade, 369);
  assert.strictEqual(x.LIMITS.dailyMaxLoss, -600);
});
test('scenarios need verified structure; levels from supplied boundaries only', () => {
  assert.strictEqual(x.marketScenarios({}).status, 'AWAITING_DATA');
  assert.strictEqual(x.marketScenarios({ structure: { ...structure, verified: false } }).status, 'AWAITING_DATA');
  const r = x.marketScenarios({ structure, feed: { source: 'Yahoo delayed' } });
  assert.strictEqual(r.status, 'SCENARIOS_FROM_SUPPLIED_STRUCTURE');
  assert.deepStrictEqual(r.scenarios.map(s => s.kind), ['BULLISH', 'BEARISH', 'SIDEWAYS']);
  assert.strictEqual(r.scenarios[0].triggerLevel, 27950);
  assert.strictEqual(r.scenarios[1].triggerLevel, 27650);
  assert.strictEqual(r.scenarios[0].probability, null);
  assert.match(r.feed, /not real-time CME/);
  const es = x.marketScenarios({ structure: { ...structure, instrument: 'ES' } });
  assert.strictEqual(es.executionEligibility, 'MONITOR_TEACH_ONLY_ES_RISK_NOT_APPROVED');
});
test('probabilities only with calibration sample + method', () => {
  const scenarios = x.marketScenarios({ structure });
  const few = x.scenarioProbabilities({ scenarios,
    calibration: { method: 'replay', counts: { BULLISH: 2, BEARISH: 1, SIDEWAYS: 1 } } });
  assert.strictEqual(few.status, 'INSUFFICIENT_DATA'); assert.strictEqual(few.probabilities, null);
  const ok = x.scenarioProbabilities({ scenarios,
    calibration: { method: 'replay-verified', counts: { BULLISH: 10, BEARISH: 5, SIDEWAYS: 5 } } });
  assert.strictEqual(ok.status, 'CALIBRATED_ESTIMATE');
  assert.strictEqual(ok.probabilities.BULLISH, 0.5);
  assert.strictEqual(x.scenarioProbabilities({}).status, 'NO_SCENARIOS_SUPPLIED');
});
test('virtual lab: supplied decisions only, cap enforced, streaks/drawdown', () => {
  assert.strictEqual(x.virtualTradingLab({}).status, 'NO_DECISIONS_SUPPLIED');
  const d = (pnl, extra = {}) => ({ time: 't', source: 'sim', verified: true,
    pnl, plannedRisk: 200, condition: 'RANGING', ...extra });
  const r = x.virtualTradingLab({ decisions: [d(100), d(-50), d(-50), d(-50),
    d(999, { plannedRisk: 500 }), { pnl: 10 }] });
  assert.strictEqual(r.evaluated, 4); assert.strictEqual(r.rejected.length, 2);
  assert.strictEqual(r.netPnl, -50); assert.strictEqual(r.worstLosingStreak, 3);
  assert.strictEqual(r.maxDrawdown, 150); assert.strictEqual(r.winRate, null);
  assert.strictEqual(r.isolatedFromExecution, true);
});
test('three intelligences: guardian blocks, analyst challenge visible', () => {
  const role = (finding, extra = {}) => ({ time: 't', source: 'connect', finding, ...extra });
  assert.strictEqual(x.threeIntelligence({ scout: role('setup') }).status, 'INCOMPLETE');
  const blocked = x.threeIntelligence({ scout: role('setup'), analyst: role('ok'),
    guardian: role('risk', { plannedRisk: 500, verified: true }) });
  assert.strictEqual(blocked.status, 'GUARDIAN_BLOCK');
  const challenged = x.threeIntelligence({ scout: role('setup'),
    analyst: role('weak volume', { position: 'CHALLENGE' }),
    guardian: role('risk ok', { plannedRisk: 200, dailyPnl: -74, verified: true }) });
  assert.strictEqual(challenged.status, 'CHALLENGED_AWAITING_EVIDENCE');
  assert.strictEqual(challenged.autoExecute, false);
});
test('overlay: forecast labeled, risk cap, far-target flag, TP2 not invented', () => {
  assert.strictEqual(x.predictiveOverlay({}).status, 'AWAITING_SETUP');
  const setup = { instrument: 'MNQ', entry: 27800, stop: 27750, tp1: 27850,
    plannedRisk: 100, operativeWidth: 100, time: 't', source: 'strategy-b' };
  const r = x.predictiveOverlay({ setup });
  assert.strictEqual(r.status, 'FORECAST_LEVELS_SUPPLIED');
  assert.match(r.label, /NOT A CONFIRMED SIGNAL/);
  assert.strictEqual(r.levels.tp2, null); assert.strictEqual(r.confidence, null);
  const far = x.predictiveOverlay({ setup: { ...setup, tp1: 26304.5 } });
  assert.ok(far.flags.includes('FAR_TARGET_BEYOND_2X_OPERATIVE_WIDTH'));
  assert.strictEqual(x.predictiveOverlay({ setup: { ...setup, plannedRisk: 400 } }).status, 'BLOCKED_RISK');
});
test('scoreboard: rates only at n>=10 verified', () => {
  const p = outcome => ({ time: 't', source: 'journal', verified: true, outcome,
    targetHit: outcome === 'CORRECT', riskCompliant: true });
  const few = x.intelligenceScoreboard({ predictions: [p('CORRECT'), p('FALSE_POSITIVE')] });
  assert.strictEqual(few.status, 'INSUFFICIENT_DATA'); assert.strictEqual(few.accuracy, null);
  const many = x.intelligenceScoreboard({ predictions: [
    ...Array(6).fill(p('CORRECT')), ...Array(2).fill(p('FALSE_POSITIVE')),
    ...Array(2).fill(p('MISSED_OPPORTUNITY'))] });
  assert.strictEqual(many.status, 'MEASURED_FROM_VERIFIED_OUTCOMES');
  assert.strictEqual(many.accuracy, 0.6);
  assert.strictEqual(many.falsePositives, 2); assert.strictEqual(many.missedOpportunities, 2);
  assert.strictEqual(many.riskCompliance, 1);
});
test('scenario section honest defaults + EN/ES', () => {
  const s = x.scenarioSection({});
  assert.strictEqual(s.scenarioStatus, 'NO_SCENARIOS_SUPPLIED');
  assert.match(s.feed, /not real-time CME/);
  const es = x.scenarioSection({ lang: 'es', feed: { source: 'SPX500 CFD proxy' } });
  assert.match(es.title, /Predictiva/); assert.match(es.feed, /proxy/);
  assert.match(es.note, /no es señal/);
});
