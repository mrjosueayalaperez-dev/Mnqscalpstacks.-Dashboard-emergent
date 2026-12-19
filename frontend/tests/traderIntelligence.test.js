/**
 * Trader Intelligence + chart-match pure-logic tests (Dec 19, 2026).
 * Run: node --test frontend/tests/traderIntelligence.test.js
 *
 * Pins: SCRIPTED/CONTEXT labeling, grounding in supplied payloads
 * only (missing gamma stated, never invented), EN/ES parity, founder
 * chart colors (red VWAP / white EMA21 / orange price), ESTIMATED
 * bubbles from bar volume, honest feed labels.
 */
const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const {
  COPY,
  MODES,
  WALKTHROUGH,
  WALK_TARGETS,
  WALK_CHIPS,
  stepLiveLine,
  parseWalkCommand,
  buildFallbackAnswer,
  cleanForSpeech,
  isExecutionRequest,
  liveNowLine,
} = require("../src/components/dashboard/traderIntelligenceCopy");
const {
  CHART_MATCH_COLORS,
  BUBBLE_LABEL,
  INDICATOR_DEFS,
  DEFAULT_INDICATORS,
  normalizeIndicators,
  estimatedBubbles,
  chartFeedLabel,
} = require("../src/components/dashboard/chartMatch");
const fs = require("node:fs");
const path = require("node:path");

const payload = {
  agentContext: {
    generated_at: "2026-12-19T15:00:00+00:00",
    agents: [
      {
        agent_id: "A1",
        label: { en: "A1 — Director", es: "A1 — Director" },
        status: "ATTENTION",
        record_count: 1,
        records: [
          {
            summary: {
              en: "Director brief (paper): 6 OK, 2 attention.",
              es: "Resumen del Director (paper): 6 OK, 2 atención.",
            },
          },
        ],
      },
      {
        agent_id: "A6",
        label: { en: "A6 — Gamma", es: "A6 — Gamma" },
        status: "NO_DATA",
        record_count: 1,
        records: [{ classification: "NO_DATA" }],
      },
      {
        agent_id: "A7",
        label: { en: "A7 — Cross", es: "A7 — Entre" },
        status: "UNVERIFIABLE",
        record_count: 1,
        records: [],
      },
    ],
    signed_reports: { status: "UNSIGNED", signed_count: 0 },
  },
  gamma: { status: "NO_DATA" },
  operator: {
    connection: { status: "PAPER_PAUSED" },
    position: { side: null, qty: 0 },
    daily_pnl: 89.5,
    kill_switch: false,
    automation_paused: true,
  },
  journal: { journal: { entries: [{ kind: "WAIT" }, { kind: "EXIT" }] } },
};

