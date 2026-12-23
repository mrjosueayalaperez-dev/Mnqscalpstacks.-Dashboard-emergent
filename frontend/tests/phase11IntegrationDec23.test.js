// Phase XI integration wiring tests (Dec 23, 2026). Pure logic only.
const test = require('node:test');
const assert = require('node:assert');
const { LIMITS, PANELS_WIRED, journalEntries, overnightFromJournal,
  agentReportsFrom, feedFrom, decisionCenter, acceptanceStatus } =
  require('../src/components/dashboard/phase11Integration');

test('limits: paper only, $369/-$600, no order or risk authority', () => {
  assert.strictEqual(LIMITS.maxPlannedRiskPerTrade, 369);
  assert.strictEqual(LIMITS.dailyMaxLoss, -600);
  assert.strictEqual(LIMITS.canPlaceOrders, false);
  assert.strictEqual(LIMITS.canModifyRisk, false);
  assert.strictEqual(PANELS_WIRED.length, 9);
});

test('journal entries: all known payload shapes, empty when missing', () => {
  assert.deepStrictEqual(journalEntries(null), []);
  assert.strictEqual(journalEntries({ journal: [{ kind: 'EXECUTION' }] }).length, 1);
  assert.strictEqual(journalEntries({ journal: { entries: [1, 2] } }).length, 2);
  assert.strictEqual(journalEntries({ journal: { journal: { entries: [1] } } }).length, 1);
});

test('overnight mapping: journal fields only, TP2 never invented', () => {
  const o = overnightFromJournal([
    { kind: 'EXECUTION', ts: 't1', fill_price: 27778.25, sl_price: 27874.75, tp_price: 26304.5, qty: 1 },
    { kind: 'EXIT_SHORT', ts: 't2', reason: 'TIME_EXIT', pnl: -74 },
    { kind: 'REJECTION', ts: 't3', qualified: true, reason: 'AUTOMATION_PAUSED' },
    null,
  ]);
  assert.strictEqual(o.executions.length, 1);
  assert.strictEqual(o.executions[0].entry, 27778.25);
  assert.strictEqual(o.executions[0].target, 26304.5);
  assert.strictEqual('tp2' in o.executions[0], false);
  assert.strictEqual(o.exits[0].pnl, -74);
  assert.strictEqual(o.rejections[0].qualified, true);
});

test('agent reports normalize; missing stays empty', () => {
  assert.deepStrictEqual(agentReportsFrom(null), []);
  const r = agentReportsFrom({ agentReports: { A9: { status: 'VIOLATION' } } });
  assert.strictEqual(r[0].agent, 'A9');
  assert.strictEqual(r[0].signed, false);
});

test('feed: delayed/proxy never labeled real-time CME', () => {
  assert.strictEqual(feedFrom(null), null);
  assert.strictEqual(feedFrom({ deployment: { git_commit: 'x' } }).liveCme, false);
  assert.match(feedFrom({ deployment: { feed_label: 'SPX500 CFD proxy' } }).source, /proxy/);
  assert.strictEqual(feedFrom({ deployment: { live_cme: true } }).liveCme, true);
});

test('decision center: counts from payload, pending named, no auto-execute', () => {
  const c = decisionCenter({ operator: { daily_pnl: -74, position_flat: true },
    journal: { entries: [{ kind: 'EXECUTION' }, { kind: 'EXIT' }] } });
  assert.strictEqual(c.dailyPnl, -74);
  assert.strictEqual(c.executions, 1);
  assert.strictEqual(c.sim101, 'UNVERIFIABLE');
  assert.strictEqual(c.autoExecute, false);
  assert.ok(c.pendingDecisions.some((d) => /Zelator/.test(d)));
});

test('acceptance: 15 scenarios, Sim101 + memory honestly not proven', () => {
  const a = acceptanceStatus();
  assert.strictEqual(a.length, 15);
  assert.match(a[6].status, /BLOCKED_SIM101/);
  assert.match(a[10].status, /NOT_PROVEN/);
  assert.ok(!a.some((x) => x.status === 'PASS'));
});
