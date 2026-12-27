const test = require("node:test");
const assert = require("node:assert");
const S = require("../src/components/dashboard/aiScientist");

const hyp = { id: "H1", description: "VWAP retest holds", symbol: "MNQ",
  plannedRisk: 200, observation: { source: "journal", time: "2026-12-22T15:00:00Z" } };
const rec = (d, pnl) => ({ signalTime: `2026-12-${d}T14:00:00Z`,
  entryTime: `2026-12-${d}T14:05:00Z`, grossPnl: pnl, plannedRisk: 100 });
const assumptions = { feesPerTrade: 4, slippagePerTrade: 2 };

test("safeguards: research only, no orders/arm/auto-apply, $369/-$600", () => {
  assert.equal(S.SAFEGUARDS.tradePermission, false);
  assert.equal(S.SAFEGUARDS.canPlaceOrders, false);
  assert.equal(S.SAFEGUARDS.autoApply, false);
  assert.equal(S.SAFEGUARDS.brokerAccess, false);
  assert.equal(S.SAFEGUARDS.maxPlannedRiskPerTrade, 369);
  assert.equal(S.SAFEGUARDS.dailyMaxLoss, -600);
  assert.equal(S.SAFEGUARDS.recurringAiExpense, false);
});
test("hypothesis registration requires evidence, rejects excess risk", () => {
  assert.equal(S.registerHypothesis(hyp).ok, true);
  assert.equal(S.registerHypothesis({ id: "X" }).ok, false);
  assert.equal(S.registerHypothesis({ ...hyp, plannedRisk: 400 }).ok, false);
});
test("observations: duplicates, leakage, invalid ts, excess risk rejected", () => {
  const out = S.validateObservations([
    { id: "a", source: "j", time: "2026-12-22T15:00:00Z" },
    { id: "a", source: "j", time: "2026-12-22T15:01:00Z" },
    { id: "b", source: "j", time: "not-a-date" },
    { id: "c", source: "j", time: "2026-12-22T15:00:00Z",
      featureTime: "2026-12-22T16:00:00Z", outcomeTime: "2026-12-22T15:30:00Z" },
    { id: "d", source: "j", time: "2026-12-22T15:00:00Z", plannedRisk: 999 },
    { id: "e", time: "2026-12-22T15:00:00Z" },
  ]);
  assert.equal(out.valid.length, 1);
  assert.equal(out.rejected.length, 5);
  assert.ok(out.rejected.some(r => /LEAKAGE/.test(r.reason)));
});
test("chronological split never shuffles, no train/OOS overlap", () => {
  const records = [rec("24", 10), rec("20", 10), rec("22", 10), rec("21", 10),
    rec("23", 10), rec("19", 10), rec("18", 10), rec("17", 10), rec("16", 10), rec("15", 10)];
  const { train, oos, noOverlap, shuffled } = S.chronologicalSplit(records);
  assert.equal(shuffled, false);
  assert.equal(noOverlap, true);
  assert.ok(Date.parse(train[0].entryTime) < Date.parse(oos[0].entryTime));
});
test("experiment insufficient sample: performance not claimed, promotion blocked", () => {
  const out = S.runExperiment({ hypothesis: hyp,
    records: [rec("15", 50), rec("16", -20), rec("17", 30)], assumptions });
  assert.equal(out.status, "INSUFFICIENT_DATA");
  assert.equal(out.performance, null);
  assert.equal(out.promotion, "BLOCKED");
  assert.match(out.dataLabel, /not real-time CME/);
  assert.equal(out.canPlaceOrders, false);
});
test("experiment rejects lookahead records via Research Lab backtest", () => {
  const bad = { signalTime: "2026-12-15T15:00:00Z",
    entryTime: "2026-12-15T14:00:00Z", grossPnl: 100, plannedRisk: 100 };
  const out = S.runExperiment({ hypothesis: hyp, records: [bad], assumptions });
  assert.ok(out.invalidRecords.some(r => /LOOKAHEAD/.test(r.reason)));
});
test("challenger vs frozen Strategy B: not comparable on thin sample", () => {
  const out = S.challengerVsFrozenB({
    strategyB: { name: "B", trades: [{ verified: true, pnl: 10 }] },
    challenger: { name: "C", trades: [{ verified: true, pnl: 999 }] } });
  assert.equal(out.comparable, false);
  assert.equal(out.frozen.mutableByScientist, false);
  assert.equal(out.tradePermission, false);
});
test("research council: A8/A9, unresolved without evidence, no auto-apply", () => {
  const out = S.researchCouncilReview({ proposal: "promote H1",
    claims: [{ id: "c1", by: "Scientist", statement: "works" }] });
  assert.equal(out.recommendation.action, "CONTINUE_RESEARCH");
  assert.equal(out.recommendation.autoApply, false);
  assert.equal(out.a9WatchOnly, true);
  assert.equal(out.a9TradePermission, false);
});
test("honest Phase 2 evidence + EN/ES section", () => {
  assert.equal(S.PHASE2_EVIDENCE.zelatorVerdict, "FAIL");
  assert.equal(S.PHASE2_EVIDENCE.candidatePromotion, "BLOCKED");
  assert.equal(S.PHASE2_EVIDENCE.pairedTradesSample, 30);
  assert.equal(S.PHASE2_EVIDENCE.requiredObservations, 200);
  const en = S.scientistSection("en"), es = S.scientistSection("es");
  assert.match(en.title, /Research Only/);
  assert.match(es.title, /solo investigación/);
  assert.equal(en.components.length, 6);
  assert.ok(en.failures.some(f => /FAIL/.test(f)));
  assert.equal(es.canPlaceOrders, false);
});
