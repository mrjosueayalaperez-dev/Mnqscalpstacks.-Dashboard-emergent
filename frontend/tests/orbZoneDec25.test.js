const test = require("node:test");
const assert = require("node:assert");
const { analyzeOrb, summarize } =
  require("../src/components/dashboard/orbZone");

// 2026-12-24 is EST (UTC-5): 9:30 ET = 14:30 UTC.
const T0 = Date.UTC(2026, 11, 24, 14, 30) / 1000;
const bar = (min, o, h, l, c) =>
  ({ time: T0 + min * 60, open: o, high: h, low: l, close: c, volume: 10 });
function session() {
  const bars = [];
  // Opening range 9:30-9:45: wick high 101, wick low 99.
  for (let m = 0; m < 15; m++)
    bars.push(bar(m, 100, m === 3 ? 101 : 100.5, m === 7 ? 99 : 99.5, 100));
  // Sideways inside, cross mid down then up (mid-range break).
  bars.push(bar(15, 100, 100.4, 99.6, 99.8));
  bars.push(bar(16, 99.8, 100.6, 99.7, 100.4));
  // Break up close beyond OR high, then retest of OR high.
  bars.push(bar(17, 100.4, 102, 100.3, 101.8));
  bars.push(bar(18, 101.8, 102.2, 100.9, 101.6));
  bars.push(bar(19, 101.6, 103, 101.4, 102.8));
  return bars;
}
test("opening range wick-to-wick, break + retest, observe-only", () => {
  const a = analyzeOrb(session(), "MNQ");
  assert.equal(a.opening_range.high, 101);
  assert.equal(a.opening_range.low, 99);
  assert.equal(a.opening_range.mid, 100);
  assert.equal(a.state, "BREAK_LONG");
  assert.ok(a.events.some((e) => e.kind === "ORB_BREAK_UP"));
  assert.ok(a.events.some((e) => e.kind === "RETEST"));
  assert.ok(a.events.some((e) => e.kind === "MID_RANGE_BREAK"));
  assert.equal(a.can_place_orders, false);
  assert.equal(a.canPlaceOrders, false);
  assert.equal(a.execution, "NONE");
  assert.match(a.data_label, /DELAYED/);
});
test("zones include OR boundaries with support/resistance kinds", () => {
  const a = analyzeOrb(session(), "ES");
  assert.ok(a.zones.some((z) => z.sources.includes("OR_HIGH")));
  assert.ok(a.zones.some((z) => z.sources.includes("OR_LOW")));
  assert.ok(a.zones.every((z) => ["SUPPORT", "RESISTANCE", "AT_PRICE"].includes(z.kind)));
});
test("display plan risk flag uses point value, never executes", () => {
  const mnq = analyzeOrb(session(), "MNQ").plan_display_only;
  assert.equal(mnq.entry_display, 101);
  assert.equal(mnq.stop_display, 99);
  assert.equal(mnq.tp1_display, 103);
  assert.equal(mnq.risk_usd_1_contract, 4); // 2 pts x $2
  assert.equal(mnq.within_369_display, true);
  const es = analyzeOrb(session(), "ES").plan_display_only;
  assert.equal(es.risk_usd_1_contract, 100); // 2 pts x $50
});
test("gap and wide candle flags", () => {
  const bars = session();
  bars.push(bar(20, 106, 110, 105.5, 109)); // gap up + wide
  const a = analyzeOrb(bars, "MNQ");
  assert.ok(a.events.some((e) => e.kind === "GAP_UP"));
  assert.ok(a.events.some((e) => e.kind === "WIDE_CANDLE"));
});
test("no data / no opening range fail honest, EN/ES summary", () => {
  assert.equal(analyzeOrb([], "MNQ").state, "NO_DATA");
  assert.match(summarize(analyzeOrb([], "MNQ"), "es"), /retrasados/);
  assert.match(summarize(analyzeOrb(session(), "MNQ"), "en"), /DISPLAY-ONLY/);
  assert.match(summarize(analyzeOrb(session(), "MNQ"), "es"), /SOLO VISUAL/);
});
test("inside range: no plan invented", () => {
  const bars = session().slice(0, 17);
  const a = analyzeOrb(bars, "MNQ");
  assert.equal(a.state, "INSIDE_RANGE");
  assert.equal(a.plan_display_only, null);
});
