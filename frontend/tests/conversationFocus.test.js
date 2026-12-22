/**
 * Conversation focus (founder Dec 20, 2026): "Enforcer works but
 * the answer is off track / too much — dumping research, journal,
 * gamma, records."
 * Pins: exact question/intent first (incl. search/research topic),
 * direct answer first, concise spoken summary (~2-4 sentences),
 * details only on request, one follow-up offer, no journal/gamma/
 * record dump unless asked — Teacher + Enforcer, EN/ES. Navigation
 * (show indicators), confirm-paper, labels, lip-sync/hands-free
 * wiring preserved. Paper only.
 * Run: node --test frontend/tests/conversationFocus.test.js
 */
const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {
  classifyIntent,
  wantsDetails,
  spokenSummary,
  splitSentences,
} = require("../src/components/dashboard/conversationFocus");
const {
  buildFallbackAnswer,
  cleanForSpeech,
} = require("../src/components/dashboard/traderIntelligenceCopy");
const {
  parseNavigationIntent,
  sectionAnswer,
  SECTION_ANSWERS,
} = require("../src/components/dashboard/enforcerVoiceControl");
const {
  parseEnforcerCommand,
  parseConfirmation,
} = require("../src/components/dashboard/enforcerCommand");
const teacher = require("../src/components/dashboard/teacherRoles");

const payload = {
  agentContext: {
    generated_at: "2026-12-20T13:00:00+00:00",
    agents: [
      { agent_id: "A1", label: { en: "A1 — Director", es: "A1 — Director" },
        status: "ATTENTION", record_count: 3,
        records: [{ summary: {
          en: "Director brief (paper): mid-range, WAIT. Extra detail here.",
          es: "Resumen del Director (paper): centro del rango, ESPERAR. Detalle extra." } }] },
      { agent_id: "A6", label: { en: "A6 — Gamma", es: "A6 — Gamma" },
        status: "NO_DATA", record_count: 1, records: [{ classification: "NO_DATA" }] },
      { agent_id: "A7", label: { en: "A7 — Cross", es: "A7 — Entre" },
        status: "UNVERIFIABLE", record_count: 1, records: [] },
    ],
    signed_reports: { status: "UNSIGNED", signed_count: 0 },
  },
  gamma: { status: "NO_DATA" },
  operator: { connection: { status: "PAPER_PAUSED" },
    position: { side: null, qty: 0 }, daily_pnl: 0,
    kill_switch: false, automation_paused: true },
  journal: { journal: { entries: [{ kind: "WAIT" }, { kind: "EXIT" }] } },
};

const bodyOf = (answer) =>
  answer.replace(/^\[.*?\]\n/, "").split(/\n\s*(Sources:|Fuentes:)/)[0].trim();
const spokenSentences = (answer, lang) =>
  splitSentences(cleanForSpeech(answer, lang)).length;

describe("intent recognition EN/ES (exact question first)", () => {
  const cases = [
    ["What about the EMA cross?", "ema_cross"],
    ["¿Y el cruce EMA?", "ema_cross"],
    ["Show me the indicators", "indicators"],
    ["Muéstrame los indicadores", "indicators"],
    ["Which agents need attention?", "agents_attention"],
    ["¿Qué agentes necesitan atención?", "agents_attention"],
    ["Search for an MNQ setup", "search_research"],
    ["Research this MNQ moment", "search_research"],
    ["Busca una configuración MNQ", "search_research"],
    ["Investiga este momento MNQ", "search_research"],
    ["Buy 1 MNQ paper stop 40 target 120", "command_card"],
    ["Sell 1 MNQ paper stop 40 target 120", "command_card"],
    ["Compra 1 MNQ paper stop 40 objetivo 120", "command_card"],
    ["Vende 1 MNQ paper stop 40 objetivo 120", "command_card"],
    ["Show me the journal", "journal"],
    ["Muéstrame el diario", "journal"],
    ["Review my last paper trade", "journal"],
    ["What does gamma say?", "gamma"],
    ["¿Qué dice gamma?", "gamma"],
    ["Tell me more", "details"],
    ["Dime más", "details"],
    // Substring traps: university/oversight are not RSI.
    ["How do I learn in University?", "university"],
    ["Connect Oversight?", "oversight"],
  ];
  for (const [q, intent] of cases) {
    it(`${q} -> ${intent}`, () => assert.equal(classifyIntent(q), intent));
  }
  it("details only when requested", () => {
    assert.equal(wantsDetails("EMA cross?"), false);
    assert.equal(wantsDetails("EMA cross in detail?"), true);
    assert.equal(wantsDetails("¿cruce EMA con detalle?"), true);
  });
});

