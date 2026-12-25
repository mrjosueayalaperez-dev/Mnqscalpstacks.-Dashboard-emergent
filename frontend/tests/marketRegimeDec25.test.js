const { test } = require("node:test");
const assert = require("node:assert");
const { analyzeMarketRegime, compareJournal } =
  require("../src/components/dashboard/marketRegime");

const director = (regime, over = {}) => ({ symbol: "MNQ", regime,
  a8_validator: { verdict: "PASS", fresh_opening_range: true,
    stale: false, over_369: false, ...over } });
const orb = (state = "BREAK_LONG", plan = null) => ({ symbol: "MNQ", state,
  opening_range: { high: 100, low: 90, mid: 95, complete: true },
  zones: [{ kind: "RESISTANCE", state: "TESTED", low: 104, high: 106,
    center: 105 }],
  best_nasdaq: { daily_bias: "BULLISH" },
  plan_display_only: plan || { direction: "LONG", entry_display: 100,
    stop_display: 92, tp1_display: 110, risk_usd_1_contract: 16,
    within_369_display: true } });
const base = { symbol: "MNQ", chart: { state: "BREAK_LONG" },
  vwapBands: { state: "INSIDE_BANDS",
    bands: { vwap: 96, upper1: 102, lower1: 90 } } };

test("BREAKOUT prioritizes ORB, suppresses mean-reversion, observe-only", () => {
  const a = analyzeMarketRegime({ ...base, director: director("TREND"),
    orb: orb(), meanReversion: { state: "BALANCED", balance_mid: 95 },
    hyperscalp: { regime: "TREND", trend_dir: "UP",
      profile: { poc: 97, vah: 103, val: 91 } } });
  assert.equal(a.regime, "BREAKOUT");
  assert.equal(a.direction, "LONG");
  assert.deepEqual(a.priority_panels, ["ORB_BEST_NASDAQ"]);
  assert.ok(a.suppressed_panels.includes("MEAN_REVERSION"));
  assert.equal(a.panel_coordination.length, 6);
  assert.equal(a.plan_display_only.entry_display, 100);
  assert.equal(a.canPlaceOrders, false);
  assert.equal(a.execution, "NONE");
  assert.equal(a.a9_compliance.trade_permission, false);
  assert.ok(a.key_zones.some((z) => z.kind === "OR_HIGH"));
  assert.ok(a.key_zones.some((z) => z.kind === "POC_PROXY"));
});

test("REVERSAL prioritizes mean-reversion fade", () => {
  const a = analyzeMarketRegime({ ...base,
    director: director("BALANCE"), orb: orb("INSIDE_RANGE", null),
    meanReversion: { state: "EXHAUSTION_FADE_SHORT", stretched: true,
      balance_mid: 95, zone: { kind: "SUPPLY", low: 108, high: 110 },
      plan: { direction: "SHORT", entry: 107, stop: 110.5,
        tp1_partial_50pct_then_breakeven: 101,
        risk_usd_per_contract: 7, over_369: false } },
    hyperscalp: { regime: "BALANCE" },
    vwapBands: { state: "REJECT_AT_BAND",
      bands: { vwap: 96, upper1: 102, lower1: 90 } } });
  assert.equal(a.regime, "REVERSAL");
  assert.equal(a.direction, "SHORT");
  assert.deepEqual(a.priority_panels, ["MEAN_REVERSION"]);
  assert.equal(a.plan_display_only.source, "MEAN_REVERSION");
});

test("RANGE and TREND classify without breakout/fade", () => {
  const range = analyzeMarketRegime({ ...base,
    director: director("BALANCE"), orb: orb("INSIDE_RANGE", null),
    meanReversion: { state: "BALANCED", balance_mid: 95 },
    hyperscalp: { regime: "BALANCE" } });
  assert.equal(range.regime, "RANGE");
  const trend = analyzeMarketRegime({ ...base,
    director: director("TREND"), orb: orb("INSIDE_RANGE", null),
    meanReversion: { state: "BALANCED", balance_mid: 95 },
    hyperscalp: { regime: "TREND", trend_dir: "DOWN" } });
  assert.equal(trend.regime, "TREND");
  assert.equal(trend.direction, "SHORT");
});

test("CHOPPY and CONFLICT force WAIT, direction and plan cleared", () => {
  for (const [dreg, hsreg, want] of [["CHOPPY", "CHOPPY", "CHOPPY"],
      ["CONFLICT", "TREND", "CONFLICT"]]) {
    const a = analyzeMarketRegime({ ...base, director: director(dreg),
      orb: orb(), meanReversion: { state: "BALANCED" },
      hyperscalp: { regime: hsreg, trend_dir: "UP" } });
    assert.equal(a.regime, want);
    assert.equal(a.directive, "WAIT");
    assert.equal(a.direction, null);
    assert.equal(a.plan_display_only, null);
    assert.ok(a.suppressed_panels.includes("ORB_BEST_NASDAQ"));
    assert.ok(a.panel_coordination.every((p) => p.reason_en && p.reason_es));
  }
});

test("A8: no fresh OR / stale / over-$369 holds and forces WAIT plan", () => {
  const a = analyzeMarketRegime({ ...base,
    director: director("TREND", { fresh_opening_range: false,
      stale: true, over_369: true }),
    orb: orb(), meanReversion: { state: "BALANCED" },
    hyperscalp: { regime: "TREND", trend_dir: "UP" } });
  assert.equal(a.a8_validator.verdict, "HOLD");
  assert.equal(a.directive, "WAIT");
  assert.equal(a.plan_display_only, null);
  assert.ok(a.a9_compliance.warnings.some(
    (w) => w.code === "NO_FRESH_OPENING_RANGE"));
  assert.ok(a.a9_compliance.warnings.some((w) => w.code === "OVER_369"));
});

test("journal comparison counts agreement/conflict, no rule change", () => {
  const entries = [
    { kind: "EXECUTION", entry: { action: "BUY", symbol: "MNQ" } },
    { kind: "EXECUTION", entry: { action: "SELL", symbol: "MNQ" } },
    { kind: "EXECUTION", entry: { action: "BUY", symbol: "ES" } },
    { kind: "REJECTION", entry: { reason: "WAIT" } },
    { kind: "EXIT", entry: { action: "EXIT_LONG" } },
  ];
  const j = compareJournal(entries, "BREAKOUT", "LONG", "MNQ");
  assert.equal(j.agreement_count, 1);
  assert.equal(j.conflict_count, 1);
  assert.equal(j.executions_same_symbol, 2);
  assert.equal(j.executions_other_symbol, 1);
  assert.equal(j.rejections, 1);
  assert.match(j.rule_change, /NONE/);
  const wait = compareJournal(entries, "CHOPPY", null, "MNQ");
  assert.equal(wait.wait_regime_with_past_executions, 2);
  assert.equal(wait.agreement_count, 0);
});
