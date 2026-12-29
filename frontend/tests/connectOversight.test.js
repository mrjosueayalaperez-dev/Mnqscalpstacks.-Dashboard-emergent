const test = require("node:test");
const assert = require("node:assert");
const fs = require("fs");
const path = require("path");
const {
  EVIDENCE_LABELS, PERMISSIONS, COPY, evidenceLabel,
  agentRows, discrepancies, healthRows, progressSummary,
} = require("../src/components/dashboard/connectOversightLogic");

const payload = {
  operator: { position: { side: null, qty: 0 }, automation_paused: true,
    kill_switch: false, daily_pnl: 0, daily_trades: 0, max_daily_loss: -600,
    risk_approval_status: "UNAPPROVED", persistence_ok: true,
    journal_failures: 0, connection: { status: "DISCONNECTED_DISABLED" } },
  agentContext: { generated_at: "2026-12-19T11:48:31Z", agents: [
    { agent_id: "A1", status: "ATTENTION", record_count: 1 },
    { agent_id: "A3", status: "ESTIMATED", record_count: 1 },
    { agent_id: "A6", status: "OK_DELAYED", record_count: 1 },
    { agent_id: "A8", status: "DISCREPANCY", record_count: 316 },
    { agent_id: "A9", status: "COMPLIANT", record_count: 1 },
  ]},
  agentReports: { signed_count: 0, unsigned_count: 9 },
  journal: { journal: { entries: [{ kind: "SESSION_RESET" }, { kind: "EXIT" }] } },
  bridge: { environment: "PAPER" },
  e2e: { proven: 3, total: 9, verdict: "NOT_100" },
};

test("evidence labels complete", () => {
  assert.deepStrictEqual(EVIDENCE_LABELS,
    ["VERIFIED","ESTIMATED","DELAYED","PROPOSED","UNVERIFIABLE","AI INTERPRETATION"]);
  assert.strictEqual(evidenceLabel("OK"), "VERIFIED");
  assert.strictEqual(evidenceLabel("ESTIMATED"), "ESTIMATED");
  assert.strictEqual(evidenceLabel("OK_DELAYED"), "DELAYED");
  assert.strictEqual(evidenceLabel("DISCREPANCY"), "UNVERIFIABLE");
  assert.strictEqual(evidenceLabel("NO_DATA"), "UNVERIFIABLE");
});

test("permissions: oversight has no trading authority", () => {
  assert.strictEqual(PERMISSIONS.trade_permission, false);
  assert.strictEqual(PERMISSIONS.can_place_orders, false);
  assert.strictEqual(PERMISSIONS.can_arm_or_flatten, false);
  assert.strictEqual(PERMISSIONS.can_change_risk, false);
});

test("registry A1-A9 with assignments, missing agent UNAVAILABLE", () => {
  const rows = agentRows(payload.agentContext, "en");
  assert.strictEqual(rows.length, 9);
  assert.strictEqual(rows[0].status, "ATTENTION");
  assert.strictEqual(rows[1].status, "UNAVAILABLE");
  assert.ok(rows.every((r) => r.permissions.includes("trade_permission=false")));
  assert.ok(agentRows(null, "es").every((r) => r.label === "UNVERIFIABLE"));
});

test("discrepancies surface attention, unsigned, e2e, risk", () => {
  const d = discrepancies(payload, "en").join("\n");
  assert.match(d, /A1: ATTENTION/);
  assert.match(d, /A8: DISCREPANCY/);
  assert.match(d, /0 signed \/ 9 unsigned/);
  assert.match(d, /E2E proof: 3\/9/);
  assert.match(d, /Risk approval: UNAPPROVED/);
  assert.match(discrepancies({}, "es").join("\n"), /NO DISPONIBLE/);
});

test("discrepancies surface A8 UNVERIFIABLE + A9 UNSAFE-STATE (Dec 28 live)", () => {
  const live = { ...payload, agentContext: { agents: [
    { agent_id: "A1", status: "ATTENTION", record_count: 1 },
    { agent_id: "A8", status: "UNVERIFIABLE", record_count: 640 },
    { agent_id: "A9", status: "UNSAFE-STATE", record_count: 3 },
    { agent_id: "A6", status: "OK_DELAYED", record_count: 1 },
  ]}};
  const d = discrepancies(live, "en").join("\n");
  assert.match(d, /A8: UNVERIFIABLE/);
  assert.match(d, /A9: UNSAFE-STATE/);
  assert.doesNotMatch(d, /A6: OK_DELAYED/);
});

test("health + progress honest, failure-isolated", () => {
  assert.ok(healthRows(payload, "en").some((h) => h.label === "DELAYED"));
  assert.ok(healthRows({}, "en").every((h) => h.value));
  const p = progressSummary(payload, "en");
  assert.strictEqual(p.dailyPnl, 0);
  assert.strictEqual(p.journalKinds.EXIT, 1);
  assert.strictEqual(progressSummary({}, "es").dailyPnl, null);
});

test("EN/ES copy boundary", () => {
  assert.match(COPY.en.boundary, /OVERSIGHT ≠ TRADING AUTHORITY/);
  assert.match(COPY.es.boundary, /SUPERVISIÓN ≠ AUTORIDAD/);
});

test("component is GET-only, no trading controls", () => {
  const src = fs.readFileSync(path.join(__dirname,
    "../src/components/dashboard/ConnectOversight.js"), "utf8");
  assert.ok(!/axios\.(post|put|patch|delete)/.test(src));
  assert.ok(!/operator\/order|control\//.test(src));
  assert.match(src, /connect-oversight/);
});
