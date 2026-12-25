const { test } = require("node:test");
const assert = require("node:assert");
const { analyzeMarketStructure } =
  require("../src/components/dashboard/marketStructure");

const T0 = Date.UTC(2026, 11, 25, 15, 0) / 1000; // Fri 10:00 ET
// 1m bars from closes; wick = half-range each side.
const bars = (closes, wick = 1) => closes.map((c, i) => ({
  time: T0 + i * 60, open: i ? closes[i - 1] : c,
  high: Math.max(c, i ? closes[i - 1] : c) + wick,
  low: Math.min(c, i ? closes[i - 1] : c) - wick,
  close: c, volume: 100 }));
const wave = (n, lo = 90, hi = 100) => Array.from({ length: n },
  (_, i) => lo + (hi - lo) * (0.5 + 0.5 * Math.sin(i / 6)));
const vb = { bands: { vwap: 95, upper1: 100, lower1: 90,
  upper2: 105, lower2: 85 } };
const opts = (n) => ({ nowSec: T0 + n * 60, vwapBands: vb });

test("structure: swings, zones, range, retests, room, next zone, EN/ES", () => {
  const cs = bars(wave(180));
  const a = analyzeMarketStructure(cs, "MNQ", opts(180));
  assert.ok(a.swings.length > 0);
  assert.ok(a.zones.length > 0);
  assert.ok(a.developing_range.high > a.developing_range.low);
  assert.ok(a.retests.some((r) => r.name === "VWAP"));
  assert.ok(a.retests.some((r) => r.name === "EMA21_5M"));
  assert.equal(a.room_inside_outer_vwap_bands.inside_outer_bands, true);
  assert.ok(a.continuation_pullback.state);
  assert.ok(a.next_zone.above || a.next_zone.below);
  assert.match(a.label_en, /structure/);
  assert.match(a.label_es, /estructura/);
  assert.equal(a.canPlaceOrders, false);
  assert.equal(a.trade_permission, false);
  assert.equal(a.execution, "NONE");
  assert.match(a.execution_gate, /FOUNDER_APPROVAL_PLUS_EVIDENCE/);
  assert.match(a.strategy_b_relation, /BESIDE_OBSERVATION_ONLY/);
});

test("zone lifecycle memory: local derivation, timestamps, no persistence claim", () => {
  const cs = bars(wave(240));
  const a = analyzeMarketStructure(cs, "MNQ", opts(240));
  const z = a.zones.find((x) => x.lifecycle.events.length > 1)
    || a.zones[0];
  assert.equal(z.lifecycle.events[0].state, "CREATED");
  assert.ok(z.lifecycle.events.every((e) => typeof e.time === "number"));
  assert.equal(z.lifecycle.memory_source,
    "FRONTEND_LOCAL_DERIVATION_ONLY");
  assert.match(z.lifecycle.persistence_claim, /no backend persistence/);
  assert.match(a.persistence_claim, /NONE/);
  assert.ok(a.a8_validator.checks.some(
    (c) => c.id === "local_memory_only" && c.ok && c.es));
});

test("real breakout: closes beyond prior high and holds", () => {
  const closes = [...wave(160, 90, 100),
    ...Array.from({ length: 20 }, (_, i) => 101 + i * 0.4)];
  const a = analyzeMarketStructure(bars(closes), "MNQ",
    opts(closes.length));
  assert.equal(a.breakout.classification, "REAL_BREAKOUT");
  assert.equal(a.breakout.direction, "LONG");
});

test("liquidity sweep / false breakout: wick beyond, close back inside", () => {
  const closes = wave(180, 90, 100);
  const cs = bars(closes);
  // Spike wick above prior high, closes back well inside.
  cs[cs.length - 3].high = 108;
  cs[cs.length - 3].close = 93;
  cs[cs.length - 2].close = 92.5;
  cs[cs.length - 1].close = 92;
  const a = analyzeMarketStructure(cs, "MNQ", opts(180));
  assert.ok(["LIQUIDITY_SWEEP", "FALSE_BREAKOUT"]
    .includes(a.breakout.classification));
  assert.equal(a.breakout.direction, "SHORT");
});

test("mid-range breaks recorded; stale tape fails A8 freshness", () => {
  const cs = bars(wave(180));
  const a = analyzeMarketStructure(cs, "MNQ",
    { nowSec: T0 + 180 * 60 + 3600, vwapBands: vb });
  assert.ok(a.mid_range_breaks.length > 0);
  assert.equal(a.a8_validator.stale, true);
  assert.equal(a.a8_validator.verdict, "HOLD");
});

test("insufficient data is labeled, never invented", () => {
  const a = analyzeMarketStructure(bars(wave(10)), "ES", opts(10));
  assert.equal(a.state, "NO_DATA");
  assert.match(a.label_es, /insuficientes/);
  assert.equal(a.canPlaceOrders, false);
});
