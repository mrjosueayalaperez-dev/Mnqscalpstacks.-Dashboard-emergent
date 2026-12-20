/**
 * Any-question intelligence (founder Dec 20, 2026): "only 3
 * choices what's happening/show indicators/research moment,
 * cannot answer other questions, give more intelligence."
 * Pins: broad EN/ES intents, open/unknown questions attempted
 * honestly (never a dead end / fixed choice list), rotating
 * suggestion chips (secondary), Teacher parity, concise direct
 * answers. Paper only.
 * Run: node --test frontend/tests/anyQuestionDec20.test.js
 */
const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const {
  classifyIntent, suggestionChips, ASK_ANYTHING, spokenSummary,
} = require("../src/components/dashboard/conversationFocus");
const {
  buildFallbackAnswer, COPY, cleanForSpeech,
} = require("../src/components/dashboard/traderIntelligenceCopy");
const teacher = require("../src/components/dashboard/teacherRoles");

const payload = {
  agentContext: {
    generated_at: "2026-12-20T16:00:00+00:00",
    agents: [
      { agent_id: "A1", label: { en: "A1 — Director", es: "A1 — Director" },
        status: "ATTENTION", record_count: 3,
        records: [{ summary: { en: "Director brief (paper): mid-range, WAIT.",
                               es: "Resumen del Director (paper): centro, ESPERAR." } }] },
      { agent_id: "A2", label: { en: "A2 — Feed", es: "A2 — Feed" },
        status: "DELAYED", record_count: 1,
        records: [{ observation: { last_bar_time_et: "11:30" },
                    data_source: "supplied", data_label: "DELAYED" }] },
      { agent_id: "A6", label: { en: "A6 — Gamma", es: "A6 — Gamma" },
        status: "NO_DATA", record_count: 1, records: [{ classification: "NO_DATA" }] },
      { agent_id: "A9", label: { en: "A9 — Sentinel", es: "A9 — Centinela" },
        status: "WATCH_ONLY", record_count: 1, records: [] },
    ],
    signed_reports: { status: "UNSIGNED", signed_count: 0 },
  },
  gamma: { status: "NO_DATA" },
  operator: { connection: { status: "PAPER_PAUSED" },
    position: { side: null, qty: 0 }, daily_pnl: 0,
    kill_switch: false, automation_paused: true },
  journal: { journal: { entries: [{ kind: "WAIT" }, { kind: "EXIT" }] } },
};

