const test = require("node:test");
const assert = require("node:assert");
const { buildChartModel, classifyRegime } =
  require("../src/components/dashboard/intelligenceChart");
const { analyzeOrb } = require("../src/components/dashboard/orbZone");

// Synthetic session: 2026-12-24 9:30 ET = 14:30 UTC.
const t0 = Date.UTC(2026, 11, 24, 14, 30) / 1000;
function session() {
  const bars = [];
  for (let i = 0; i < 90; i++) {
    // OR 100-110 first 15m, chop across mid, then break up + retest.
    let c;
    if (i < 15) c = 100 + (i % 5) * 2.5;
    else if (i < 45) c = 105 + Math.sin(i / 3) * 4;       // choppy mid crosses
    else if (i < 55) c = 105 + (i - 44) * 0.8;            // push through OR-H
    else if (i < 60) c = 110.5;                           // retest hold
    else c = 110.5 + (i - 59) * 0.3;
    bars.push({ time: t0 + i * 60, open: c, high: c + 1.5, low: c - 1.5,
      close: c + 0.25, volume: 100 });
  }
  return bars;
}
test("model: OR, zones, plan box, markers, observe-only", () => {
  const bars = session();
  const orb = analyzeOrb(bars, "MNQ");
  const mr = { state: "WATCH_STRETCHED_UP", stretch_atr: 2.4,
    balance_mid: 106, vwap: 105.5, vwap_kind: "VWAP",
    zone: { kind: "SUPPLY", low: 112, high: 114 } };
  const m = buildChartModel(bars, orb, mr, { symbol: "MNQ" });
  assert.equal(m.can_place_orders, false);
  assert.equal(m.execution, "NONE");
  assert.ok(m.opening_range && m.opening_range.high > m.opening_range.low);
  assert.ok(m.zones.length >= 3);
  assert.ok(m.price_hi > m.opening_range.high && m.price_lo < m.opening_range.low);
  assert.ok(m.bars.length === 90);
  assert.ok(m.stretch && m.stretch.stretch_atr === 2.4);
  if (m.plan_box) assert.ok(m.plan_box.tp2 > m.plan_box.entry);
});
test("regime: choppy vs trending", () => {
  const chop = Array.from({ length: 30 }, (_, i) => 105 + Math.sin(i) * 4);
  assert.equal(classifyRegime(chop, 105).regime, "CHOPPY");
  const trend = Array.from({ length: 30 }, (_, i) => 100 + i);
  assert.equal(classifyRegime(trend, 105).regime, "TRENDING");
  assert.equal(classifyRegime([], null).regime, "INSUFFICIENT");
});
test("empty/no-orb honest states", () => {
  const m = buildChartModel([], null, null, {});
  assert.equal(m.state, "NO_DATA"); assert.equal(m.bars.length, 0);
  const m2 = buildChartModel(session().slice(0, 5), null, null, {});
  assert.equal(m2.plan_box, null); assert.equal(m2.opening_range, null);
});
test("domain capped; far levels off-chart not compressing", () => {
  const bars = session();
  const orb = analyzeOrb(bars, "ES");
  const m = buildChartModel(bars, orb, null, { symbol: "ES" });
  if (m.plan_box) {
    if (m.plan_box.tp2 > m.price_hi)
      assert.equal(m.plan_box.off_chart.tp2, "ABOVE");
    if (m.plan_box.stop < m.price_lo)
      assert.equal(m.plan_box.off_chart.stop, "BELOW");
  }
});

const { planConflict, layoutLabels } =
  require("../src/components/dashboard/intelligenceChart");
test("defect: BALANCE + BREAK_LONG plan => WAIT, plan suppressed", () => {
  const bars = session();
  const orb = { symbol: "MNQ", state: "BREAK_LONG",
    opening_range: { high: 110, low: 100, mid: 105 },
    zones: [], trendlines: [], events: [],
    plan_display_only: { direction: "LONG", entry_display: 28342.25,
      stop_display: 28185.25, tp1_display: 28499.25,
      tp2_display: 28656.25, risk_usd_1_contract: 314,
      within_369_display: true } };
  // Force BALANCE-ish closes: session() regime may vary; unit-test gate
  // directly plus model with choppy closes.
  assert.ok(planConflict({ regime: "BALANCE", label_es: "EQUILIBRIO" },
    orb.plan_display_only));
  assert.ok(planConflict({ regime: "CHOPPY", label_es: "LATERAL" },
    orb.plan_display_only));
  assert.equal(planConflict({ regime: "TRENDING", direction: "LONG" },
    orb.plan_display_only), null);
  const m = buildChartModel(bars, orb, null, { symbol: "MNQ" });
  if (m.regime.regime === "BALANCE" || m.regime.regime === "CHOPPY") {
    assert.equal(m.decision, "WAIT");
    assert.equal(m.plan_box, null);
    assert.ok(m.conflict.label_en.includes("WAIT"));
    assert.ok(m.conflict.label_es.includes("ESPERAR"));
  }
});
test("defect: far TP2 does not compress domain; off-chart flagged", () => {
  const bars = [];
  for (let i = 0; i < 120; i++) {
    const c = 28260 + i * 0.5; // steady trend up, TRENDING LONG
    bars.push({ time: t0 + i * 60, open: c, high: c + 1, low: c - 1,
      close: c + 0.25, volume: 100 });
  }
  const orb = { symbol: "MNQ", state: "BREAK_LONG",
    opening_range: { high: 28280, low: 28260, mid: 28270 },
    zones: [], trendlines: [], events: [],
    plan_display_only: { direction: "LONG", entry_display: 28342.25,
      stop_display: 28185.25, tp1_display: 28499.25,
      tp2_display: 28656.25, risk_usd_1_contract: 314,
      within_369_display: true } };
  const m = buildChartModel(bars, orb, null, { symbol: "MNQ" });
  assert.ok(m.plan_box, "trending long plan shown");
  assert.ok(m.price_hi < 28656.25, "TP2 outside capped domain");
  assert.equal(m.plan_box.off_chart.tp2, "ABOVE");
  // Candle range occupies most of domain (not compressed to a sliver)
  const candleHi = Math.max(...bars.map((b) => b.high));
  const candleLo = Math.min(...bars.map((b) => b.low));
  assert.ok((candleHi - candleLo) / (m.price_hi - m.price_lo) > 0.4);
});
test("defect: right-axis labels de-collided with min gap", () => {
  const items = [28342.25, 28313.8, 28263.75, 28185.25]
    .map((p, i) => ({ y: 300 + i * 3, text: String(p) }));
  const out = layoutLabels(items, 38, 408, 14);
  for (let i = 1; i < out.length; i++)
    assert.ok(out[i].label_y - out[i - 1].label_y >= 14);
  assert.ok(out.every((i) => i.label_y >= 38 && i.label_y <= 408));
});
