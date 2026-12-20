/**
 * Teacher three intelligences + character voice loop tests
 * (founder Dec 19, 2026). Run:
 *   node --test frontend/tests/teacherIntelligence.test.js
 */
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const teacher = require("../src/components/dashboard/teacherRoles");
const voice = require("../src/components/dashboard/characterVoice");

test("teacher roles are lesson/coach/research, trade_permission false", () => {
  assert.deepEqual(teacher.TEACHER_ROLES, ["lesson", "coach", "research"]);
  assert.equal(teacher.TEACHER_TRADE_PERMISSION, false);
  assert.equal(teacher.normalizeTeacherRole("coach"), "coach");
  assert.equal(teacher.normalizeTeacherRole("command"), "lesson");
});

test("EN/ES copy parity for roles, chips, follow-ups", () => {
  for (const lang of ["en", "es"]) {
    const t = teacher.TEACHER_COPY[lang];
    for (const role of teacher.TEACHER_ROLES) {
      assert.ok(t.roles[role], `${lang} ${role} label`);
      assert.ok(t.roleNotes[role].length > 20);
      assert.ok(t.roleChips[role].length >= 3);
      assert.ok(t.followUps[role].length >= 3);
      assert.ok(t.placeholders[role]);
    }
    assert.match(t.paperOnly, /trade_permission=false/);
    assert.ok(t.greeting.length > 50);
  }
});

test("teacher never buys/sells: execution cross-links to Enforcer", () => {
  for (const q of ["Buy 1 MNQ paper", "Sell MNQ now", "Compra 1 MNQ", "go long"]) {
    assert.equal(teacher.isTeacherExecutionRequest(q), true, q);
    const a = teacher.buildTeacherFallbackAnswer("lesson", q, null, "en");
    assert.match(a, /ENFORCER/);
    assert.match(a, /trade_permission=false/);
  }
  assert.equal(teacher.isTeacherExecutionRequest("Teach me VWAP"), false);
});

test("lesson fallback is expanded curriculum, labeled scripted", () => {
  const a = teacher.buildTeacherFallbackAnswer("lesson", "Teach me VWAP and EMA21", null, "en");
  assert.match(a, /SCRIPTED\/CONTEXT · TEACHER lesson/);
  // Dec 20 conversation focus: concise direct lesson first; the
  // example + check-yourself walk comes on a detail request.
  assert.doesNotMatch(a, /Check yourself/);
  const detailed = teacher.buildTeacherFallbackAnswer(
    "lesson", "Teach me VWAP and EMA21 in detail", null, "en");
  assert.match(detailed, /Check yourself/);
  const es = teacher.buildTeacherFallbackAnswer("lesson", "Enséñame riesgo", null, "es");
  assert.match(es, /\$369/);
  assert.match(es, /\$600/);
});

test("coach fallback highlights section guidance, research labels evidence", () => {
  const coach = teacher.buildTeacherFallbackAnswer("coach", "show me the indicators", null, "en");
  assert.match(coach, /COACH/);
  assert.match(coach, /VWAP/);
  assert.equal(teacher.coachSectionFor("muéstrame los agentes"), "agents");
  const research = teacher.buildTeacherFallbackAnswer("research", "is the DOM real depth?", null, "en");
  assert.match(research, /ESTIMATED/);
  assert.match(research, /UNVERIFIABLE/);
  const noCtx = teacher.buildTeacherFallbackAnswer("research", "gamma evidence", null, "es");
  assert.match(noCtx, /NO DISPONIBLE|DELAYED/);
});

test("role classification EN/ES", () => {
  assert.equal(teacher.classifyTeacherRole("research gamma evidence").role, "research");
  assert.equal(teacher.classifyTeacherRole("muéstrame los gráficos").role, "coach");
  assert.equal(teacher.classifyTeacherRole("enséñame las velas").role, "lesson");
  assert.equal(teacher.classifyTeacherRole("coach mode").kind, "role_switch");
});

test("voice profiles: enforcer deeper than teacher, es-MX recognition", () => {
  assert.ok(voice.voiceProfile("enforcer").pitch < voice.voiceProfile("teacher").pitch);
  for (const who of ["teacher", "enforcer"]) {
    assert.equal(voice.voiceProfile(who).recognitionLang.en, "en-US");
    assert.equal(voice.voiceProfile(who).recognitionLang.es, "es-MX");
  }
});

test("voice meta commands EN/ES: repeat slower stop hands-free", () => {
  assert.equal(voice.parseVoiceMetaCommand("repeat"), "repeat");
  assert.equal(voice.parseVoiceMetaCommand("repítelo"), "repeat");
  assert.equal(voice.parseVoiceMetaCommand("slower"), "slower");
  assert.equal(voice.parseVoiceMetaCommand("más despacio"), "slower");
  assert.equal(voice.parseVoiceMetaCommand("stop"), "stop");
  assert.equal(voice.parseVoiceMetaCommand("detener"), "stop");
  assert.equal(voice.parseVoiceMetaCommand("hands free"), "hands_free_on");
  assert.equal(voice.parseVoiceMetaCommand("manos libres"), "hands_free_on");
  assert.equal(voice.parseVoiceMetaCommand("what is VWAP"), null);
  assert.ok(voice.adjustedRate(0.92, 0.85) < 0.92);
  assert.ok(voice.adjustedRate(0.92, 5) <= 1.3);
});

test("components carry character markers and voice loop wiring", () => {
  const dir = path.join(__dirname, "../src/components/dashboard");
  const teacherSrc = fs.readFileSync(path.join(dir, "TeacherIntelligence.js"), "utf8");
  const dockSrc = fs.readFileSync(path.join(dir, "TraderIntelligence.js"), "utf8");
  for (const marker of ["teacher-roles", "teacher-avatar-mouth", "teacher-avatar-press",
                        "teacher-to-enforcer", 'persona: "teacher"', "teacher-followups"]) {
    assert.ok(teacherSrc.includes(marker), marker);
  }
  for (const marker of ["character-duo", "enforcer-avatar-mouth", "enforcer-avatar-press",
                        "teacher-avatar-toggle", "enforcer-followups", "TeacherIntelligence"]) {
    assert.ok(dockSrc.includes(marker), marker);
  }
  // No keys in frontend.
  assert.doesNotMatch(teacherSrc + dockSrc, /sk-[A-Za-z0-9]|API_KEY\s*=/);
});