const CASES = [
  ["Hello", "greeting"], ["Hola", "greeting"],
  ["Good morning Enforcer", "greeting"], ["Buenas tardes", "greeting"],
  ["What can you do?", "help"], ["¿Qué puedes hacer?", "help"],
  ["Who are you?", "help"], ["¿Quién eres?", "help"],
  ["Where is the checklist?", "navigation"],
  ["Explain this section of the dashboard", "navigation"],
  ["¿Dónde está el checklist?", "navigation"],
  ["Walk me through the dashboard", "navigation"],
  ["What is happening?", "happening"], ["¿Qué está pasando?", "happening"],
  ["Where is MNQ price right now?", "market_price"],
  ["¿Dónde está el precio ahora?", "market_price"],
  ["Where is price in the 15m range?", "range_boundary"],
  ["¿Estamos en el centro del rango?", "range_boundary"],
  ["Show me the indicators", "indicators"],
  ["Muéstrame los indicadores", "indicators"],
  ["What about the EMA cross?", "ema_cross"], ["¿Y el cruce EMA?", "ema_cross"],
  ["Explain VWAP", "vwap"], ["¿Qué es VWAP?", "vwap"],
  ["Where is RSI?", "rsi"], ["¿Y el RSI?", "rsi"],
  ["Are the bubbles real BigTrades?", "bubbles_volume"],
  ["¿Las burbujas son volumen real?", "bubbles_volume"],
  ["Explain the DOM", "dom"], ["¿El DOM es profundidad real?", "dom"],
  ["What does gamma say?", "gamma"], ["¿Qué dice gamma?", "gamma"],
  ["What does A9 say?", "agent_single"], ["¿Qué dice A2?", "agent_single"],
  ["Tell me about A6", "agent_single"],
  ["Which agents need attention?", "agents_attention"],
  ["¿Qué agentes necesitan atención?", "agents_attention"],
  ["How are all the agents?", "agents"],
  ["Is the feed delayed or real-time?", "feed"],
  ["¿El feed es en tiempo real?", "feed"],
  ["What is the data source?", "feed"],
  ["What are the risk caps?", "risk"],
  ["¿Cuál es la pérdida diaria máxima?", "risk"],
  ["What does the kill switch do?", "kill_switch"],
  ["Are we flat or in a position?", "position"],
  ["¿Estamos planos o en posición?", "position"],
  ["How much did we make today?", "pnl"], ["¿Cuánto llevamos hoy?", "pnl"],
  ["Show me the journal", "journal"], ["Muéstrame el diario", "journal"],
  ["Any recent rejections?", "rejections"], ["¿Hubo rechazos?", "rejections"],
  ["How did we exit?", "exits"], ["¿Cómo salimos?", "exits"],
  ["What are the Six Gates?", "strategy_a"],
  ["¿Qué son las Seis Puertas?", "strategy_a"],
  ["Explain Strategy B", "strategy_b"], ["Explica la Estrategia B", "strategy_b"],
  ["What happens on a breakout?", "strategy_b"],
  ["¿Y si hay ruptura del límite?", "strategy_b"],
  ["Why are we waiting?", "wait"], ["¿Por qué esperamos?", "wait"],
  ["When is the last entry?", "session_times"],
  ["¿A qué hora cierra la sesión?", "session_times"],
  ["What does Connect Oversight do?", "oversight"],
  ["¿Qué hace Connect Oversight?", "oversight"],
  ["What does External AI do?", "external_ai"],
  ["¿Para qué es ChatGPT aquí?", "external_ai"],
  ["Guide my training practice", "training"],
  ["¿Cómo funciona el simulador?", "training"],
  ["How much is one MNQ tick worth?", "tick_value"],
  ["¿Cuánto vale un tick de MNQ?", "tick_value"],
  ["What is margin?", "margin"], ["¿Qué es el margen?", "margin"],
  ["What is an engulfing candle?", "candles"],
  ["¿Qué es una vela envolvente?", "candles"],
  ["What is a futures contract?", "futures"],
  ["¿Qué es un contrato de futuros?", "futures"],
  ["What is VERIFIED vs ESTIMATED?", "labels"],
  ["Explica las etiquetas de evidencia", "labels"],
  ["Tell me more", "details"], ["Dime más", "details"],
  ["And then?", "details"], ["¿Y luego?", "details"],
  ["Why?", "followup_why"], ["¿Por qué?", "followup_why"],
  ["Search for an MNQ setup", "search_research"],
  ["Busca una configuración MNQ", "search_research"],
  ["Research why MNQ moved today", "search_research"],
  ["Buy 1 MNQ paper stop 40 target 120", "command_card"],
  ["Compra 1 MNQ paper stop 40 objetivo 120", "command_card"],
  ["How do I learn in University?", "university"],
  ["Can we trade real money on Apex?", "live_money"],
  ["Why do birds migrate south?", "unknown"],
  ["¿Cuál es la capital de Francia?", "unknown"],
];

describe("any-question intent recognition EN/ES (60+ cases)", () => {
  for (const [q, intent] of CASES) {
    it(`${q} -> ${intent}`, () => assert.equal(classifyIntent(q), intent));
  }
});

