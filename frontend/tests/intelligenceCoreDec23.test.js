const test = require('node:test');
const assert = require('node:assert');
const core = require('../src/components/dashboard/intelligenceCore');

test('limits: paper only, no orders, no self-modification', () => {
  assert.strictEqual(core.LIMITS.canPlaceOrders, false);
  assert.strictEqual(core.LIMITS.maxPlannedRiskPerTrade, 369);
  assert.strictEqual(core.LIMITS.dailyMaxLoss, -600);
  assert.strictEqual(core.CAPABILITIES.length, 5);
});

test('memory: provenance required, only verified enters shared base', () => {
  const m = core.createIntelligenceMemory();
  assert.strictEqual(m.durable, false); // labeled non-durable without store
  assert.strictEqual(m.remember({ owner: 'A8', kind: 'finding', summary: 'x' }).recorded, false);
  const ok = m.remember({ owner: 'A8', kind: 'finding', summary: 'far target',
    timestamp: '2026-12-23T02:40:00-05:00', source: 'journal', verified: true,
    strategy: 'must be stripped' });
  assert.strictEqual(ok.recorded, true);
  assert.strictEqual(ok.shared, true);
  assert.strictEqual(m.sharedBase()[0].strategy, undefined);
  const un = m.remember({ owner: 'A5', kind: 'discovery', summary: 'maybe',
    timestamp: '2026-12-23T02:41:00-05:00', source: 'tape', verified: false });
  assert.strictEqual(un.shared, false);
  assert.strictEqual(m.sharedBase().length, 1);
  assert.strictEqual(m.specialized('A5').length, 1);
  assert.strictEqual(m.apply().applied, false);
});

test('memory: durable store is used and contradictions surface', () => {
  let saved = [];
  const store = { read: () => saved, write: r => { saved = r; } };
  const m = core.createIntelligenceMemory(store);
  assert.strictEqual(m.durable, true);
  m.remember({ owner: 'A1', kind: 'finding', summary: 'a', topic: 'bias',
    conclusion: 'LONG', timestamp: 't1', source: 's', verified: true });
  m.remember({ owner: 'A7', kind: 'finding', summary: 'b', topic: 'bias',
    conclusion: 'SHORT', timestamp: 't2', source: 's', verified: true });
  assert.strictEqual(saved.length, 2);
  const c = m.contradictions();
  assert.strictEqual(c.length, 1);
  assert.strictEqual(c[0].resolution, 'FOUNDER_REVIEW');
});

test('collaborative reasoning: validated vs challenged vs missing evidence', () => {
  const r = core.collaborativeReasoning({ question: 'Why missed 9:42?',
    claims: [
      { id: 'c1', by: 'A5', statement: 'volume confirmed', evidence: 'journal#1',
        timestamp: '2026-12-23T09:42:00-05:00', a8Validated: true },
      { id: 'c2', by: 'A2', statement: 'feed was live', evidence: 'tape',
        timestamp: '2026-12-23T09:42:00-05:00' },
      { id: 'c3', by: 'A3', statement: 'DOM absorbed' }],
    challenges: [{ claimId: 'c2', by: 'A8' }] });
  assert.strictEqual(r.validatedFindings.length, 1);
  assert.strictEqual(r.unresolved.length, 2);
  assert.strictEqual(r.verdict, 'PARTIALLY_VALIDATED');
  assert.strictEqual(core.collaborativeReasoning({}).verdict, 'UNVERIFIABLE');
});

test('replay: no hindsight — future events hidden at cursor', () => {
  const replay = core.createReplay([
    { time: '2026-12-23T09:40:00-05:00', type: 'signal' },
    { time: '2026-12-23T09:42:00-05:00', qualified: true, reason: 'AUTOMATION_PAUSED',
      evidence: 'journal#9' },
    { time: '2026-12-23T10:00:00-05:00', type: 'exit', outcome: 'TP' }]);
  const s = replay.stateAt('2026-12-23T09:42:00-05:00');
  assert.strictEqual(s.visibleCount, 2);
  assert.strictEqual(s.hiddenFutureCount, 1);
  assert.strictEqual(JSON.stringify(s.events).includes('TP'), false);
  const missed = replay.investigateMissed();
  assert.strictEqual(missed.length, 1);
  assert.strictEqual(missed[0].classification, 'MISSED_QUALIFIED');
  assert.strictEqual(replay.outcomeAfter('2026-12-23T09:42:00-05:00').length, 1);
});

test('evolution: accuracy only at minimum verified sample', () => {
  const few = core.intelligenceEvolution({ outcomes: [
    { agent: 'A8', correct: true, verified: true }] });
  assert.strictEqual(few.agents.A8.status, 'INSUFFICIENT_DATA');
  assert.strictEqual(few.agents.A8.accuracy, null);
  const many = Array.from({ length: 10 }, (_, i) => (
    { agent: 'A8', correct: i < 8, useful: i < 5, verified: true, time: 't' + i }));
  many.push({ agent: 'A8', correct: true, verified: false }); // ignored
  const evo = core.intelligenceEvolution({ outcomes: many });
  assert.strictEqual(evo.agents.A8.status, 'MEASURED');
  assert.strictEqual(evo.agents.A8.accuracy, 80);
  assert.strictEqual(evo.unverifiedOutcomesIgnored, 1);
});

test('founder briefing: counts computed from supplied evidence, EN/ES', () => {
  const reasoning = core.collaborativeReasoning({ claims: [
    { id: 'c1', by: 'A8', statement: 'three missed entries', evidence: 'j',
      timestamp: 't', a8Validated: true }] });
  const b = core.founderBriefing({ date: '2026-12-23', reasoning,
    overnight: { executions: [{}], exits: [{ pnl: 12.5 }, { pnl: -68 }],
      rejections: [{ qualified: true, reason: 'POSITION_ALREADY_OPEN', time: 't' }] },
    feed: { source: 'Yahoo delayed' } });
  assert.strictEqual(b.overnight.realizedPnl, -55.5);
  assert.strictEqual(b.validatedFindings, 1);
  assert.strictEqual(b.missedEntries.length, 1);
  assert.ok(b.greetingEn.includes('Good morning, Josue'));
  assert.ok(b.greetingEs.includes('Buenos días, Josue'));
  assert.ok(b.feed.includes('not real-time CME'));
  assert.strictEqual(b.teacherLessons.length, 1);
  assert.strictEqual(b.canPlaceOrders, false);
});

test('feed labels: proxy/delayed never real-time CME', () => {
  assert.ok(core.feedLabel({ source: 'SPX500 CFD proxy' }).includes('not ES/MES futures'));
  assert.ok(core.feedLabel(null).includes('UNVERIFIED'));
});
