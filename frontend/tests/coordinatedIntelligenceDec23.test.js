const test = require("node:test");
const assert = require("node:assert");
const { HIERARCHY, AGENTS, sanitizeForMemory, coordinateAgents, investigate,
  enforcerAnswer, teacherLesson, createInvestigationMemory,
  recordInvestigationOutcome, summarizeInvestigations } =
  require("../src/components/dashboard/coordinatedIntelligence");

const AT = "2026-12-23T09:42:00-05:00";
const signedReports = AGENTS.map((a) => ({ id: a.id, status: "OK",
  timestamp: AT, signed: true, observation: `${a.id} supplied` }));

test("hierarchy and agents are read-only, no trade permission", () => {
  assert.equal(AGENTS.length, 9);
  assert.ok(AGENTS.every((a) => a.trade_permission === false && a.read_only));
  assert.ok(HIERARCHY.every((h) => h.trade_permission === false));
  assert.equal(HIERARCHY[0].id, "FOUNDER");
});

test("no evidence: honest NO_EVIDENCE, nothing invented", () => {
  const inv = investigate({ at: AT });
  assert.equal(inv.classification, "NO_EVIDENCE");
  assert.equal(inv.validationVerdict, "UNVERIFIABLE");
  assert.ok(inv.missingEvidence.includes("JOURNAL_EVENTS_IN_WINDOW"));
  assert.match(enforcerAnswer(inv, "en"), /will not invent/i);
  assert.match(enforcerAnswer(inv, "es"), /no inventaré/i);
  assert.match(teacherLesson(inv, "en"), /timestamped evidence/i);
});

test("missed qualified entry blocked, with exact reason and time", () => {
  const inv = investigate({ at: AT, instrument: "MNQ",
    feed: { feedClass: "delayed", timestamp: AT },
    journalEvents: [{ kind: "REJECTION", qualified: true,
      reason: "AUTOMATION_PAUSED", timestamp: AT, journalRef: "seq-1" }],
    agentReports: signedReports,
    connect: { paperEngineVerified: true, persistenceVerified: true } });
  assert.equal(inv.classification, "MISSED_QUALIFIED_BLOCKED");
  assert.equal(inv.feedIsRealTimeCme, false);
  assert.equal(inv.independentlyValidated, true);
  assert.match(enforcerAnswer(inv, "en"), /AUTOMATION_PAUSED/);
  assert.match(teacherLesson(inv, "en"), /not chasing/i);
});

test("correctly skipped vs executed classifications", () => {
  const skipped = investigate({ at: AT, journalEvents: [
    { kind: "REJECTION", qualified: false, reason: "R3_ENGULFING_PENDING", timestamp: AT }] });
  assert.equal(skipped.classification, "CORRECTLY_SKIPPED");
  const done = investigate({ at: AT, journalEvents: [
    { kind: "EXECUTION", side: "SHORT", price: 27778.25, timestamp: AT }] });
  assert.equal(done.classification, "EXECUTED");
  assert.equal(done.executions[0].price, 27778.25);
});

test("unsigned reports and A8 discrepancy block validation; A9 violation surfaces", () => {
  const reports = signedReports.map((r) => r.id === "A8"
    ? { ...r, status: "DISCREPANCY", signed: false }
    : r.id === "A9" ? { ...r, status: "VIOLATION" } : r);
  const coord = coordinateAgents(reports, AT);
  assert.equal(coord.a8Discrepancy, true);
  assert.equal(coord.a9Violation, true);
  assert.equal(coord.connectCanVerify, false);
  const inv = investigate({ at: AT, agentReports: reports, dailyPnl: -618,
    journalEvents: [{ kind: "REJECTION", qualified: true,
      reason: "POSITION_ALREADY_OPEN", timestamp: AT }] });
  assert.equal(inv.validationVerdict, "UNVERIFIABLE");
  assert.ok(inv.missingEvidence.some((m) => m.startsWith("SIGNED_REPORTS")));
  assert.match(inv.steps.find((s) => s.agent === "A9").detail, /VIOLATION/);
});

test("proxy feed can never be labeled real-time CME", () => {
  const inv = investigate({ at: AT, feed: { feedClass: "proxy", timestamp: AT },
    journalEvents: [{ kind: "REJECTION", qualified: false, reason: "WAIT", timestamp: AT }] });
  assert.equal(inv.feedClass, "proxy");
  assert.equal(inv.feedIsRealTimeCme, false);
  assert.match(enforcerAnswer(inv, "en"), /not real-time CME/i);
});

test("memory sanitizes strategy/risk/secret keys; outcomes verified only", () => {
  assert.deepEqual(sanitizeForMemory({ ok: 1, riskLimit: 5, nested: { apiKey: "x", keep: 2 } }),
    { ok: 1, nested: { keep: 2 } });
  const inv = investigate({ at: AT, journalEvents: [
    { kind: "EXECUTION", side: "LONG", price: 100, timestamp: AT }] });
  const rec = createInvestigationMemory(inv, AT);
  assert.equal(recordInvestigationOutcome(rec, { pnl: 50 }).outcome, null);
  const done = recordInvestigationOutcome(rec,
    { verifiedSimulated: true, pnl: 50, journalRef: "seq-9" });
  const s = summarizeInvestigations([done, rec]);
  assert.equal(s.total, 2); assert.equal(s.verifiedOutcomes, 1);
  assert.equal(s.winRate, null); // insufficient sample, no rate claimed
});

test("paper-only invariants on every investigation", () => {
  const inv = investigate({ at: AT });
  assert.equal(inv.paperOnly, true);
  assert.equal(inv.canPlaceOrders, false);
  assert.equal(inv.limits.perTradeRiskCap, 369);
  assert.equal(inv.limits.dailyLossLimit, -600);
});
