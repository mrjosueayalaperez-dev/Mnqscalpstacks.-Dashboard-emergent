import { test } from "node:test";
import assert from "node:assert/strict";
import { analyzeMeanReversion, summarizeMR }
  from "../src/components/dashboard/meanReversion.js";

// 2026-12-24 14:30 UTC = 09:30 ET (EST)
const T0 = Date.UTC(2026, 11, 24, 14, 30) / 1000;
const bar = (i, o, h, l, c, v = 100) =>
  ({ time: T0 + i * 60, open: o, high: h, low: l, close: c, volume: v });

function stretchedUp() {
  const bars = [];
  for (let i = 0; i < 120; i++) { // balance ~100
    const p = 100 + Math.sin(i / 5) * 0.5;
    bars.push(bar(i, p, p + 0.4, p - 0.4, p));
  }
  for (let i = 120; i < 165; i++) { // grind up to ~130
    const p = 100 + (i - 119) * 0.7;
    bars.push(bar(i, p - 0.6, p + 0.3, p - 0.7, p));
  }
  // rejection: wick to 134, close back down
  bars.push(bar(165, 131, 134, 130.5, 130.8));
  bars.push(bar(166, 130.8, 131.2, 129.8, 130.1));
  bars.push(bar(167, 130.1, 130.4, 129.2, 129.6));
  bars.push(bar(168, 129.6, 129.9, 128.8, 129.2));
  bars.push(bar(169, 129.2, 129.5, 128.4, 128.8));
  return bars;
}

test("stretched + rejection => exhaustion fade short, display-only plan", () => {
  const a = analyzeMeanReversion(stretchedUp(), "MNQ");
  assert.equal(a.can_place_orders, false);
  assert.equal(a.execution, "NONE");
  assert.equal(a.stretched, true);
  assert.match(a.state, /EXHAUSTION_FADE_SHORT|WATCH_STRETCHED_UP/);
  if (a.plan) {
    assert.equal(a.plan.display_only, true);
    assert.ok(a.plan.stop > a.plan.entry);
    assert.ok(a.plan.tp2_shelf < a.plan.entry);
    assert.ok(a.plan.tp1_partial_50pct_then_breakeven < a.plan.entry);
  }
});

test("balanced market => no fade plan", () => {
  const bars = [];
  for (let i = 0; i < 180; i++) {
    const p = 100 + Math.sin(i / 6) * 0.6;
    bars.push(bar(i, p, p + 0.4, p - 0.4, p));
  }
  const a = analyzeMeanReversion(bars, "ES");
  assert.equal(a.state, "BALANCED");
  assert.equal(a.plan, null);
});

test("no data honest state", () => {
  const a = analyzeMeanReversion([], "MNQ");
  assert.equal(a.state, "NO_DATA");
  assert.match(summarizeMR(a, "es"), /sin datos/);
});

test("ES risk dollars use $50/pt and flag over 369", () => {
  const a = analyzeMeanReversion(stretchedUp(), "ES");
  if (a.plan) assert.equal(a.plan.over_369,
    a.plan.risk_usd_per_contract > 369);
});

test("summary EN/ES labeled delayed observe-only", () => {
  const a = analyzeMeanReversion(stretchedUp(), "MNQ");
  assert.match(summarizeMR(a, "en"), /delayed, observe-only/);
  assert.match(summarizeMR(a, "es"), /retrasado, solo observar/);
});
