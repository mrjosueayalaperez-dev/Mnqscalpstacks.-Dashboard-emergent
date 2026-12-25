const { test } = require("node:test");
const assert = require("node:assert");
const { analyzeRegimeDirector } =
  require("../src/components/dashboard/regimeDirector");

// Fri Dec 25 2026 10:00 ET = 15:00 UTC; Sun Dec 27 18:05 ET = 23:05 UTC
const FRI_10AM = Date.UTC(2026, 11, 25, 15, 0) / 1000;
const SUN_605PM = Date.UTC(2026, 11, 27, 23, 5) / 1000;
const orb = (date, state = "BREAK_LONG") => ({ symbol: "MNQ", state,
  session_date_et: date, last_bar_time: FRI_10AM - 60,
  opening_range: { complete: true, high: 100, low: 90 },
  best_nasdaq: { daily_bias: "BULLISH" }, plan_display_only: null });

test("trend prioritizes ORB breakout, observe-only", () => {
  const a = analyzeRegimeDirector({ symbol: "MNQ", nowSec: FRI_10AM,
    orb: orb("2026-12-25"), meanReversion: { state: "BALANCED" },
    hyperscalp: { regime: "TREND", trend_dir: "UP" },
    vwapBands: { state: "INSIDE_BANDS" } });
  assert.equal(a.regime, "TREND");
  assert.equal(a.directive, "PRIORITIZE_ORB_BREAKOUT");
  assert.equal(a.can_place_orders, false);
  assert.equal(a.a9_sentinel.trade_permission, false);
});

test("balance prioritizes mean reversion", () => {
  const a = analyzeRegimeDirector({ nowSec: FRI_10AM,
    orb: orb("2026-12-25", "INSIDE_RANGE"),
    meanReversion: { state: "EXHAUSTION_FADE_LONG" },
    hyperscalp: { regime: "BALANCE" }, vwapBands: {} });
  assert.equal(a.regime, "BALANCE");
  assert.equal(a.directive, "PRIORITIZE_REJECTION_MEAN_REVERSION");
});

test("conflict ORB long vs fade short = WAIT", () => {
  const a = analyzeRegimeDirector({ nowSec: FRI_10AM,
    orb: orb("2026-12-25"),
    meanReversion: { state: "EXHAUSTION_FADE_SHORT" },
    hyperscalp: { regime: "TREND", trend_dir: "UP" }, vwapBands: {} });
  assert.equal(a.regime, "CONFLICT");
  assert.equal(a.directive, "WAIT");
});

test("Sunday evening: Friday OR never reused, A8 HOLD", () => {
  const a = analyzeRegimeDirector({ nowSec: SUN_605PM,
    orb: { ...orb("2026-12-25"), last_bar_time: SUN_605PM - 60 },
    meanReversion: { state: "BALANCED" },
    hyperscalp: { regime: "TREND", trend_dir: "UP" }, vwapBands: {} });
  assert.equal(a.a8_validator.fresh_opening_range, false);
  assert.equal(a.a8_validator.verdict, "HOLD");
  assert.equal(a.a1_regime_director.orb_direction, null);
  assert.ok(a.a9_sentinel.warnings.some(
    (w) => w.code === "NO_FRESH_OPENING_RANGE"));
});

test("choppy = WAIT, hyperscalp observation only", () => {
  const a = analyzeRegimeDirector({ nowSec: FRI_10AM,
    orb: orb("2026-12-25", "INSIDE_RANGE"),
    meanReversion: { state: "BALANCED" },
    hyperscalp: { regime: "CHOPPY" }, vwapBands: { state: "TEST_OF_BANDS" } });
  assert.equal(a.regime, "CHOPPY");
  assert.equal(a.directive, "WAIT");
  assert.equal(a.a1_regime_director.vwap_bands_role, "CONTEXT_NOT_ENTRY");
});

test("over $369 plan flagged by A8/A9 and forces WAIT", () => {
  const o = orb("2026-12-25");
  o.plan_display_only = { over_369: true, risk_usd_per_contract: 500 };
  const a = analyzeRegimeDirector({ nowSec: FRI_10AM, orb: o,
    meanReversion: { state: "BALANCED" },
    hyperscalp: { regime: "TREND", trend_dir: "UP" }, vwapBands: {} });
  assert.equal(a.a8_validator.over_369, true);
  assert.equal(a.directive, "WAIT");
});
