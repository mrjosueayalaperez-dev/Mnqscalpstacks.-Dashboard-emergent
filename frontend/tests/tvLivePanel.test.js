const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const chart = fs.readFileSync(path.join(__dirname, "../src/components/LiveTerminalChart.js"), "utf8");
const lib = fs.readFileSync(path.join(__dirname, "../src/lib/tvEmbedUrl.js"), "utf8");

describe("TradingView lawful live panel", () => {
  it("prominent panel + layout + CME symbol links", () => {
    assert.match(chart, /tv-live-panel/);
    assert.match(chart, /TRADINGVIEW CME — LIVE FOR YOUR EYES/);
    assert.match(chart, /OPEN MY MNQ LAYOUT — LIVE CME/);
    assert.match(lib, /tradingview\.com\/chart\/TZAT3lzi\//);
    assert.match(lib, /CME_MINI%3AMNQ1!/);
    assert.match(lib, /CME_MINI:MNQ1!/);
  });
  it("honest delayed/proxy labels EN/ES, no ingestion claim", () => {
    assert.match(chart, /NOT real-time/);
    assert.match(chart, /US100 CFD proxy, not CME futures/);
    assert.match(chart, /never feed this dashboard/);
    assert.match(chart, /NO tiempo real/);
    assert.doesNotMatch(chart, /webhook.*live tape|ingest.*TradingView price/i);
  });
  it("embed stays CFD proxy default", () => {
    assert.match(lib, /CAPITALCOM:US100/);
    assert.match(lib, /Proxy: US100 CFD \(not MNQ futures\)/);
  });
  it("three charts MNQ ES MES + NQ link, proxies labeled", () => {
    assert.match(chart, /three-charts-panel/);
    assert.match(chart, /MNQ \+ ES \+ MES/);
    assert.match(lib, /CME_MINI:ES1!/); assert.match(lib, /CME_MINI:MES1!/);
    assert.match(lib, /CME_MINI:NQ1!/); assert.match(lib, /CAPITALCOM:SPX500/);
    assert.match(lib, /not ES futures/); assert.match(chart, /paper = MNQ only/);
  });
});
