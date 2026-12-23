const { test } = require('node:test');
const assert = require('node:assert');
const lab = require('../src/components/dashboard/researchLab');

test('limits isolated paper no orders no adoption', () => {
  assert.strictEqual(lab.LIMITS.canPlaceOrders, false);
  assert.strictEqual(lab.LIMITS.isolatedFromExecution, true);
  assert.strictEqual(lab.LIMITS.operationalStrategyModified, false);
  assert.strictEqual(lab.LIMITS.adoptionRequiresFounderApproval, true);
  assert.strictEqual(lab.LIMITS.maxPlannedRiskPerTrade, 369);
  assert.strictEqual(lab.LIMITS.dailyMaxLoss, -600);
});
test('discovery needs verified sample, rejects no provenance', () => {
  const few = lab.discoverPatterns({ observations: [
    { pattern: 'engulfing-at-boundary', time: 't', source: 'journal', verifiedOutcome: true, win: true },
    { pattern: 'x' }] });
  assert.strictEqual(few.patterns[0].status, 'INSUFFICIENT_DATA');
  assert.strictEqual(few.patterns[0].winRate, null);
  assert.strictEqual(few.rejectedObservations, 1);
  const many = lab.discoverPatterns({ observations: Array.from({ length: 10 }, (_, i) => ({
    pattern: 'p', time: 't' + i, source: 'journal', verifiedOutcome: true, win: i < 6 })) });
  assert.strictEqual(many.patterns[0].status, 'HYPOTHESIS_READY_FOR_BACKTEST');
  assert.strictEqual(many.patterns[0].winRate, 60);
});
test('backtest unverifiable without assumptions', () => {
  const r = lab.backtest({ hypothesis: { id: 'h1', description: 'd' }, records: [] });
  assert.strictEqual(r.status, 'UNVERIFIABLE'); assert.strictEqual(r.performance, null);
});
test('backtest rejects lookahead and over-cap risk, nets costs', () => {
  const recs = Array.from({ length: 10 }, (_, i) => ({
    signalTime: '2026-12-01T10:00:00Z', entryTime: '2026-12-01T10:01:00Z',
    grossPnl: i < 6 ? 50 : -40, plannedRisk: 100 }));
  recs.push({ signalTime: '2026-12-01T11:02:00Z', entryTime: '2026-12-01T11:01:00Z', grossPnl: 999 });
  recs.push({ signalTime: '2026-12-01T12:00:00Z', entryTime: '2026-12-01T12:01:00Z', grossPnl: 10, plannedRisk: 500 });
  const r = lab.backtest({ hypothesis: { id: 'h1', description: 'd' }, records: recs,
    assumptions: { feesPerTrade: 2, slippagePerTrade: 3 }, feed: { source: 'Yahoo delayed' } });
  assert.strictEqual(r.status, 'MEASURED');
  assert.strictEqual(r.validRecords, 10); assert.strictEqual(r.invalidRecords.length, 2);
  assert.strictEqual(r.performance.netPnl, 90); // 6*45 + 4*(-45)
  assert.match(r.dataSource, /not real-time CME/);
});
test('regime classification + unknown without metrics', () => {
  assert.strictEqual(lab.classifyRegime(null).regime, 'UNKNOWN');
  assert.strictEqual(lab.classifyRegime({ trendStrength: 0.9, volatility: 0.2 }).regime, 'TRENDING_UP');
  assert.strictEqual(lab.classifyRegime({ trendStrength: 0.1, volatility: 0.2 }).regime, 'RANGING');
  assert.strictEqual(lab.classifyRegime({ trendStrength: 0.9, volatility: 0.9 }).regime, 'VOLATILE');
});
test('regime performance verified only, sample guard', () => {
  const trades = Array.from({ length: 10 }, (_, i) => ({ regime: 'RANGING', pnl: i < 5 ? 20 : -10, verified: true }));
  trades.push({ regime: 'RANGING', pnl: 9999, verified: false });
  const r = lab.regimePerformance({ trades });
  assert.strictEqual(r.regimes.RANGING.netPnl, 50);
  assert.strictEqual(r.unverifiedTradesIgnored, 1);
});
test('challenger not comparable on small sample, B unchanged', () => {
  const r = lab.challengerComparison({
    strategyB: { name: 'Strategy B', trades: [{ pnl: 10, verified: true }] },
    challenger: { name: 'Exp-1', trades: [{ pnl: 20, verified: true }] } });
  assert.strictEqual(r.comparable, false);
  assert.strictEqual(r.operationalStrategyUnchanged, true);
});
test('council validated only with A8, presents to founder, no auto-apply', () => {
  const r = lab.researchCouncil({ proposal: 'Exp-1', claims: [
    { id: 'c1', by: 'A5', statement: 's', evidence: 'journal', timestamp: 't', a8Validated: true }] });
  assert.strictEqual(r.recommendation.action, 'PRESENT_TO_FOUNDER');
  assert.strictEqual(r.recommendation.autoApply, false);
  const r2 = lab.researchCouncil({ claims: [
    { id: 'c1', by: 'A5', statement: 's', evidence: 'e', timestamp: 't' }],
    challenges: [{ claimId: 'c1', by: 'A7' }] });
  assert.strictEqual(r2.recommendation.action, 'CONTINUE_RESEARCH');
});
test('lab section defaults honest, proxy labeled', () => {
  const s = lab.labSection({ feed: { source: 'SPX500 CFD proxy' } });
  assert.strictEqual(s.backtestStatus, 'NO_BACKTEST_SUPPLIED');
  assert.match(s.feed, /proxy/); assert.strictEqual(s.isolated, true);
});
