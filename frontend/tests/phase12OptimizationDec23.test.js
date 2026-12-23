const { test } = require('node:test');
const assert = require('node:assert');
const x = require('../src/components/dashboard/phase12Optimization');

const rec = (intelligence, correct, extra = {}) => ({ intelligence, correct,
  time: '2026-12-23T10:00:00Z', source: 'journal', verified: true, ...extra });

test('limits: paper only, no orders/risk/strategy changes', () => {
  assert.strictEqual(x.LIMITS.canPlaceOrders, false);
  assert.strictEqual(x.LIMITS.canModifyRisk, false);
  assert.strictEqual(x.LIMITS.canModifyStrategy, false);
  assert.strictEqual(x.LIMITS.autoApply, false);
  assert.strictEqual(x.LIMITS.maxPlannedRiskPerTrade, 369);
  assert.strictEqual(x.LIMITS.dailyMaxLoss, -600);
  assert.strictEqual(x.PARTICIPANTS.length, 14);
});

test('benchmarking: rate only with verified sample, weaknesses guarded', () => {
  assert.strictEqual(x.intelligenceBenchmark({}).status, 'NO_RECORDS_SUPPLIED');
  const few = x.intelligenceBenchmark({ records: [rec('SCOUT', true), rec('SCOUT', false)] });
  assert.strictEqual(few.benchmarks[0].status, 'INSUFFICIENT_DATA');
  assert.strictEqual(few.benchmarks[0].accuracy, null);
  const many = [...Array(8)].map(() => rec('SCOUT', true, { category: 'BREAKOUT' }))
    .concat([...Array(4)].map(() => rec('SCOUT', false, { category: 'REVERSAL' })))
    .concat([rec('SCOUT', true, { verified: false }), { intelligence: 'NOPE' }]);
  const r = x.intelligenceBenchmark({ records: many });
  assert.strictEqual(r.status, 'BENCHMARKED_FROM_VERIFIED_RECORDS');
  assert.strictEqual(r.benchmarks[0].evaluated, 12);
  assert.ok(Math.abs(r.benchmarks[0].accuracy - 8 / 12) < 1e-9);
  assert.strictEqual(r.rejected, 2);
  assert.strictEqual(r.feed, 'FEED UNVERIFIED — not real-time CME');
});

test('continuous learning: validated mistakes only, sanitized, no self-apply', () => {
  const base = { id: 'm1', time: 't', source: 'replay', verified: true,
    intelligence: 'ANALYST', category: 'FAR_TARGET', lesson: 'Use operative tier',
    validated: true, validatedBy: 'A8', riskLimit: 999, strategy: 'change it' };
  const r = x.continuousLearning({ mistakes: [base,
    { ...base, id: 'm2', validated: false },
    { ...base, id: 'm3', validatedBy: 'SCOUT' }] });
  assert.strictEqual(r.status, 'KNOWLEDGE_PROPOSED');
  assert.strictEqual(r.knowledge.length, 1);
  assert.strictEqual(r.knowledge[0].riskLimit, undefined);
  assert.strictEqual(r.knowledge[0].strategy, undefined);
  assert.strictEqual(r.knowledge[0].autoApply, false);
  assert.strictEqual(r.rejected.length, 2);
  assert.deepStrictEqual(r.apply(), { applied: false, reason: 'NO_SELF_MODIFICATION' });
  assert.strictEqual(x.continuousLearning({}).status, 'NO_MISTAKES_SUPPLIED');
});

test('market adaptation: shift is a proposal, never a strategy change', () => {
  const obs = (regime) => ({ regime, time: 't', source: 'structure', verified: true });
  assert.strictEqual(x.marketAdaptation({ observations: [obs('RANGING')] }).status,
    'INSUFFICIENT_DATA');
  const same = x.marketAdaptation({ observations: [obs('RANGING'), obs('RANGING')] });
  assert.strictEqual(same.status, 'NO_SHIFT_DETECTED'); assert.strictEqual(same.proposal, null);
  const shift = x.marketAdaptation({ observations:
    [obs('RANGING'), obs('RANGING'), obs('TRENDING_UP')] });
  assert.strictEqual(shift.status, 'REGIME_SHIFT_PROPOSAL');
  assert.strictEqual(shift.proposal.strategyChangeAuthorized, false);
  assert.strictEqual(shift.proposal.autoApply, false);
});

