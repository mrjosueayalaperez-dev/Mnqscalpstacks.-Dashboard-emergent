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
  buildFallbackAnswer,
  isExecutionRequest,
} = require("../src/components/dashboard/traderIntelligenceCopy");
const {
  CHART_MATCH_COLORS,
  BUBBLE_LABEL,
  estimatedBubbles,
  chartFeedLabel,
} = require("../src/components/dashboard/chartMatch");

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
