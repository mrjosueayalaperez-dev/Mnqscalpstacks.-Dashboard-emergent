const test = require("node:test");
const assert = require("node:assert");
const { analyzeVwapBands } = require("../src/components/dashboard/vwapBands");

// 2026-12-24 9:30 ET = 14:30 UTC
const T0 = Date.UTC(2026, 11, 24, 14, 30) / 1000;
const bar = (i, close, vol = 100, spread = 1) => ({
  time: T0 + i * 60, open: close, high: close + spread,
  low: close - spread, close, volume: vol });

test("session VWAP hlc3 + 1/2/3sd bands ordered, green inner/yellow outer", () => {
  const bars = Array.from({ length: 60 }, (_, i) =>
    bar(i, 100 + Math.sin(i / 5) * 4));
  const a = analyzeVwapBands(bars, "MNQ");
  assert.equal(a.kind, "VWAP");
  assert.ok(a.bands.lower3 < a.bands.lower2 && a.bands.lower2 < a.bands.lower1);
  assert.ok(a.bands.lower1 < a.bands.vwap && a.bands.vwap < a.bands.upper1);
  assert.ok(a.bands.upper1 < a.bands.upper2 && a.bands.upper2 < a.bands.upper3);
  assert.equal(a.colors.inner, "GREEN_1SD");
  assert.equal(a.can_place_orders, false);
  assert.equal(a.execution, "NONE");
});

test("stretched beyond 2sd = fade-to-VWAP display", () => {
  const bars = Array.from({ length: 60 }, (_, i) => bar(i, 100, 100, 0.5));
  bars.push(bar(60, 130, 10, 0.5));
  const a = analyzeVwapBands(bars, "ES");
  assert.ok(Math.abs(a.z_score) >= 2);
  assert.equal(a.action_display_only, "FADE_TO_VWAP_DISPLAY");
  assert.ok(a.fade_target_display < 105);
});

test("wick beyond 1sd, close back inside = reject at band", () => {
  const bars = Array.from({ length: 60 }, (_, i) =>
    bar(i, 100 + (i % 2 ? 2 : -2), 100, 0.5));
  const probe = analyzeVwapBands(bars, "MNQ");
  bars.push({ time: T0 + 60 * 60, open: probe.bands.vwap,
    high: probe.bands.upper1 + 3, low: probe.bands.vwap - 0.5,
    close: probe.bands.vwap, volume: 50 });
  const a = analyzeVwapBands(bars, "MNQ");
  assert.equal(a.state, "REJECT_AT_BAND");
  assert.match(a.label_es, /RECHAZO/);
});

test("no volume = TWAP fallback labeled; empty = NO_DATA", () => {
  const bars = Array.from({ length: 30 }, (_, i) => bar(i, 50 + i * 0.1, 0));
  assert.equal(analyzeVwapBands(bars).kind, "TWAP_FALLBACK");
  assert.equal(analyzeVwapBands([]).state, "NO_DATA");
  assert.match(analyzeVwapBands(bars).data_label, /DELAYED/);
});
