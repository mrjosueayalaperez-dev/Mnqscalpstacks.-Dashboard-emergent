// Avatar + intelligence honesty audit (Dec 26, 2026, main ea0c8c6).
// Regression tests for defects found in audit — see PR body.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const dash = (f) => fs.readFileSync(
  path.join(__dirname, "..", "src", "components", "dashboard", f), "utf8");
const phase11 = require("../src/components/dashboard/phase11Integration");

test("blink is painted (lids), not data-attribute only; no pupil/brow bars", () => {
  const mouth = dash("AvatarMouth.js");
  const face = mouth.slice(mouth.indexOf("export function FaceOverlay"));
  assert.match(face, /face-lid-left|face-lid-\$\{side\}/);
  assert.match(face, /opacity: reduced \? 0/);
  assert.doesNotMatch(face, /brow\(anchors|eye\(anchors/);
  assert.match(face, /document\.hidden/); // Android: no hidden-tab ticking
});

test("lip-sync source wired + visible EN/ES label, both characters", () => {
  for (const f of ["TeacherIntelligence.js", "TraderIntelligence.js"]) {
    const src = dash(f);
    assert.match(src, /onSyncSource: setSyncSource/, f);
    assert.match(src, /syncSource=\{/, f);
    assert.match(src, /syncLabel\(/, f);
    assert.match(src, /SOURCE UNVERIFIED/, f); // unlabeled answer never blank
    assert.match(src, /FUENTE NO VERIFICADA/, f);
  }
});

test("immersive/duo/toggle Teacher uses Teacher face state, not Enforcer's", () => {
  const trader = dash("TraderIntelligence.js");
  assert.match(trader, /onFaceChange=\{setTeacherFace\}/);
  assert.match(trader, /teacher-duo-mouth/);
  assert.match(trader, /teacher-toggle-mouth/);
  assert.match(trader, /slot === "teacher" \? teacherFace\.state/);
  assert.match(dash("TeacherIntelligence.js"), /onFaceChange\(\{ state: faceState, viseme, syncSource \}\)/);
});

test("modes present EN/ES: Teacher Lesson/Coach/Research, Enforcer Teach/Watch/Command", () => {
  const teacherRoles = require("../src/components/dashboard/teacherRoles");
  const enforcerRoles = require("../src/components/dashboard/enforcerRoles");
  assert.deepStrictEqual(teacherRoles.TEACHER_ROLES, ["lesson", "coach", "research"]);
  assert.deepStrictEqual(enforcerRoles.ENFORCER_ROLES, ["teach", "watch", "command"]);
  for (const lang of ["en", "es"]) {
    for (const r of teacherRoles.TEACHER_ROLES) {
      assert.ok(teacherRoles.TEACHER_COPY[lang].roles[r], `${lang}/${r}`);
      assert.ok(teacherRoles.TEACHER_COPY[lang].roleNotes[r], `${lang}/${r} note`);
    }
  }
});

test("no THIS_PR placeholder status rendered by intelligence panels", () => {
  for (const f of ["researchLab.js", "scenarioEngine.js", "intelligenceCore.js",
    "missionOrchestrator.js", "phase6Intelligence.js", "phase19Certification.js"]) {
    assert.doesNotMatch(dash(f), /THIS_PR/, f);
  }
  const lab = require("../src/components/dashboard/researchLab");
  assert.ok(lab.CAPABILITIES.every((c) => /LOGIC_ONLY|SEPARATE_PANEL/.test(c.status)));
  const scen = require("../src/components/dashboard/scenarioEngine");
  assert.ok(scen.CAPABILITIES.some((c) => /SCOUT_ANALYST_GUARDIAN/.test(c.status)));
});

test("phase11 unwraps backend journal rows (nested entry, exit_pnl)", () => {
  const o = phase11.overnightFromJournal([
    { seq: 2, ts: "2026-12-24T15:00:00Z", kind: "EXIT", signal_id: "s1",
      entry: { exit_pnl: 44.5, exit_reason: "TAKE_PROFIT", symbol: "MNQ" } },
    { seq: 1, ts: "2026-12-24T14:00:00Z", kind: "EXECUTION", signal_id: "s1",
      entry: { fill_price: 26000, sl_price: 25960, tp_price: 26120, qty: 1, symbol: "ES" } },
  ]);
  assert.strictEqual(o.exits[0].pnl, 44.5);
  assert.strictEqual(o.executions[0].entry, 26000);
  assert.strictEqual(o.executions[0].instrument, "ES"); // not defaulted MNQ
});

test("coordinated props map supplied shapes (was always NO_EVIDENCE)", () => {
  const props = phase11.coordinatedProps({
    journal: { total: 500, entries: [
      { seq: 9, ts: "2026-12-24T14:00:00Z", kind: "REJECTION", signal_id: "s9",
        entry: { symbol: "MNQ", bridge: { risk_decision:
          { detail: { qualification_status: "qualified" } } } } }] },
    agentReports: { reports: [{ agent_id: "A8", signed: false,
      report: { status: "OK", generated_at: "2026-12-24T14:01:00Z" } }] },
    deployment: { feed_label: "delayed yahoo" },
  });
  assert.strictEqual(props.journalEvents[0].timestamp, "2026-12-24T14:00:00Z");
  assert.strictEqual(props.journalEvents[0].qualified, true);
  assert.strictEqual(props.agentReports[0].id, "A8");
  assert.strictEqual(props.feed.feedClass, "delayed"); // never upgraded
});

test("decision center traceable bounded tail + ES pending", () => {
  const payload = { journal: { total: 500, entries: [{ kind: "EXIT",
    entry: { exit_pnl: 10 } }] } };
  const en = phase11.decisionCenter(payload, "en");
  assert.strictEqual(en.journalEntries, 1);
  assert.strictEqual(en.journalTotal, 500);
  assert.strictEqual(en.journalCoverage, "BOUNDED_TAIL");
  const es = phase11.decisionCenter(payload, "es");
  assert.ok(es.pendingDecisions.some((d) => /Aceptación/.test(d)));
  assert.ok(!es.pendingDecisions.some((d) => /Signed-in device/.test(d)));
});

test("living panel: no silent mic/send placeholder; portrait wired", () => {
  const living = dash("LivingIntelligencePanel.js");
  assert.match(living, /disabled=\{!onAsk\}/);
  assert.match(living, /living-ask-unavailable/);
  const phase11Panel = dash("Phase11CommandCenter.js");
  assert.match(phase11Panel, /portraitSrc=\{living === "teacher"/);
  assert.match(phase11Panel, /key=\{living\}/);
});

test("regime panels distinguish unavailable from waiting, show fetch time", () => {
  for (const f of ["MarketRegimePanel.js", "RegimeDirectorPanel.js"]) {
    const src = dash(f);
    assert.match(src, /Candles unavailable/, f);
    assert.match(src, /Velas no disponibles/, f);
    assert.match(src, /credentials: "include"/, f);
    assert.match(src, /Last fetch/, f);
  }
});

test("replay/memory + Scout panels label unwired honestly EN/ES", () => {
  assert.match(dash("Phase15ReplayPanel.js"), /Import-only: backend memory\/replay is not wired/);
  assert.match(dash("Phase15ReplayPanel.js"), /Solo importación/);
  assert.match(dash("Phase17UnifiedOpsPanel.js"), /findings not wired/);
  assert.match(dash("Phase17UnifiedOpsPanel.js"), /sin hallazgos conectados/);
});
