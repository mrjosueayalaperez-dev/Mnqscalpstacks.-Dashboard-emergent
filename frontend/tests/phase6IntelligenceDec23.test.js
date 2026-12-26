const test = require('node:test'); const assert = require('node:assert');
const p = require('../src/components/dashboard/phase6Intelligence');
const signed = p.ROADMAP && ['A1','A2','A3','A4','A5','A6','A7','A8','A9']
  .map(agent => ({ agent, signed: true, timestamp: '2026-12-23T08:00:00Z', status: 'OK' }));
test('roadmap 6.1 6.2 logic-only honest, rest honest', () => {
  assert.strictEqual(p.ROADMAP[0].status, 'LOGIC_ONLY_SUPPLIED_EVIDENCE'); assert.strictEqual(p.ROADMAP[3].status, 'BLOCKED_SIM101_COMPILE'); });
test('shared packet verified only all signed', () => {
  assert.strictEqual(p.sharedEvidencePacket({ agentReports: signed }).connectVerification, 'VERIFIED');
  assert.strictEqual(p.sharedEvidencePacket({ agentReports: signed.slice(1) }).connectVerification, 'UNVERIFIABLE'); });
test('A8/A9 flags surface', () => {
  const r = signed.map(x => x.agent === 'A8' ? { ...x, status: 'UNVERIFIABLE' } : x.agent === 'A9' ? { ...x, status: 'VIOLATION' } : x);
  assert.deepStrictEqual(p.sharedEvidencePacket({ agentReports: r }).flags, ['A8_DISCREPANCY', 'A9_VIOLATION']); });
test('A8 missed/late/invalid/premature', () => {
  const rev = p.a8PerformanceReview({
    rejections: [{ qualified: true, reason: 'AUTOMATION_PAUSED', time: 't1' }],
    executions: [{ time: '2026-12-23T14:05:00Z', signalTime: '2026-12-23T14:00:00Z', entry: 100, stop: 90, target: 500, operativeWidth: 50 }],
    exits: [{ time: 't2', reason: 'TIME_EXIT', targetReached: false, stopReached: false, pnl: -10 }] });
  assert.strictEqual(rev.counts.missedEntries, 1); assert.strictEqual(rev.counts.lateEntries, 1);
  assert.strictEqual(rev.counts.invalidTargets, 1); assert.strictEqual(rev.counts.prematureExits, 1); });
test('morning briefing pnl from exits, proposals need approval', () => {
  const b = p.morningBriefing({ overnight: { executions: [{}], exits: [{ pnl: 8 }, { pnl: -20, reason: 'STOP' }] }, agentReports: signed });
  assert.strictEqual(b.overnight.realizedPnl, -12); assert.strictEqual(b.canPlaceOrders, false);
  assert.ok(b.recommendations.every(r => r.requiresFounderApproval)); });
test('feed labels never fake CME', () => {
  assert.match(p.feedLabel({ source: 'SPX500 CFD proxy' }), /not ES/);
  assert.match(p.feedLabel({ source: 'Yahoo delayed' }), /not real-time CME/); });
test('limits unchanged', () => { assert.strictEqual(p.LIMITS.maxPlannedRiskPerTrade, 369);
  assert.strictEqual(p.LIMITS.dailyMaxLoss, -600); assert.strictEqual(p.LIMITS.tradePermission, false); });
test('learning memory sanitizes, proposes, never self-modifies', () => {
  let stored = []; const store = { read: () => stored, write: r => { stored = r; } };
  const mem = p.createLearningMemory(store);
  assert.strictEqual(mem.durable, true);
  mem.record({ date: '2026-12-23', findings: ['missedEntries'], strategy: 'HACK', dailyMaxLoss: -9999 });
  assert.strictEqual(stored[0].strategy, undefined); assert.strictEqual(stored[0].dailyMaxLoss, undefined);
  const props = mem.propose(); assert.strictEqual(props[0].autoApply, false);
  assert.strictEqual(mem.apply().applied, false);
  assert.match(mem.apply().reason, /NO_SELF_MODIFICATION/);
  assert.strictEqual(p.weeklyReview(mem).selfModification, false); });
test('in-memory labeled non-durable', () => assert.strictEqual(p.createLearningMemory().durable, false));