test('reconciliation: UNVERIFIABLE without NT records, discrepancies named', () => {
  const marker = { instrument: 'MNQ', side: 'BUY', price: 27800, role: 'ENTRY' };
  const none = x.executionReconciliation({ chartMarkers: [marker] });
  assert.strictEqual(none.status, 'UNVERIFIABLE'); assert.strictEqual(none.matched, 0);
  const ok = x.executionReconciliation({ chartMarkers: [marker],
    ninjaTraderRecords: [{ instrument: 'MNQ', side: 'BUY', price: 27800.25 }] });
  assert.strictEqual(ok.status, 'RECONCILED'); assert.strictEqual(ok.matched, 1);
  const bad = x.executionReconciliation({ chartMarkers: [marker],
    ninjaTraderRecords: [{ instrument: 'MNQ', side: 'SELL', price: 27900 }] });
  assert.strictEqual(bad.status, 'DISCREPANCIES_FOUND');
  assert.strictEqual(bad.discrepancies.length, 2);
  assert.match(bad.tp2, /ANALYTICAL/);
});

test('collective: conflicts visible, missing named, no majority vote', () => {
  assert.strictEqual(x.collectiveIntelligence({}).status, 'NO_FINDINGS_SUPPLIED');
  const f = (participant, conclusion) => ({ participant, conclusion,
    evidenceId: 'ev1', time: 't', source: 'connect', verified: true });
  const conflict = x.collectiveIntelligence({ findings:
    [f('SCOUT', 'QUALIFIED'), f('ANALYST', 'QUALIFIED'), f('GUARDIAN', 'REJECT')] });
  assert.strictEqual(conflict.status, 'CONFLICTS_VISIBLE');
  assert.strictEqual(conflict.conflicts[0].resolution,
    'INVESTIGATION_REQUIRED_NO_MAJORITY_VOTE');
  assert.ok(conflict.missing.includes('A9'));
  const partial = x.collectiveIntelligence({ findings: [f('SCOUT', 'QUALIFIED')] });
  assert.strictEqual(partial.status, 'INCOMPLETE_PARTICIPATION');
});

test('performance: supplied timings only, budget + redundant AI flagged', () => {
  assert.strictEqual(x.performanceOptimization({}).status, 'NO_TIMINGS_SUPPLIED');
  const r = x.performanceOptimization({ latencyBudgetMs: 1000, timings: [
    { component: 'Enforcer', ms: 2500, promptHash: 'p1' },
    { component: 'Teacher', ms: 300, promptHash: 'p1' },
    { component: 'A8', ms: 200 }] });
  assert.strictEqual(r.status, 'OPTIMIZATIONS_PROPOSED');
  assert.strictEqual(r.overBudget.length, 1);
  assert.strictEqual(r.redundantAiCalls[0].avoidable, 1);
  assert.strictEqual(r.autoApply, false);
  const ok = x.performanceOptimization({ timings: [{ component: 'A8', ms: 100 }] });
  assert.strictEqual(ok.status, 'WITHIN_BUDGET');
});

test('section: EN/ES honest statuses, Zelator pending', () => {
  const en = x.phase12Section({});
  assert.match(en.title, /Phase XII/);
  assert.strictEqual(en.statuses.reconciliation, 'UNVERIFIABLE');
  assert.strictEqual(en.validation, 'ZELATOR_PASS_FAIL_PENDING_NOT_VALIDATED');
  const es = x.phase12Section({ lang: 'es', feed: { source: 'SPX500 CFD proxy' } });
  assert.match(es.title, /Fase XII/);
  assert.match(es.feed, /not real-time CME/);
});