describe("direct concise answers, never a dead end", () => {
  const asks = [
    ["What are the Six Gates?", "en", /Six Gates/],
    ["¿Cuánto vale un tick de MNQ?", "es", /\$0\.50/],
    ["What does A9 say?", "en", /A9 \(risk sentinel/],
    ["What is margin?", "en", /Margin is the deposit/],
    ["¿Qué es el margen?", "es", /margen es el depósito/],
    ["When is the last entry?", "en", /3:15 PM/],
    ["What does the kill switch do?", "en", /kill switch stops/],
    ["Explain VWAP", "en", /VWAP \(red line\)/],
    ["Where is the checklist?", "en", /Checklist is pre-trade/],
    ["Hello", "en", /ask me anything/i],
    ["Hola", "es", /pregúntame lo que sea/i],
  ];
  for (const [q, lang, re] of asks) {
    it(q, () => {
      const a = buildFallbackAnswer("moment", q, payload, lang);
      assert.match(a, re);
      assert.doesNotMatch(a, /only (3|three) choices|solo (3|tres) opciones/i);
      // Spoken form stays concise (2-4 sentences).
      const spoken = cleanForSpeech(a, lang);
      assert.ok(spokenSummary(a, lang).length <= 560, spoken);
    });
  }
  it("open/unknown question gets an honest attempt + clarifying offer", () => {
    for (const [q, lang] of [["Why do birds migrate south?", "en"],
                             ["¿Cuál es la capital de Francia?", "es"]]) {
      const a = buildFallbackAnswer("moment", q, payload, lang);
      assert.match(a, /open question|pregunta.*abierta/i);
      assert.match(a, /UNVERIFIABLE/);
      assert.match(a, /research that deeper|investigo eso/i);
      assert.doesNotMatch(a, /only (3|three) choices/i);
    }
  });
  it("follow-ups stay on topic", () => {
    assert.match(buildFallbackAnswer("moment", "Why?", payload, "en"),
                 /evidence behind my last answer/);
    assert.match(buildFallbackAnswer("moment", "¿Por qué?", payload, "es"),
                 /evidencia detrás/);
  });
});

describe("chips are rotating suggestions, ask-anything copy", () => {
  it("6 chips per role, rotation changes the window", () => {
    for (const lang of ["en", "es"]) {
      for (const role of ["teach", "watch", "command"]) {
        assert.equal(COPY[lang].roleChips[role].length, 6);
      }
      assert.match(COPY[lang].askAnything, /anything|lo que sea/i);
      assert.match(COPY[lang].rolePlaceholders.watch, /anything|lo que sea/i);
    }
    assert.notDeepEqual(suggestionChips("en", "watch", 0),
                        suggestionChips("en", "watch", 3));
    assert.match(suggestionChips("en", "watch", 0, "feed")[0], /A2/);
  });
});

describe("Teacher any-question parity", () => {
  const asks = [
    ["lesson", "What is margin?", "en", /Margin/],
    ["lesson", "¿Qué son las Seis Puertas?", "es", /Seis Puertas/],
    ["coach", "Where is the checklist?", "en", /Checklist/],
    ["lesson", "How much is one MNQ tick worth?", "en", /\$0\.50/],
    ["lesson", "Why do birds migrate?", "en", /open question/],
    ["lesson", "Hola", "es", /pregúntame lo que sea/i],
  ];
  for (const [role, q, lang, re] of asks) {
    it(`${role}: ${q}`, () => {
      const a = teacher.buildTeacherFallbackAnswer(role, q, null, lang);
      assert.match(a, re);
      assert.match(a, /trade_permission=false/);
    });
  }
  it("teacher chips rotate, 6 per role; execution still crosses over", () => {
    for (const lang of ["en", "es"]) {
      for (const role of ["lesson", "coach", "research"]) {
        assert.equal(teacher.TEACHER_COPY[lang].roleChips[role].length, 6);
      }
    }
    assert.match(
      teacher.buildTeacherFallbackAnswer(
        "lesson", "Buy 1 MNQ paper stop 40 target 120", null, "en"),
      /not my job|ENFORCER/);
  });
});

describe("safe learning loop", () => {
  const ll = require("../src/components/dashboard/learningLoop");
  const fakeStore = () => {
    const m = new Map();
    return { getItem: (k) => m.get(k) || null,
             setItem: (k, v) => m.set(k, v) };
  };
  it("learns preferences only, feedback stored, correction remembered", () => {
    const store = fakeStore();
    let prefs = ll.learnFromTurn(ll.defaultPreferences(),
      { question: "I am advanced", intent: "gamma", language: "es" });
    assert.equal(prefs.level, "advanced");
    assert.equal(prefs.language, "es");
    assert.equal(prefs.topics.gamma, 1);
    const row = ll.recordFeedback(
      { persona: "enforcer", role: "watch", intent: "gamma",
        rating: "down", question: "gamma?", correction: "say NO_DATA first" },
      store);
    assert.equal(row.rating, "down");
    assert.equal(ll.loadFeedback(store).length, 1);
    assert.equal(ll.loadPreferences(store).corrections.length, 1);
    assert.match(ll.memorySummary(prefs, "en"), /preferences only/);
    assert.equal(ll.LEARNING_RULES.knowledgeUpdates.includes("pending"), true);
  });
  it("evaluation set passes intent + key fact", () => {
    for (const ev of ll.EVALUATION_SET) {
      assert.equal(classifyIntent(ev.q), ev.intent, ev.q);
      const lang = /[¿áéíóú]/.test(ev.q) ? "es" : "en";
      assert.match(buildFallbackAnswer("moment", ev.q, payload, lang), ev.must, ev.q);
    }
  });
});