describe("trader intelligence fallback", () => {
  it("summary is labeled SCRIPTED/CONTEXT and grounded", () => {
    const out = buildFallbackAnswer("summary", "", payload, "en");
    assert.match(out, /^\[SCRIPTED\/CONTEXT · summary/);
    assert.match(out, /Director brief \(paper\)/);
    assert.match(out, /NO_DATA/); // gamma absence stated
    assert.match(out, /89\.5/); // supplied operator P&L only
    assert.match(out, /not financial advice/);
  });

  it("ES parity: research + tour", () => {
    const research = buildFallbackAnswer("research", "", payload, "es");
    assert.match(research, /evidencia, no llamada direccional/);
    assert.match(research, /A7=UNVERIFIABLE/);
    const tour = buildFallbackAnswer("tour", "", payload, "es");
    assert.match(tour, /VWAP rojo/);
    assert.match(tour, /ESTIMADAS/);
    assert.match(tour, /Apex solo manual/);
  });

  it("moment keyword grounding + real-money gates", () => {
    assert.match(
      buildFallbackAnswer("moment", "gamma flip?", payload, "en"),
      /NO_DATA/
    );
    assert.match(
      buildFallbackAnswer("moment", "real money on Apex?", payload, "en"),
      /separate written gates/
    );
    assert.match(
      buildFallbackAnswer("moment", "weather?", payload, "en"),
      /Ask about agents/
    );
  });

  it("missing backend context invents nothing", () => {
    const out = buildFallbackAnswer(
      "summary",
      "",
      { agentContext: null, gamma: null, operator: null, journal: null },
      "en"
    );
    assert.match(out, /nothing invented/);
    assert.doesNotMatch(out, /Director brief \(paper\)/);
  });

  it("amendments: execution refused, sources/labels, teacher scope", () => {
    assert.equal(isExecutionRequest("place an order to buy 1 MNQ"), true);
    assert.equal(isExecutionRequest("coloca una orden"), true);
    assert.equal(isExecutionRequest("why WAIT?"), false);
    const refused = buildFallbackAnswer("moment", "buy 1 MNQ now", payload, "en");
    assert.match(refused, /read-only/);
    assert.match(refused, /no write tools/);
    const summary = buildFallbackAnswer("summary", "", payload, "en");
    assert.match(summary, /Sources: agent-context A1\u2013A9 as_of=2026-12-19/);
    assert.match(summary, /gamma A6 as_of=NO_DATA/);
    assert.match(summary, /DELAYED feed/);
    assert.match(summary, /ESTIMATED DOM\/footprint\/bubbles/);
    assert.match(summary, /UNVERIFIABLE\/NO_DATA/);
    assert.match(COPY.en.teacherNote, /education-only/);
    assert.match(COPY.es.teacherNote, /solo educaci\u00f3n/);
    const down = buildFallbackAnswer("summary", "",
      { agentContext: null, gamma: null, operator: null, journal: null }, "en");
    assert.match(down, /as_of=UNAVAILABLE/);
    assert.match(down, /nothing invented/);
  });

  it("copy parity: same keys EN/ES, four modes", () => {
    assert.deepEqual(Object.keys(COPY.en).sort(), Object.keys(COPY.es).sort());
    assert.deepEqual(MODES, ["summary", "research", "tour", "moment"]);
    assert.deepEqual(
      Object.keys(COPY.en.modes).sort(),
      Object.keys(COPY.es.modes).sort()
    );
  });
});

describe("chart match", () => {
  it("founder colors: red VWAP, white EMA21, orange price", () => {
    assert.equal(CHART_MATCH_COLORS.vwap, "#FF3B30");
    assert.equal(CHART_MATCH_COLORS.ema21, "#FFFFFF");
    assert.equal(CHART_MATCH_COLORS.price, "#FF9500");
    assert.match(BUBBLE_LABEL.en, /ESTIMATED/);
    assert.match(BUBBLE_LABEL.en, /not BigTrades/);
  });

  it("bubbles only on volume bursts, labeled EST", () => {
    const candles = Array.from({ length: 20 }, (_, i) => ({
      time: 1000 + i * 60,
      open: 100,
      high: 101,
      low: 99,
      close: i % 2 ? 99.5 : 100.5,
      volume: 100,
    }));
    candles[10].volume = 350; // burst
    const bubbles = estimatedBubbles(candles);
    assert.equal(bubbles.length, 1);
    assert.equal(bubbles[0].text, "EST");
    assert.equal(bubbles[0].estimated, true);
    assert.equal(bubbles[0].time, candles[10].time);
    assert.deepEqual(estimatedBubbles([]), []);
    assert.deepEqual(estimatedBubbles(candles.slice(0, 3)), []);
  });

  it("honest feed labels, never live", () => {
    assert.equal(chartFeedLabel(null), "NO DATA");
    assert.match(
      chartFeedLabel({ candles: [1], source: "yahoo:NQ=F", stale: false }),
      /^DELAYED · yahoo:NQ=F · not live$/
    );
    assert.match(
      chartFeedLabel({ candles: [1], source: "yahoo:NQ=F", stale: true }),
      /^STALE/
    );
  });
});

describe("indicator panel + THE ENFORCER rename (Dec 19 evening)", () => {
  it("founder indicator list: VWAP/EMA21/PRICE/EST BUBBLES/VOLUME on, RSI locked off", () => {
    assert.deepEqual(
      INDICATOR_DEFS.map((d) => d.key),
      ["vwap", "ema21", "price", "bubbles", "volume", "rsi"]
    );
    assert.deepEqual(DEFAULT_INDICATORS, {
      vwap: true, ema21: true, price: true, bubbles: true, volume: true, rsi: false,
    });
    // RSI can never be switched on via saved state; toggles persist otherwise
    assert.equal(normalizeIndicators({ rsi: true, vwap: false }).rsi, false);
    assert.equal(normalizeIndicators({ rsi: true, vwap: false }).vwap, false);
    assert.equal(normalizeIndicators(null).ema21, true);
    assert.equal(normalizeIndicators("junk").bubbles, true);
  });

  it("TV embed studies follow toggles, red VWAP + white EMA21, no RSI study", () => {
    const src = fs.readFileSync(
      path.join(__dirname, "../src/lib/tvEmbedUrl.js"), "utf8");
    assert.match(src, /"vwap\.vwap\.color": "#FF3B30"/);
    assert.match(src, /moving average exponential\.plot\.color": "#FFFFFF"/);
    assert.match(src, /ind\.vwap !== false/);
    assert.match(src, /ind\.ema21 !== false/);
    assert.doesNotMatch(src, /RSI@tv-basicstudies/);
    const term = fs.readFileSync(
      path.join(__dirname, "../src/components/LiveTerminalChart.js"), "utf8");
    assert.match(term, /data-testid="indicator-panel"/);
    assert.match(term, /indicator-toggle-\$\{d\.key\}/);
    // founder layout order: 1m entry on top, 15m range at bottom
    assert.ok(term.indexOf('"1m · ENTRY"') < term.indexOf('"15m · RANGE"'));
  });

  it("phone default: native SIGNAL view, all indicators ON, volume drawn", () => {
    const term = fs.readFileSync(
      path.join(__dirname, "../src/components/LiveTerminalChart.js"), "utf8");
    // default view draws every founder indicator; fresh keys beat stale state
    assert.match(term, /terminal_tf_v2"\) \|\| "signal"/);
    assert.match(term, /mnq_indicators_v2/);
    assert.doesNotMatch(term, /mnq_indicators_v1/);
    const sig = fs.readFileSync(
      path.join(__dirname, "../src/components/dashboard/SignalChart.js"), "utf8");
    assert.match(sig, /HistogramSeries/);
    assert.match(sig, /indicators\?\.volume !== false/);
    const dash = fs.readFileSync(
      path.join(__dirname, "../src/pages/Dashboard.js"), "utf8");
    assert.match(dash, /order-\[-1\] md:order-none/);
  });

  it("renamed THE ENFORCER / EL EJECUTOR, still read-only no execution authority", () => {
    assert.equal(COPY.en.traderSlot, "THE ENFORCER");
    assert.equal(COPY.en.title, "THE ENFORCER");
    assert.equal(COPY.es.traderSlot, "EL EJECUTOR");
    assert.equal(COPY.es.title, "EL EJECUTOR");
    const refused = buildFallbackAnswer("moment", "buy 1 MNQ now", payload, "en");
    assert.match(refused, /THE ENFORCER is read-only/);
    assert.match(refused, /no execution authority/);
    const refusedEs = buildFallbackAnswer("moment", "compra 1 MNQ", payload, "es");
    assert.match(refusedEs, /EL EJECUTOR es solo lectura/);
  });
});


describe("enforcer walkthrough (founder Dec 19)", () => {
  it("7 steps EN/ES parity, live-first, honest labels", () => {
    assert.equal(WALKTHROUGH.en.length, 7);
    assert.equal(WALKTHROUGH.es.length, 7);
    assert.match(WALKTHROUGH.en[1].body, /1m ENTRY on top/);
    assert.match(WALKTHROUGH.en[1].body, /ESTIMATED/);
    assert.match(WALKTHROUGH.en[2].body, /DISPLAY-ONLY/);
    assert.match(WALKTHROUGH.en[4].body, /Connect Oversight/);
    assert.match(WALKTHROUGH.es[4].body, /Connect Oversight/);
    assert.match(WALKTHROUGH.en[5].body, /\$369/);
    assert.match(WALKTHROUGH.es[6].body, /EL EJECUTOR/);
  });

  it("tour fallback leads with live context, invents nothing", () => {
    const out = buildFallbackAnswer("tour", "", payload, "en");
    assert.match(out, /what is happening now/);
    assert.match(out, /Director brief \(paper\)/);
    assert.match(out, /89\.5/);
    assert.match(liveNowLine(payload, "es"), /Feed \(A2\)/);
  });

  it("moment answers walk/dom/oversight/risk/feed/help", () => {
    assert.match(buildFallbackAnswer("moment", "what is happening?", payload, "en"), /Director brief/);
    assert.match(buildFallbackAnswer("moment", "explain the DOM", payload, "en"), /not true depth/);
    assert.match(buildFallbackAnswer("moment", "Connect Oversight?", payload, "en"), /no trading authority/);
    assert.match(buildFallbackAnswer("moment", "risk limit 369?", payload, "en"), /\$600 daily/);
    assert.match(buildFallbackAnswer("moment", "¿qué está pasando?", payload, "es"), /Resumen del Director/);
    assert.match(buildFallbackAnswer("moment", "who are you?", payload, "en"), /THE ENFORCER/);
  });

  it("speech cleaner strips labels/sources/disclaimer", () => {
    const spoken = cleanForSpeech(buildFallbackAnswer("summary", "", payload, "en"));
    assert.doesNotMatch(spoken, /SCRIPTED\/CONTEXT/);
    assert.doesNotMatch(spoken, /Sources:/);
    assert.doesNotMatch(spoken, /not financial advice/);
    assert.match(spoken, /Director brief/);
  });

  it("component wires walkthrough/history/voice honesty", () => {
    const src = fs.readFileSync(
      path.join(__dirname, "../src/components/dashboard/TraderIntelligence.js"), "utf8");
    assert.match(src, /enforcer-walkthrough/);
    assert.match(src, /enforcer-walk-next/);
    assert.match(src, /enforcer-auto-speak/);
    assert.match(src, /voiceUnsupported/);
    assert.match(src, /history: history\.slice\(-6\)/);
    assert.doesNotMatch(src, /arm|flatten|placeOrder/i);
  });
});


describe("enforcer walkthrough v2 (founder Dec 19, new version)", () => {
  it("every step targets a real dashboard section with fallbacks", () => {
    assert.equal(WALK_TARGETS.length, 7);
    assert.deepEqual(WALK_TARGETS[1], ["indicator-panel", "live-terminal-chart"]);
    assert.ok(WALK_TARGETS[2].includes("dom-panel"));
    assert.deepEqual(WALK_TARGETS[3], ["agent-context-panel"]);
    assert.deepEqual(WALK_TARGETS[4], ["connect-oversight"]);
    assert.ok(WALK_TARGETS[5].includes("student-training-panel"));
    assert.ok(WALK_TARGETS.every((t) => t.length >= 1));
  });

  it("per-step live lines grounded, EN/ES, invent nothing", () => {
    assert.match(stepLiveLine(payload, "en", 0), /Director brief/);
    assert.match(stepLiveLine(payload, "en", 2), /ESTIMATED/);
    assert.match(stepLiveLine(payload, "es", 2), /ESTIMADO/);
    assert.match(stepLiveLine(payload, "en", 3), /A1 — Director: ATTENTION/);
    assert.match(stepLiveLine(payload, "en", 5), /89\.5/);
    const down = { agentContext: null, gamma: null, operator: null, journal: null };
    assert.match(stepLiveLine(down, "en", 3), /unavailable/);
    assert.doesNotMatch(stepLiveLine(down, "en", 0), /Director brief \(paper\)/);
  });

  it("voice commands next/back/repeat/stop EN/ES, questions pass through", () => {
    assert.equal(parseWalkCommand("next"), "next");
    assert.equal(parseWalkCommand("Siguiente."), "next");
    assert.equal(parseWalkCommand("atrás"), "back");
    assert.equal(parseWalkCommand("repeat"), "repeat");
    assert.equal(parseWalkCommand("otra vez"), "repeat");
    assert.equal(parseWalkCommand("stop"), "stop");
    assert.equal(parseWalkCommand("detener"), "stop");
    assert.equal(parseWalkCommand("what is happening?"), null);
    assert.equal(parseWalkCommand(""), null);
  });

  it("chips EN/ES parity and chip questions answer grounded", () => {
    assert.equal(WALK_CHIPS.en.length, 7);
    assert.equal(WALK_CHIPS.es.length, 7);
    assert.ok(WALK_CHIPS.en.every((c) => c.length === 2));
    assert.match(buildFallbackAnswer("moment", "Are the bubbles real?", payload, "en"), /not BigTrades/);
    assert.match(buildFallbackAnswer("moment", "What is DISPLAY-ONLY?", payload, "en"), /not journal trades/);
    assert.match(buildFallbackAnswer("moment", "How do I learn in University?", payload, "en"), /TEACHER slot/);
    assert.match(buildFallbackAnswer("moment", "¿Cómo aprendo en University?", payload, "es"), /TEACHER/);
  });

  it("component highlights/scrolls, dots/chips/exit, still read-only", () => {
    const src = fs.readFileSync(
      path.join(__dirname, "../src/components/dashboard/TraderIntelligence.js"), "utf8");
    assert.match(src, /WALK_TARGETS\[walkStep\]/);
    assert.match(src, /scrollIntoView/);
    assert.match(src, /enforcer-walk-dots/);
    assert.match(src, /enforcer-walk-chip/);
    assert.match(src, /enforcer-walk-exit/);
    assert.match(src, /enforcer-walk-voice-hint/);
    assert.match(src, /parseWalkCommand\(text\)/);
    assert.match(src, /prefers-reduced-motion/);
    assert.doesNotMatch(src, /arm|flatten|placeOrder/i);
  });
});
