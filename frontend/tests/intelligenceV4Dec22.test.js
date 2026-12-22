const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const { blinkAt, gazeFor, browFor, expressionFor } =
  require("../src/components/dashboard/facialIntelligence");
const { explainAgent } = require("../src/components/dashboard/agentExplain");
const { mergeMemory, sanitizePreferences } =
  require("../src/components/dashboard/crossDeviceMemory");
const { visemeForWord, classifySpeechError } =
  require("../src/components/dashboard/characterVoice");

test("blink closes and reopens, reduced-motion never blinks", () => {
  assert.strictEqual(blinkAt(0, 0, true), 0);
  const vals = Array.from({ length: 60 }, (_, i) => blinkAt(i * 50, 3, false));
  assert.ok(Math.max(...vals) > 0.8);
  assert.ok(vals.some((v) => v === 0));
});

test("gaze/brow differ by state and character identity", () => {
  assert.ok(gazeFor("thinking", 0, 7).x > gazeFor("listening", 0, 7).x);
  assert.ok(browFor("listening", "teacher").lift > browFor("listening", "enforcer").lift);
  assert.ok(browFor("thinking", "enforcer").angle > browFor("thinking", "teacher").angle);
  const ex = expressionFor({ state: "speaking", character: "teacher", viseme: { open: 0.9 }, nowMs: 1000 });
  assert.strictEqual(ex.character, "teacher");
  assert.ok(ex.head.nod > 0);
});

test("phoneme digraphs + speech error classification", () => {
  assert.strictEqual(visemeForWord("show").label, "round");
  assert.strictEqual(visemeForWord("think").label, "teeth");
  assert.strictEqual(visemeForWord("moon").label, "round");
  assert.strictEqual(classifySpeechError("not-allowed"), "mic_denied");
  assert.strictEqual(classifySpeechError("interrupted"), "interrupted");
  assert.strictEqual(classifySpeechError("blocked"), "blocked");
});

test("agent explain: missing evidence is not validation, EN/ES", () => {
  const ex = explainAgent(
    { agent_id: "A5", status: "ATTENTION", record_count: 0, records: [], classifications: {} },
    { generated_at: "2026-12-22T12:00:00Z" }, "en");
  assert.strictEqual(ex.healthy, false);
  assert.strictEqual(ex.evidence_available, false);
  assert.match(ex.verdict, /NOT validation/);
  assert.strictEqual(ex.trade_permission, false);
  const es = explainAgent(
    { agent_id: "A9", status: "COMPLIANT", record_count: 2,
      records: [{ classification: "COMPLIANT", timestamp_et: "t" }], classifications: { COMPLIANT: 2 } },
    {}, "es");
  assert.strictEqual(es.healthy, true);
  assert.match(es.identity, /SOLO VIGILA/);
});

test("cross-device merge strips risk keys, unions history", () => {
  const m = mergeMemory(
    { preferences: { language: "en", level: "beginner", topics: { risk: 9, agents: 2 }, updated_at: "2026-12-22T01:00:00Z" },
      history: [{ q: "a", a: "1", who: "enforcer" }] },
    { preferences: { language: "es", level: "advanced", topics: { agents: 5 }, updated_at: "2026-12-22T02:00:00Z" },
      history: [{ q: "b", a: "2", who: "teacher" }] });
  assert.strictEqual(m.preferences.language, "es");
  assert.strictEqual(m.preferences.topics.agents, 5);
  assert.strictEqual(m.preferences.topics.risk, undefined);
  assert.strictEqual(m.history.length, 2);
  assert.strictEqual(sanitizePreferences({ trade_permission: true }).trade_permission, undefined);
});

test("wiring present: face overlay, agent click, cross-device", () => {
  const root = path.join(__dirname, "..", "src", "components", "dashboard");
  const read = (f) => fs.readFileSync(path.join(root, f), "utf8");
  assert.match(read("AvatarMouth.js"), /FaceOverlay/);
  assert.match(read("TraderIntelligence.js"), /enforcer-face-v4/);
  assert.match(read("TraderIntelligence.js"), /cross-device/);
  assert.match(read("TeacherIntelligence.js"), /teacher-face-v4/);
  assert.match(read("AgentContextPanel.js"), /agent-explain-detail/);
});
