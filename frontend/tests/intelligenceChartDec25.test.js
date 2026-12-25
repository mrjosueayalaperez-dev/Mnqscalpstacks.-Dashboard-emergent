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
test("domain includes plan TP2/stop", () => {
  const bars = session();
  const orb = analyzeOrb(bars, "ES");
  const m = buildChartModel(bars, orb, null, { symbol: "ES" });
  if (m.plan_box) {
    assert.ok(m.price_hi >= m.plan_box.tp2);
    assert.ok(m.price_lo <= m.plan_box.stop);
  }
});
