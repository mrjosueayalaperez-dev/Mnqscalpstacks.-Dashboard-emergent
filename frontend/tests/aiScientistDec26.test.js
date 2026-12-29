const test = require("node:test");
const assert = require("node:assert");
const S = require("../src/components/dashboard/aiScientist");

const hyp = { id: "H1", description: "VWAP retest holds", symbol: "MNQ",
  plannedRisk: 200, observation: { source: "journal", time: "2026-12-22T15:00:00Z" } };
// Clean evidence record: unique id, single symbol, verified, source,
// session, signal < entry < exit (strict validation, Dec 26 repair).
const rec = (d, pnl, extra = {}) => ({ id: "r" + d, symbol: "MNQ",
  verified: true, source: "journal", sessionId: "2026-12-" + d,
  signalTime: `2026-12-${d}T14:00:00Z`,
  entryTime: `2026-12-${d}T14:05:00Z`, exitTime: `2026-12-${d}T14:35:00Z`,
  grossPnl: pnl, plannedRisk: 100, ...extra });
const assumptions = { feesPerTrade: 4, slippagePerTrade: 2 };
// n clean daily records starting 2025-01-01: unique ids/sessions, no overlap.
const clean = (n, prefix = "c") => Array.from({ length: n }, (_, i) => {
  const day = new Date(Date.UTC(2025, 0, 1 + i));
  const iso = h => new Date(day.getTime() + h * 3600e3).toISOString();
  return { id: prefix + i, symbol: "MNQ", verified: true, source: "journal",
    sessionId: day.toISOString().slice(0, 10),
    signalTime: iso(14), entryTime: iso(14.1), exitTime: iso(14.6),
    grossPnl: i % 3 === 0 ? -20 : 30, pnl: i % 3 === 0 ? -20 : 30,
    plannedRisk: 100 };
});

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
test("observations: invalid feature/outcome + NaN risk rejected (Dec 28)", () => {
  const out = S.validateObservations([
    { id: "f1", source: "j", time: "2026-12-22T15:00:00Z",
      featureTime: "not-a-date", outcomeTime: "2026-12-22T15:30:00Z" },
    { id: "f2", source: "j", time: "2026-12-22T15:00:00Z",
      featureTime: "2026-12-22T15:00:00Z" },
    { id: "f3", source: "j", time: "2026-12-22T15:00:00Z", plannedRisk: NaN },
    { id: "f4", source: "j", time: "2026-12-22T15:00:00Z", plannedRisk: -5 },
  ]);
  assert.equal(out.valid.length, 0);
  assert.equal(out.rejected.length, 4);
  assert.equal(S.registerHypothesis({ ...hyp, plannedRisk: NaN }).ok, false);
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
test("experiment rejects lookahead records via strict evidence gate", () => {
  const bad = rec("15", 100, { signalTime: "2026-12-15T15:00:00Z" });
  const out = S.runExperiment({ hypothesis: hyp, records: [bad], assumptions });
  assert.equal(out.status, "UNVERIFIABLE");
  assert.ok(out.invalidRecords.some(r => /LOOKAHEAD/.test(r.reason)));
});
test("challenger vs frozen Strategy B: not comparable on thin sample", () => {
  const out = S.challengerVsFrozenB({
    strategyB: { name: "B", trades: clean(1, "b") },
    challenger: { name: "C", trades: clean(1, "x") } });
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

// --- MNQ 1. independent acceptance: seven adversarial checks (Dec 26) ---
test("ADV1 duplicate records rejected, experiment UNVERIFIABLE", () => {
  const dup = [...clean(10), clean(10)[3]];
  const out = S.runExperiment({ hypothesis: hyp, records: dup, assumptions });
  assert.equal(out.status, "UNVERIFIABLE");
  assert.equal(out.performance, null);
  assert.ok(out.invalidRecords.some(r => /duplicate/.test(r.reason)));
  const relabeled = [...clean(10), { ...clean(10)[3], id: "other" }];
  assert.equal(S.validateEvidenceRecords(relabeled).status, "UNVERIFIABLE");
});
test("ADV2 mixed-symbol records rejected (MNQ/ES never pooled)", () => {
  const mixed = [...clean(10), { ...clean(1, "es")[0], symbol: "ES",
    id: "es1", sessionId: "2026-01-01",
    signalTime: "2026-01-01T14:00:00Z", entryTime: "2026-01-01T14:05:00Z",
    exitTime: "2026-01-01T14:35:00Z" }];
  const out = S.runExperiment({ hypothesis: hyp, records: mixed, assumptions });
  assert.equal(out.status, "UNVERIFIABLE");
  assert.ok(out.invalidRecords.some(r => /mixed-symbol/.test(r.reason)));
});
test("ADV3 invalid timestamps rejected, never silently valid", () => {
  const bad = clean(5); bad[2] = { ...bad[2], entryTime: "not-a-date" };
  const out = S.runExperiment({ hypothesis: hyp, records: bad, assumptions });
  assert.equal(out.status, "UNVERIFIABLE");
  assert.ok(out.invalidRecords.some(r => /invalid timestamp/.test(r.reason)));
});
test("ADV4 overlapping holding periods rejected", () => {
  const recs = clean(5);
  recs[1] = { ...recs[1], id: "ov1", sessionId: recs[0].sessionId,
    signalTime: recs[0].signalTime, entryTime: recs[0].entryTime,
    exitTime: new Date(Date.parse(recs[0].exitTime) + 3600e3).toISOString(),
    grossPnl: 999, pnl: 999 };
  const out = S.validateEvidenceRecords(recs);
  assert.equal(out.status, "UNVERIFIABLE");
  assert.ok(out.rejected.some(r => /overlapping|duplicate/.test(r.reason)));
});
test("ADV5 unverified records rejected in experiment and challenger", () => {
  const recs = clean(10); recs[4] = { ...recs[4], verified: false };
  assert.equal(S.runExperiment({ hypothesis: hyp, records: recs, assumptions }).status,
    "UNVERIFIABLE");
  const ch = S.challengerVsFrozenB({ strategyB: { name: "B", trades: clean(200, "b") },
    challenger: { name: "C", trades: recs } });
  assert.equal(ch.comparable, false);
  assert.equal(ch.evidenceStatus, "UNVERIFIABLE");
});
test("ADV6 UNVERIFIABLE propagates; 10-record challenger never comparable", () => {
  const noAssumptions = S.runExperiment({ hypothesis: hyp,
    records: clean(700), assumptions: null });
  assert.equal(noAssumptions.status, "UNVERIFIABLE");
  assert.equal(noAssumptions.performance, null);
  const thin = S.challengerVsFrozenB({ strategyB: { name: "B", trades: clean(10, "b") },
    challenger: { name: "C", trades: clean(10, "x") } });
  assert.equal(thin.comparable, false);
  assert.equal(thin.promotionEligible, false);
});
test("ADV7 self-asserted A8/A9 booleans are not verifiable", () => {
  const out = S.researchCouncilReview({ proposal: "promote H1", claims: [
    { id: "c1", by: "Scientist", statement: "works", evidence: "pkg",
      timestamp: "2026-12-26T00:00:00Z", a8Validated: true, a9Compliant: true }] });
  assert.equal(out.a8Verifiable, false);
  assert.equal(out.a9Verifiable, false);
  assert.equal(out.recommendation.action, "CONTINUE_RESEARCH");
});

// --- Clean positive controls ---
test("POS clean experiment: 200+ unique OOS, 60+ sessions, eligible, still BLOCKED", () => {
  const out = S.runExperiment({ hypothesis: hyp, records: clean(700), assumptions });
  assert.equal(out.status, "MEASURED_RESEARCH_ONLY");
  assert.ok(out.uniqueOosObservations >= 200);
  assert.ok(out.qualifyingSessions >= 60);
  assert.equal(out.promotionEligible, true);
  assert.equal(out.promotion, "BLOCKED");
  assert.ok(out.performance && out.performance.sample >= 200);
  assert.equal(out.canPlaceOrders, false);
});
test("POS clean challenger: both 200/60 verified, comparable, promotion BLOCKED", () => {
  const out = S.challengerVsFrozenB({ strategyB: { name: "B", trades: clean(200, "b") },
    challenger: { name: "C", trades: clean(200, "x") } });
  assert.equal(out.comparable, true);
  assert.equal(out.promotionEligible, true);
  assert.equal(out.promotion, "BLOCKED");
  assert.equal(out.tradePermission, false);
});
test("POS council: explicit A8+A9 evidence records are verifiable", () => {
  const out = S.researchCouncilReview({ proposal: "review H1", claims: [
    { id: "c1", by: "Scientist", statement: "measured", evidence: "pkg-177",
      timestamp: "2026-12-26T00:00:00Z",
      a8: { by: "A8", status: "VALIDATED", evidence: "a8-report",
        timestamp: "2026-12-26T01:00:00Z" },
      a9: { by: "A9", status: "COMPLIANT", evidence: "a9-report",
        timestamp: "2026-12-26T02:00:00Z" } }] });
  assert.equal(out.a8Verifiable, true);
  assert.equal(out.a9Verifiable, true);
  assert.equal(out.recommendation.action, "PRESENT_TO_FOUNDER");
  assert.equal(out.recommendation.autoApply, false);
});