describe("direct concise answers, no dump unless asked", () => {
  const asks = [
    ["moment", "What about the EMA cross?", "en", /EMA cross/],
    ["moment", "¿Y el cruce EMA?", "es", /cruce EMA/],
    ["watch", "Which agents need attention?", "en", /Real attention this cycle/],
    ["watch", "¿Qué agentes necesitan atención?", "es", /Atención real este ciclo/],
    ["research", "Search for an MNQ setup", "en", /evidence, not a directional call/],
    ["research", "Busca una configuración MNQ", "es", /evidencia, no llamada direccional/],
    ["command", "Buy 1 MNQ paper stop 40 target 120", "en", /confirm paper/],
    ["command", "Compra 1 MNQ paper stop 40 objetivo 120", "es", /confirmo paper/],
  ];
  for (const [mode, q, lang, direct] of asks) {
    it(`${q} (${lang})`, () => {
      const a = buildFallbackAnswer(mode, q, payload, lang);
      const body = bodyOf(a);
      // Direct answer first line, on topic.
      assert.match(body.split("\n")[0], direct);
      // No journal / gamma / record dump — none was asked.
      assert.doesNotMatch(body, /Paper journal|Diario paper/);
      assert.doesNotMatch(body, /Gamma \(A6/);
      assert.doesNotMatch(body, /\(\d+ records\)|\(\d+ registros\)/);
      // Concise spoken summary + one follow-up offer.
      assert.ok(spokenSentences(a, lang) <= 4, cleanForSpeech(a, lang));
      assert.match(body, /\?/);
      // Labels preserved.
      assert.match(a, /SCRIPTED\/CONTEXT/);
      assert.match(a, lang === "es" ? /Fuentes:/ : /Sources:/);
    });
  }

  it("journal only when asked — then it answers the journal", () => {
    const a = buildFallbackAnswer("moment", "Show me the journal", payload, "en");
    assert.match(bodyOf(a), /Paper journal, latest entries: WAIT, EXIT/);
    const es = buildFallbackAnswer("moment", "Muéstrame el diario", payload, "es");
    assert.match(bodyOf(es), /Diario paper/);
  });

  it("gamma only when asked", () => {
    const a = buildFallbackAnswer("moment", "What does gamma say?", payload, "en");
    assert.match(bodyOf(a), /Gamma \(A6/);
    assert.doesNotMatch(bodyOf(a), /Paper journal/);
  });

  it("full detail only on request", () => {
    const a = buildFallbackAnswer("moment", "Tell me more", payload, "en");
    assert.match(bodyOf(a), /records\)/);
    assert.match(bodyOf(a), /Gamma \(A6/);
    assert.match(bodyOf(a), /Paper journal/);
    const es = buildFallbackAnswer("moment", "Dime más", payload, "es");
    assert.match(bodyOf(es), /registros\)/);
  });

  it("specific question wins over the selected mode/tab", () => {
    // Founder case: research tab selected, EMA question asked —
    // answer the EMA, do not dump research/journal/gamma.
    const a = buildFallbackAnswer("research", "What about the EMA cross?", payload, "en", "watch");
    assert.match(bodyOf(a).split("\n")[0], /EMA cross/);
    assert.doesNotMatch(bodyOf(a), /Research read|Paper journal|Gamma \(A6/);
  });

  it("spoken summary caps a long display answer at 4 sentences", () => {
    const tour = buildFallbackAnswer("tour", "", payload, "en");
    assert.ok(splitSentences(spokenSummary(tour, "en")).length <= 4);
    assert.doesNotMatch(spokenSummary(tour, "en"), /Sources:|SCRIPTED/);
  });

  it("bare live buy still refused; paper card needs confirmation", () => {
    const refused = buildFallbackAnswer("moment", "buy 1 MNQ now", payload, "en");
    assert.match(refused, /no live execution authority/);
    assert.ok(parseEnforcerCommand("Buy 1 MNQ paper stop 40 target 120"));
    assert.equal(parseConfirmation("confirm paper"), "confirm");
    assert.equal(parseConfirmation("confirmo paper"), "confirm");
  });
});

describe("navigation show-me preserved, answers concise", () => {
  it("show indicators EN/ES still navigates", () => {
    assert.equal(parseNavigationIntent("show me the indicators").section, "indicators");
    assert.equal(parseNavigationIntent("muéstrame los indicadores").section, "indicators");
  });
  it("every section answer is 2-3 sentences EN/ES", () => {
    for (const lang of ["en", "es"]) {
      for (const section of Object.keys(SECTION_ANSWERS[lang])) {
        const text = sectionAnswer(section, lang, true);
        assert.ok(splitSentences(text).length <= 3, `${lang}/${section}: ${text}`);
      }
    }
    assert.match(sectionAnswer("indicators", "en", true), /EMA8 crossing EMA21/);
    assert.match(sectionAnswer("indicators", "es", true), /cruce EMA8\/EMA21/);
  });
});

describe("Teacher concise, details on request", () => {
  it("lesson direct first, example/check only in detail", () => {
    const a = teacher.buildTeacherFallbackAnswer("lesson", "Teach me VWAP and EMA21", null, "en");
    assert.match(a, /Concept: red VWAP/);
    assert.doesNotMatch(a, /Check yourself/);
    assert.ok(spokenSentences(a, "en") <= 4, cleanForSpeech(a, "en"));
    const d = teacher.buildTeacherFallbackAnswer("lesson", "Teach me VWAP and EMA21 in detail", null, "en");
    assert.match(d, /Check yourself/);
  });
  it("research answers its topic, no agent dump", () => {
    const a = teacher.buildTeacherFallbackAnswer("research", "Research gamma evidence", null, "en");
    assert.match(a, /Gamma evidence/);
    assert.doesNotMatch(a, /Agent context as_of/);
    const es = teacher.buildTeacherFallbackAnswer("research", "Investiga la evidencia de gamma", null, "es");
    assert.match(es, /Evidencia de gamma/);
  });
  it("teacher never buys/sells", () => {
    const a = teacher.buildTeacherFallbackAnswer("lesson", "Buy 1 MNQ paper stop 40 target 120", null, "en");
    assert.match(a, /ENFORCER/);
    assert.match(a, /trade_permission=false/);
  });
});

describe("lip-sync / hands-free wiring preserved", () => {
  const read = (p) => fs.readFileSync(
    path.join(__dirname, "..", "src", "components", "dashboard", p), "utf8");
  it("both characters speak the concise summary, no chip append", () => {
    for (const f of ["TraderIntelligence.js", "TeacherIntelligence.js"]) {
      const src = read(f);
      assert.match(src, /cleanForSpeech\(text, lang\)/, f);
      assert.doesNotMatch(src, /followUpSpoken/, f);
      assert.match(src, /speakCharacter/, f); // lip-sync engine
      assert.match(src, /shouldRelisten/, f); // hands-free loop
    }
  });
});
