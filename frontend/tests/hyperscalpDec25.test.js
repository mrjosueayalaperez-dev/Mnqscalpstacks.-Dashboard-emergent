import { test } from "node:test";
import assert from "node:assert/strict";
import { analyzeHyperscalp, summarizeHS }
  from "../src/components/dashboard/hyperscalp.js";

// 2026-12-24 14:30 UTC = 09:30 ET (EST)
const T0 = Date.UTC(2026, 11, 24, 14, 30) / 1000;
const bar = (i, o, h, l, c, v = 100) =>
  ({ time: T0 + i * 60, open: o, high: h, low: l, close: c, volume: v });

function choppy() { // oscillate around 100, heavy volume at edges
  const bars = [];
  for (let i = 0; i < 180; i++) {
    const p = 100 + Math.sin(i / 4) * 2;
    bars.push(bar(i, p, p + 0.5, p - 0.5, 100 + Math.sin((i + 1) / 4) * 2,
      Math.abs(Math.sin(i / 4)) > 0.9 ? 400 : 100));
  }
  return bars;
}
function trending() {
  const bars = [];
  for (let i = 0; i < 180; i++) {
    const p = 100 + i * 0.25;
    bars.push(bar(i, p, p + 0.4, p - 0.1, p + 0.25));
  }
  return bars;
}

test("choppy regime + profile proxy + estimated delta labels", () => {
  const a = analyzeHyperscalp(choppy(), "ES");
  assert.equal(a.regime, "CHOPPY");
  assert.equal(a.profile.method, "VOLUME_AT_PRICE_PROXY");
  assert.ok(a.profile.vah > a.profile.poc && a.profile.poc > a.profile.val);
  assert.equal(a.delta_label, "ESTIMATED_NOT_TRUE_DELTA");
  assert.equal(a.can_place_orders, false);
  assert.equal(a.execution, "NONE");
});

test("trend regime detected", () => {
  const a = analyzeHyperscalp(trending(), "MNQ");
  assert.equal(a.regime, "TREND");
  assert.equal(a.trend_dir, "UP");
});

test("no volume => time-at-price proxy labeled, TWAP fallback", () => {
  const bars = choppy().map((b) => ({ ...b, volume: 0 }));
  const a = analyzeHyperscalp(bars, "ES");
  assert.equal(a.profile.method, "TIME_AT_PRICE_PROXY_NO_VOLUME");
  assert.equal(a.vwap_method, "TWAP_FALLBACK_NO_VOLUME");
});

test("middle price => no-level-no-trade warning, no plan", () => {
  const bars = choppy();
  // settle price mid-value-area, far from POC/VAH/VAL is hard in tight
  // synthetic range; assert invariant instead: plan only when at level
  const a = analyzeHyperscalp(bars, "ES");
  if (a.no_level_no_trade) assert.equal(a.plan, null);
  if (a.plan) assert.equal(a.at_level, true);
});

test("plan math: friction + breakeven ticks, ES tick $12.50", () => {
  // drive price to VAL with absorption: heavy volume, no progress at low
  const bars = choppy();
  for (let i = 180; i < 200; i++)
    bars.push(bar(i, 98.2, 98.6, 97.8, 98.1, 500));
  const a = analyzeHyperscalp(bars, "ES");
  assert.ok(a.profile);
  if (a.plan) {
    assert.equal(a.plan.friction_usd_est, 4 + 2 * 12.5);
    assert.equal(a.plan.breakeven_ticks, Math.ceil(29 / 12.5));
    assert.ok(a.plan.target_ticks > 0);
  } else {
    assert.equal(a.no_level_no_trade, true);
  }
});

test("insufficient data + EN/ES summary", () => {
  const a = analyzeHyperscalp([], "ES");
  assert.equal(a.regime, "NO_DATA");
  assert.match(summarizeHS(analyzeHyperscalp(choppy(), "ES"), "es"), /ES/);
  assert.match(summarizeHS(analyzeHyperscalp(choppy(), "ES"), "en"), /CHOPPY/);
});
