const { test } = require("node:test");
const assert = require("node:assert");
const ci = require("../src/components/dashboard/chartIntelligence");

test("every dashboard chart is catalogued with a feed class", () => {
  const ids = ci.CHART_CATALOG.map((c) => c.id);
  for (const id of ["main-es","es-card","mes-card","signal-1m","signal-5m","signal-15m","orderflow","dom","trade-setup"])
    assert.ok(ids.includes(id), id);
  for (const c of ci.CHART_CATALOG) assert.ok(ci.FEED_CLASSES[c.feed], c.id);
});

test("proxy and delayed are never real-time CME", () => {
  assert.strictEqual(ci.classifyFeed("CAPITALCOM:SPX500"), "spx500_proxy");
  assert.strictEqual(ci.classifyFeed("yahoo delayed"), "delayed_yahoo");
  assert.strictEqual(ci.FEED_CLASSES.spx500_proxy.realtime, false);
  assert.strictEqual(ci.FEED_CLASSES.delayed_yahoo.realtime, false);
  assert.match(ci.FEED_CLASSES.spx500_proxy.en, /NOT ES\/MES CME/);
});

test("teach uses only supplied data; missing stays unavailable", () => {
  const t = ci.teachChart("signal-1m", {}, "en");
  assert.match(t.current, /unavailable/);
  assert.match(t.agents, /unavailable/);
  assert.match(t.verdict, /WITHHOLDS/);
  const t2 = ci.teachChart("signal-1m", { price: 27700, ema8: 27690, ema21: 27680, vwap: 27650,
    agents: [{ id: "A1", status: "OK" }], gates: { boundary: true, engulfing: true, alignment: true } }, "en");
  assert.match(t2.current, /EMA8>EMA21/);
  assert.match(t2.agents, /A1:OK/);
  assert.match(t2.verdict, /CONFIRMS/);
});

test("gate failure rejects; order-flow indicators need real feed", () => {
  const t = ci.teachChart("main-es", { gates: { boundary: false } }, "es");
  assert.match(t.verdict, /REJECTS/);
  for (const k of ["footprint","delta","absorption","dom"]) {
    const i = ci.teachIndicator(k, {}, "en");
    assert.strictEqual(i.available, false, k);
    assert.ok(i.missingFeed, k);
  }
  assert.strictEqual(ci.teachIndicator("footprint", { connected: { orderflow_feed: true } }, "en").available, true);
  assert.strictEqual(ci.teachIndicator("bubbles", {}, "en").estimated, true);
});

test("all founder indicators teach in EN and ES", () => {
  for (const k of ["candlesticks","ema8","ema21","vwap","volume","structure","swing","trend","bubbles","candleSize"])
    for (const lang of ["en","es"]) assert.ok(ci.teachIndicator(k, {}, lang).text.length > 20, `${k}/${lang}`);
  assert.match(ci.TIMEFRAME_RELATIONSHIP.en, /15m RANGE.*5m BIAS.*1m/);
});

test("sync allowlist strips strategy/risk/permission keys", () => {
  const s = ci.serializeChartState({ interval: "signal", lang: "es", risk: 999, strategy: "x", trade_permission: true });
  assert.deepStrictEqual(s, { interval: "signal", lang: "es" });
  const m = ci.mergeChartState({ interval: "1" }, { teachChartId: "dom", daily_loss: 1 });
  assert.deepStrictEqual(m, { interval: "1", teachChartId: "dom" });
});

test("freshness names instrument, source, timestamp, age", () => {
  const t = ci.teachChart("es-card", { price: 7345.5, timestamp: "2026-12-23T02:00:00-05:00", ageSeconds: 42 }, "en");
  assert.match(t.freshness, /SPX500 CFD proxy/);
  assert.match(t.freshness, /42s old/);
  assert.strictEqual(t.paperOnly, true);
});
