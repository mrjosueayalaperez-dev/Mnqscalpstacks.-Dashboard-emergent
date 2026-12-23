const { test } = require('node:test');
const assert = require('node:assert');
const ops = require('../src/components/dashboard/missionOrchestrator');

test('limits: autonomy is analysis, never orders', () => {
  assert.strictEqual(ops.LIMITS.canPlaceOrders, false);
  assert.strictEqual(ops.LIMITS.autonomousTradingAuthority, false);
  assert.strictEqual(ops.LIMITS.tradePermission, false);
  assert.strictEqual(ops.LIMITS.autoApply, false);
  assert.strictEqual(ops.LIMITS.maxPlannedRiskPerTrade, 369);
  assert.strictEqual(ops.LIMITS.dailyMaxLoss, -600);
});
test('mission requires provenance + known assignees, tracks progress', () => {
  assert.strictEqual(ops.createMission({ id: 'm1' }).ok, false);
  assert.strictEqual(ops.createMission({ id: 'm1', question: 'q', time: 't', source: 'journal', assignees: ['A99'] }).ok, false);
  const { mission } = ops.createMission({ id: 'm1', question: 'why missed?', time: 't', source: 'journal', assignees: ['A8','A5'] });
  assert.strictEqual(mission.assignedBy, 'A1');
  const mid = ops.trackMission(mission, [{ agent: 'A8', time: 't2', source: 'replay', finding: 'late', verified: true }]);
  assert.strictEqual(mid.status, 'IN_PROGRESS');
  assert.deepStrictEqual(mid.pendingAssignees, ['A5']);
  const done = ops.trackMission(mid, [{ agent: 'A5', time: 't3', source: 'journal', finding: 'no volume' }]);
  assert.strictEqual(done.status, 'EVIDENCE_COMPLETE');
});
test('prediction needs calibration sample + method', () => {
  const few = ops.predictOpportunity({ conditions: { instrument: 'MNQ', regime: 'RANGING' },
    calibration: { verifiedOutcomes: 5, method: 'x', hitRate: 0.9 } });
  assert.strictEqual(few.status, 'INSUFFICIENT_DATA'); assert.strictEqual(few.probability, null);
  const ok = ops.predictOpportunity({ conditions: { instrument: 'MNQ', regime: 'RANGING' },
    calibration: { verifiedOutcomes: 25, method: 'replay-verified', hitRate: 0.64 } });
  assert.strictEqual(ok.status, 'CALIBRATED_ESTIMATE'); assert.strictEqual(ok.probability, 0.64);
  assert.strictEqual(ok.canPlaceOrders, false);
});
test('autonomous investigations from triggers only', () => {
  const r = ops.autonomousInvestigations({ events: [
    { type: 'MISSED_ENTRY', time: '2026-12-23T09:42:00Z', source: 'journal', detail: 'MNQ' },
    { type: 'WHATEVER', time: 't', source: 'journal' },
    { type: 'STALE_FEED' } ] });
  assert.strictEqual(r.missions.length, 1);
  assert.deepStrictEqual(r.missions[0].assignees, ['A8','A5','A3','A9']);
  assert.strictEqual(r.ignored.length, 2);
});
test('council: disagreements visible, verified-only proposal', () => {
  const r = ops.intelligenceCouncil({ findings: [
    { agent: 'A8', claim: 'entry was valid', position: 'yes', time: 't', source: 'replay', verified: true },
    { agent: 'A5', claim: 'entry was valid', position: 'no', time: 't', source: 'journal' },
    { agent: 'A9', claim: 'risk ok', position: 'yes', time: 't', source: 'journal' } ] });
  assert.strictEqual(r.disagreements.length, 1);
  assert.strictEqual(r.recommendation.status, 'PROPOSAL_FOR_FOUNDER');
  assert.strictEqual(r.recommendation.autoApply, false);
  const none = ops.intelligenceCouncil({ findings: [] });
  assert.strictEqual(none.recommendation.status, 'NO_VERIFIED_FINDINGS');
});
test('self-diagnostic finds issues, absent evidence unverifiable', () => {
  const r = ops.selfDiagnostic({ feed: { source: 'Yahoo delayed', ageSeconds: 300 },
    agents: { A1: { connected: true } }, journal: { gapCount: 2 },
    signals: { maxDelaySeconds: 90 },
    ninjaTrader: { positionQty: 0, dailyPnl: -74 }, dashboard: { positionQty: 0, dailyPnl: 0 } });
  const codes = r.issues.map(i => i.code);
  assert.ok(codes.includes('STALE_FEED')); assert.ok(codes.includes('JOURNAL_GAP'));
  assert.ok(codes.includes('DELAYED_SIGNAL')); assert.ok(codes.includes('NT_DASHBOARD_DISCREPANCY'));
  assert.ok(codes.includes('AGENT_DISCONNECTED'));
  assert.match(r.feed, /not real-time CME/);
  const empty = ops.selfDiagnostic({});
  assert.strictEqual(empty.status, 'PARTIALLY_UNVERIFIABLE');
  assert.ok(empty.unverifiable.length >= 4);
});
test('founder decision center collects, never executes', () => {
  const council = ops.intelligenceCouncil({ findings: [
    { agent: 'A8', claim: 'c', position: 'yes', time: 't', source: 's', verified: true }] });
  const diagnostic = ops.selfDiagnostic({ feed: { source: 'Yahoo', ageSeconds: 999 } });
  const r = ops.founderDecisionCenter({ council, diagnostic,
    missions: [{ id: 'm1', question: 'q', status: 'EVIDENCE_COMPLETE' },
               { id: 'm2', question: 'q2', status: 'IN_PROGRESS' }] });
  assert.strictEqual(r.count, 3); assert.strictEqual(r.autoExecute, false);
});
test('operations section honest defaults + EN/ES', () => {
  const s = ops.operationsSection({});
  assert.strictEqual(s.missions, 'NO_MISSIONS_SUPPLIED');
  assert.match(s.feed, /not real-time CME/);
  const es = ops.operationsSection({ lang: 'es', missions: [], feed: { source: 'SPX500 CFD proxy' } });
  assert.match(es.title, /Operaciones/); assert.match(es.feed, /proxy/);
});
