const test = require("node:test");
const assert = require("node:assert");
const { AGENTS_V5, evaluateMarket, selectOpportunity, createMemoryRecord,
  recordOutcome, summarizeMemory, explainDecision } =
  require("../src/components/dashboard/opportunitySelectorV5");

const good = (instrument, extra = {}) => ({ instrument, feedClass: "delayed",
  price: 27778.25, timestamp: "2026-12-23T02:31:00-05:00", qualified: true,
  entry: 27778.25, stop: 27874.75, tp1: 27700, tp2: 27650, plannedRisk: 193,
  tier: "OUTER", mtfAgree: true, volumeConfirmed: true, volumeSource: "real",
  validatorPass: true, direction: "SHORT", ...extra });

test("agents read-only, no trade permission", () => {
  assert.equal(AGENTS_V5.length, 9);
  assert.ok(AGENTS_V5.every((a) => a.trade_permission === false && a.read_only));
});
test("awaiting data defaults to WAIT / no trade", () => {
  const d = selectOpportunity({});
  assert.equal(d.action, "NO_TRADE");
  assert.equal(d.mnq.status, "AWAITING_DATA");
});
test("one qualified market selected; ES needs risk approval", () => {
  assert.equal(selectOpportunity({ mnq: good("MNQ") }).selected, "MNQ");
  const esOnly = selectOpportunity({ es: good("ES", { price: 7345.5 }) });
  assert.equal(esOnly.selected, null);
  assert.ok(esOnly.reasons.includes("ES_RISK_APPROVAL_REQUIRED"));
  assert.equal(selectOpportunity({ es: good("ES", { price: 7345.5 }),
    esRiskApproved: true }).selected, "ES");
});
test("both qualified compared by evidence score, tie to MNQ", () => {
  const d = selectOpportunity({ mnq: good("MNQ", { tier: "INNER" }),
    es: good("ES", { price: 7345.5 }), esRiskApproved: true });
  assert.equal(d.selected, "ES");
  const tie = selectOpportunity({ mnq: good("MNQ"),
    es: good("ES", { price: 7345.5 }), esRiskApproved: true });
  assert.equal(tie.selected, "MNQ");
});
test("open position = monitor only; daily limit blocks", () => {
  assert.equal(selectOpportunity({ mnq: good("MNQ"),
    openPosition: { instrument: "MNQ" } }).action, "MONITOR_ONLY");
  assert.equal(selectOpportunity({ mnq: good("MNQ"), dailyPnl: -600 }).action, "BLOCKED");
});
test("invalid/proxy/estimated/risk-cap data cannot qualify", () => {
  assert.equal(evaluateMarket(good("MNQ", { dataValid: false })).qualified, false);
  assert.equal(evaluateMarket(good("ES", { feedClass: "proxy" })).qualified, false);
  assert.equal(evaluateMarket(good("MNQ", { volumeSource: "estimated" })).qualified, false);
  assert.equal(evaluateMarket(good("MNQ", { plannedRisk: 400 })).qualified, false);
});
test("engine confidence is display-only, not probability", () => {
  const m = evaluateMarket(good("MNQ", { engineConfidence: 90 }));
  assert.equal(m.engineConfidenceDisplayOnly, 90);
  assert.equal(m.confidenceIsCalibratedProbability, false);
});
test("memory: only verified simulated outcomes, rate needs sample", () => {
  const rec = createMemoryRecord(good("MNQ"), { selected: "MNQ" }, "2026-12-23T02:31:00-05:00");
  assert.equal(recordOutcome(rec, { pnl: 100 }).outcome, null);
  const done = recordOutcome(rec, { verifiedSimulated: true, pnl: 100, journalRef: "seq-1" });
  const s = summarizeMemory([done]);
  assert.equal(s[0].n, 1); assert.equal(s[0].winRate, null);
});
test("explain EN/ES", () => {
  assert.match(explainDecision(selectOpportunity({}), "en"), /no trade/i);
  assert.match(explainDecision(selectOpportunity({}), "es"), /no operar/i);
});
