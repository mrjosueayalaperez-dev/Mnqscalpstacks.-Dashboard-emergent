/**
 * Advanced intelligence v2 (founder Dec 20, 2026): AI-first routing
 * mirror, distinct Teacher/Enforcer voices EN/ES, honest fallback
 * labels. Run: node --test frontend/tests/advancedV2Dec20.test.js
 * Paper only; no provider calls.
 */
const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {
  routeDecision,
  isOpenQuestion,
  EXACT_FACT_INTENTS,
} = require("../src/components/dashboard/conversationFocus");
const {
  VOICE_PROFILES,
  voiceProfile,
  pickVoice,
  aiRouteLabel,
} = require("../src/components/dashboard/characterVoice");
const read = (p) =>
  fs.readFileSync(
    path.join(__dirname, "..", "src", "components", "dashboard", p),
    "utf8"
  );

describe("AI-first routing mirror (EN/ES)", () => {
  it("open/teach/research/explain/why/compare go AI-first", () => {
    for (const q of [
      "Explain the indicators", "Teach me the EMA cross",
      "What does A9 say?", "Which agents need attention?",
      "Why is RSI stretched?", "Compare VWAP vs EMA21",
      "Research gamma walls", "Explain the DOM",
      "Why is the feed delayed?", "Explain the risk caps",
      "Research the journal", "What is happening?",
      "Explica el DOM", "¿Por qué esperamos?",
      "Compara VWAP con EMA21", "Investiga los muros gamma",
    ]) {
      assert.equal(routeDecision(q, "moment", []), "ai_first", q);
      assert.ok(isOpenQuestion(q) || q.startsWith("What is") || /agents need attention|A9 say/.test(q), q); // v3: agent synthesis AI-first
    }
  });
  it("pure exact facts stay scripted deterministic", () => {
    for (const q of [
      "Is the feed delayed?",
      "What are the risk caps?", "How much did we make today?",
      "Are we flat or in a position?",
      "Where is MNQ price right now?", "Show me the journal",
      "¿Cuáles son los límites de riesgo?",
      "¿Cuánto llevamos hoy?", "Hello",
      "Buy 1 MNQ paper stop 40 target 120",
    ]) {
      assert.equal(routeDecision(q, "moment", []),
        "scripted_exact_fact", q);
    }
    assert.ok(EXACT_FACT_INTENTS.includes("pnl"));
    assert.ok(!EXACT_FACT_INTENTS.includes("indicators"));
  });
  it("follow-ups synthesize with history", () => {
    assert.equal(routeDecision("Why?", "moment",
      [{ q: "x", a: "y" }]), "ai_first");
    assert.equal(routeDecision("Tell me more", "moment", []),
      "ai_first");
  });
});

describe("distinct Teacher vs Enforcer voices", () => {
  it("profiles: Teacher warm 0.94/0.93, Enforcer deeper 0.64/0.92 (v3)", () => {
    assert.equal(VOICE_PROFILES.teacher.pitch, 0.94);
    assert.equal(VOICE_PROFILES.teacher.rate, 0.93);
    assert.equal(VOICE_PROFILES.enforcer.pitch, 0.64);
    assert.equal(VOICE_PROFILES.enforcer.rate, 0.92);
    assert.ok(voiceProfile("teacher").pitch >
      voiceProfile("enforcer").pitch);
  });
  it("different device voices EN when two male voices exist", () => {
    const voices = [
      { name: "Microsoft Zira", lang: "en-US" },
      { name: "Microsoft David", lang: "en-US" },
      { name: "Microsoft Daniel", lang: "en-GB" },
    ];
    const teacher = pickVoice(voices, "en", "teacher");
    const enforcer = pickVoice(voices, "en", "enforcer");
    assert.notEqual(teacher.name, enforcer.name);
    assert.equal(enforcer.name, "Microsoft David");
  });
  it("different device voices ES, male natural preferred", () => {
    const voices = [
      { name: "Microsoft Lucia", lang: "es-MX" },
      { name: "Microsoft Jorge", lang: "es-MX" },
      { name: "Microsoft Raul", lang: "es-MX" },
      { name: "Google español", lang: "es-ES" },
    ];
    const teacher = pickVoice(voices, "es", "teacher");
    const enforcer = pickVoice(voices, "es", "enforcer");
    assert.notEqual(teacher.name, enforcer.name);
    assert.ok(!/lucia/i.test(teacher.name + enforcer.name));
  });
  it("natural/neural male beats plain; one voice still works", () => {
    const voices = [
      { name: "Microsoft Aria Online (Natural)", lang: "en-US" },
      { name: "Microsoft Andrew Online (Natural)", lang: "en-US" },
      { name: "Microsoft Christopher Online (Natural)",
        lang: "en-US" },
    ];
    assert.notEqual(pickVoice(voices, "en", "teacher").name,
      pickVoice(voices, "en", "enforcer").name);
    const one = [{ name: "Microsoft David", lang: "en-US" }];
    assert.equal(pickVoice(one, "en", "teacher").name,
      "Microsoft David");
    assert.equal(pickVoice(one, "en", "enforcer").name,
      "Microsoft David");
    assert.equal(pickVoice([], "en", "teacher"), null);
    // Legacy callers without character keep working.
    assert.equal(pickVoice(one, "en").name, "Microsoft David");
  });
  it("AvatarMouth passes character into pickVoice", () => {
    assert.match(read("AvatarMouth.js"),
      /pickVoice\(voices, lang, character\)/);
  });
});

describe("honest AI fallback labels + component wiring", () => {
  it("budget/queue/unavailable labels EN/ES, empty otherwise", () => {
    assert.match(aiRouteLabel("scripted_fallback_budget_global",
      "en"), /limit/);
    assert.match(aiRouteLabel("scripted_fallback_budget_user",
      "es"), /límite/);
    assert.match(aiRouteLabel("scripted_fallback_queue", "en"),
      /queue/);
    assert.match(aiRouteLabel("scripted_fallback_ai_unavailable",
      "es"), /no disponible/);
    assert.equal(aiRouteLabel("ai_first", "en"), "");
    assert.equal(aiRouteLabel("scripted_exact_fact", "en"), "");
  });
  it("explain-section highlights then AI answers; show stays nav", () => {
    const src = read("TraderIntelligence.js");
    assert.match(src, /isOpenQuestion\(spoken\)/);
    assert.match(src, /aiRouteLabel\(res\.data && res\.data\.route/);
    assert.match(read("TeacherIntelligence.js"),
      /aiRouteLabel\(res\.data\.route/);
  });
});
