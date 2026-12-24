const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const { formatPrice, freshnessLabel, awaitingBadge } =
  require("../src/components/dashboard/sixChartPrices");

const ES = { symbol: "ES", source: "yahoo:ES=F", stale: true, delay_seconds: 17044,
  last_bar_time: 1798088280, last_close: 7454.75, candles: [{ time: 1798088280, close: 7454.75 }] };
const MNQ = { symbol: "MNQ", source: "supplied:paper-bridge", stale: true, delay_seconds: 61,
  last_bar_time: 1798088280, last_close: 28152, candles: [{ time: 1798088280, close: 28152 }] };

test("prices formatted with scale separators", () => {
  assert.equal(formatPrice(7454.75), "7,454.75");
  assert.equal(formatPrice(28152), "28,152.00");
  assert.equal(formatPrice(null), "—");
});
test("ES labeled native Yahoo ES=F stale, never proxy/live", () => {
  const s = freshnessLabel("ES", ES);
  assert.match(s, /Yahoo ES=F/); assert.match(s, /STALE/);
  assert.match(s, /4\.7h delay/); assert.match(s, /not live CME/);
  assert.doesNotMatch(s, /SPX500/);
});
test("MNQ labeled supplied delayed with ET last bar", () => {
  const s = freshnessLabel("MNQ", MNQ);
  assert.match(s, /supplied tape/); assert.match(s, /ET/);
});
test("no data honest", () => assert.match(freshnessLabel("ES", null), /NO DATA/));
test("awaiting is small badge, trigger only, gone with levels", () => {
  assert.equal(awaitingBadge("ES", "trigger", false), "ES AWAITING · MONITOR ONLY");
  assert.equal(awaitingBadge("MNQ", "trigger", false), "AWAITING SIGNAL");
  assert.equal(awaitingBadge("ES", "indicators", false), null);
  assert.equal(awaitingBadge("ES", "trigger", true), null);
});
test("no overlay covers candles or price scale", () => {
  const dir = path.join(__dirname, "../src/components/dashboard");
  const sig = fs.readFileSync(path.join(dir, "SignalChart.js"), "utf8");
  const grid = fs.readFileSync(path.join(dir, "SixChartGrid.js"), "utf8");
  assert.doesNotMatch(sig, /absolute top-1\.5/);
  assert.doesNotMatch(grid, /absolute bottom-8/);
  assert.match(sig, /data-testid="chart-header"/);
  assert.match(sig, /rightPriceScale: \{ visible: true, minimumWidth: 56/);
  assert.doesNotMatch(sig, /canPlaceOrders|placeOrder/);
});
