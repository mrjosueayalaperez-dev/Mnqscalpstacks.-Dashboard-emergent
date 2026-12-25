const assert = require("assert");
const fs = require("fs");
const path = require("path");
const { DUAL_CHART_SYMBOLS, DUAL_CHART_LAYOUT } =
  require("../src/components/dashboard/dualChartLayout");
const { analyzeVwapBands } = require("../src/components/dashboard/vwapBands");

// 1) MNQ top, ES directly below, simultaneous, no toggle
assert.deepStrictEqual(DUAL_CHART_SYMBOLS, ["MNQ", "ES"]);
assert.strictEqual(DUAL_CHART_LAYOUT.simultaneous, true);
assert.strictEqual(DUAL_CHART_LAYOUT.toggle, false);
assert.strictEqual(DUAL_CHART_LAYOUT.can_place_orders, false);
assert.strictEqual(DUAL_CHART_LAYOUT.execution, "NONE");

// 2) Panel renders both via map, no symbol toggle state
const src = fs.readFileSync(path.join(__dirname,
  "../src/components/dashboard/IntelligenceChartPanel.js"), "utf8");
assert(src.includes("DUAL_CHART_SYMBOLS.map"), "renders both symbols");
assert(!src.includes("setSymbol"), "toggle removed");
assert(src.includes("data-symbol={symbol}"), "each chart labeled");
assert(src.includes("display_series"), "flowing bands kept");
assert(src.includes("m.regime"), "regime/BALANCE per chart");
assert(src.includes("m.zones"), "zones per chart");

// 3) Both symbols get flowing green/yellow display series
const t0 = Date.UTC(2026, 11, 24, 14, 30) / 1000;
for (const [symbol, base, step] of [["MNQ", 28000, 2], ["ES", 7400, 0.5]]) {
  const bars = [];
  for (let i = 0; i < 180; i++) {
    const p = base + i * step;
    bars.push({ time: t0 + i * 60, open: p, high: p + step, low: p - step,
      close: p + step / 2, volume: 100 });
  }
  const r = analyzeVwapBands(bars, symbol);
  assert(r.display_series.length > 100, symbol + " per-candle points");
  const d = r.display_series;
  assert(d[d.length - 1].vwap > d[10].vwap, symbol + " bands flow");
  for (const s of d)
    assert(s.upper2 >= s.upper1 && s.upper1 >= s.vwap &&
      s.vwap >= s.lower1 && s.lower1 >= s.lower2,
      symbol + " green inside yellow");
  assert.strictEqual(r.can_place_orders, false);
}
console.log("dualChartDec25 6/6 pass MNQ top + ES below simultaneous");
