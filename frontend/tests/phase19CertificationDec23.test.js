const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const { BOUNDARIES, buildRepairs, certification, phasePackages,
  auditGaps, sim101State, apply } =
  require("../src/components/dashboard/phase19Certification");

const dash = path.join(__dirname, "../src/components/dashboard");

test("build repairs name both Vercel blockers", () => {
  const r = buildRepairs();
  assert.equal(r.length, 2);
  assert.match(r[0].fix, /tickerSwitchLogic/);
  assert.match(r[1].fix, /t\.thinking/);
});

test("case conflict resolved: logic file renamed, imports updated", () => {
  assert.ok(fs.existsSync(path.join(dash, "tickerSwitchLogic.js")));
  for (const f of ["TickerSwitch.js", "ExecutionPanel.js"]) {
    const s = fs.readFileSync(path.join(dash, f), "utf8");
    assert.match(s, /tickerSwitchLogic/);
    assert.doesNotMatch(s, /from "[^"]*\/tickerSwitch"/);
  }
});

test("hook dependency t.thinking present in TraderIntelligence", () => {
  const s = fs.readFileSync(path.join(dash, "TraderIntelligence.js"), "utf8");
  assert.match(s, /t\.sourceScripted, t\.thinking,/);
});

test("no evidence = NOT_CERTIFIED, zero PASS", () => {
  const c = certification(null);
  assert.equal(c.verdict, "NOT_CERTIFIED");
  assert.equal(c.passCount, 0);
  assert.ok(c.rows.every((r) => r.status === "UNVERIFIABLE"));
});

test("verified without independent validator is not PASS", () => {
  const c = certification({ sixCharts: { verified: true, source: "journal",
    timestamp: "2026-12-23T16:00:00Z", validator: "moose" } });
  const row = c.rows.find((r) => r.id === "sixCharts");
  assert.equal(row.status, "PENDING_INDEPENDENT_VALIDATION");
  assert.equal(row.pass, false);
});

test("PASS only with verified evidence + Zelator/founder", () => {
  const c = certification({ sixCharts: { verified: true, source: "journal",
    timestamp: "2026-12-23T16:00:00Z", validator: "zelator" } });
  assert.equal(c.rows.find((r) => r.id === "sixCharts").status, "PASS");
  assert.equal(c.certified, false);
});

test("XIII-XVIII packages unverified until hash+test log delivered", () => {
  const p = phasePackages({ XVII: { sha256: "abc", testLog: "8/8", merged: true } });
  assert.equal(p.find((x) => x.phase === "XIII").status, "NOT_FOUND_OR_UNVERIFIED");
  assert.equal(p.find((x) => x.phase === "XVII").status, "MERGED");
});

test("audit gaps close only with evidence + validator", () => {
  assert.equal(auditGaps([]).status, "NO_GAPS_SUPPLIED");
  const a = auditGaps([{ id: "g1", evidence: "log", validator: "zelator" },
    { id: "g2", evidence: "log" }]);
  assert.equal(a.closed, 1);
  assert.deepEqual(a.open, ["g2"]);
});

test("Sim101 uncompiled/unreconciled, order submission always off", () => {
  assert.equal(sim101State(null).status, "UNCOMPILED");
  assert.equal(sim101State({ compiled: true, connected: true }).status,
    "CONNECTED_UNRECONCILED");
  assert.equal(sim101State({ compiled: true, connected: true,
    reconciled: true }).orderSubmission, false);
});

test("boundaries paper-only, apply refuses", () => {
  assert.equal(BOUNDARIES.canPlaceOrders, false);
  assert.equal(BOUNDARIES.maxPlannedRisk, 369);
  assert.equal(BOUNDARIES.dailyMaxLoss, -600);
  assert.equal(BOUNDARIES.independentPassIssued, false);
  assert.equal(apply().applied, false);
});
