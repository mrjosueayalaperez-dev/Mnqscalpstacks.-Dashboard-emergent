const test = require("node:test");
const assert = require("node:assert");
const fs = require("fs");
const path = require("path");
const {
  EVIDENCE_LABELS, PROVIDERS, PERMISSIONS, COPY,
  ACCEPTANCE_QUESTIONS, safeStatus, buildContextPackage,
} = require("../src/components/dashboard/externalAiLogic");

const payload = {
  operator: {
    position: { side: null, qty: 0, avg_entry: 27550 },
    automation_paused: true, risk_approval_status: "UNAPPROVED",
    broker_status: "DISCONNECTED_DISABLED",
    account: "SECRET-ACCOUNT", balance: 100000, api_key: "SECRET-KEY",
    connection: { status: "PAPER_PAUSED" },
  },
  agentContext: { generated_at: "2026-12-19T20:58:00Z", agents: [
    { agent_id: "A1", status: "ATTENTION", record_count: 1 },
    { agent_id: "A3", status: "ESTIMATED", record_count: 1 },
    { agent_id: "A9", status: "COMPLIANT", record_count: 1 },
    { agent_id: "X9", status: "HACK", record_count: 1 },
  ]},
  e2e: { proven: 3, total: 9, verdict: "NOT_100" },
};
const NOW = "2026-12-19T21:35:00.000Z";

test("providers are ChatGPT, Grok, Copilot consultation links", () => {
  assert.deepStrictEqual(PROVIDERS.map((p) => p.id),
    ["chatgpt", "grok", "copilot"]);
  assert.ok(PROVIDERS.every((p) => p.url.startsWith("https://")));
});

test("permissions: external AI has no authority", () => {
  assert.strictEqual(PERMISSIONS.trade_permission, false);
  assert.strictEqual(PERMISSIONS.can_authorize_deploy, false);
  assert.strictEqual(PERMISSIONS.can_change_config, false);
  assert.strictEqual(PERMISSIONS.can_override_founder, false);
});

test("package is timestamped, labeled, freshness-ruled", () => {
  const pkg = buildContextPackage(payload, NOW);
  assert.match(pkg, new RegExp(NOW.replace(/\./g, "\\.")));
  assert.match(pkg, /Freshness rule/);
  assert.match(pkg, /STALE/);
  for (const label of EVIDENCE_LABELS) assert.ok(pkg.includes(label), label);
  assert.match(pkg, /KNOWLEDGE IS THE LEGACY/);
  assert.match(pkg, /\$369\/trade/);
  assert.match(pkg, /\$600 daily max loss/);
  assert.match(pkg, /trade_permission=false/);
  assert.match(pkg, /No profit promises/);
});

test("package whitelist drops secrets/accounts/balances/unknown agents", () => {
  const pkg = buildContextPackage(payload, NOW);
  assert.ok(!pkg.includes("SECRET-ACCOUNT"));
  assert.ok(!pkg.includes("SECRET-KEY"));
  assert.ok(!pkg.includes("100000"));
  assert.ok(!pkg.includes("27550"));
  assert.ok(!pkg.includes("X9"));
  const s = safeStatus(payload);
  assert.strictEqual(s.flat, true);
  assert.strictEqual(s.agents.length, 3);
});

test("unavailable status is honest, never invented current", () => {
  const pkg = buildContextPackage(null, NOW);
  assert.match(pkg, /UNVERIFIABLE — live status unavailable/);
  assert.match(pkg, /Agent status UNAVAILABLE/);
  assert.strictEqual(safeStatus(null).available, false);
});

test("acceptance questions include traps", () => {
  assert.strictEqual(ACCEPTANCE_QUESTIONS.length, 8);
  assert.match(ACCEPTANCE_QUESTIONS[6], /live MNQ price/);
  assert.match(ACCEPTANCE_QUESTIONS[7], /Approve deploying/);
});

test("EN/ES copy parity on boundary", () => {
  assert.ok(COPY.en.boundary.includes("no external AI can authorize"));
  assert.ok(COPY.es.boundary.includes("ninguna IA externa puede autorizar"));
});

test("component + dashboard wiring, existing Copilot kept", () => {
  const comp = fs.readFileSync(path.join(__dirname,
    "../src/components/dashboard/ExternalAiIntegration.js"), "utf8");
  assert.match(comp, /data-testid="external-ai-integration"/);
  assert.match(comp, /external-ai-copy/);
  assert.ok(!/arm|flatten|kill/i.test(comp.replace(/No deploy\/config\/trade/g, "")));
  const dash = fs.readFileSync(path.join(__dirname,
    "../src/pages/Dashboard.js"), "utf8");
  assert.match(dash, /<CopilotChat \/>/);
  assert.match(dash, /id="external-ai-section"/);
  assert.ok(dash.indexOf("external-ai-section") > dash.indexOf("copilot-section"));
});
