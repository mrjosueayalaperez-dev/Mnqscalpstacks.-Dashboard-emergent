const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const chart = fs.readFileSync(path.join(__dirname, "../src/components/LiveTerminalChart.js"), "utf8");
const lib = fs.readFileSync(path.join(__dirname, "../src/lib/tvEmbedUrl.js"), "utf8");
const operator = fs.readFileSync(path.join(__dirname, "../src/components/operator/TradingViewWidget.js"), "utf8");

describe("TradingView lawful live panel", () => {
  it("prominent panel + layout + CME symbol links", () => {
    assert.match(chart, /tv-live-panel/);
    assert.match(chart, /TRADINGVIEW CME — LIVE FOR YOUR EYES/);
    assert.match(chart, /OPEN MY LAYOUT — LIVE CME/);
    assert.match(lib, /tradingview\.com\/chart\/TZAT3lzi\//);
    assert.match(lib, /CME_MINI%3AES1!/);
    assert.match(lib, /CME_MINI:MNQ1!/);
  });
  it("honest delayed/proxy labels EN/ES, no ingestion claim", () => {
    assert.match(chart, /NOT real-time/);
    assert.match(chart, /ES via SPX500 CFD proxy, not ES futures/);
    assert.match(chart, /never feed this dashboard/);
    assert.match(chart, /NO tiempo real/);
    assert.doesNotMatch(chart, /webhook.*live tape|ingest.*TradingView price/i);
  });
  it("main embed defaults ES SPX500 CFD proxy, MNQ only in three-charts", () => {
    assert.match(lib, /TV_SYMBOL = process\.env\.REACT_APP_TV_SYMBOL \|\| "CAPITALCOM:SPX500"/);
    assert.match(lib, /ES · Proxy: SPX500 CFD \(not ES futures\)/);
    assert.match(chart, /ES CHART · MNQ PAPER/);
    assert.match(lib, /proxy: "CAPITALCOM:US100"/); // MNQ card intentional cash proxy
    assert.match(lib, /MNQ proxy: US100 CASH CFD — Nasdaq cash, not MNQ futures, not ES/);
    assert.equal((lib.match(/CAPITALCOM:US100/g) || []).length, 1); // only MNQ card, never ES
    assert.match(chart, /MNQ card = US100 cash CFD proxy \(Nasdaq cash, intentional\)/);
    assert.doesNotMatch(operator, /US100|>MNQ </); // operator chart is ES, no cash
    assert.match(operator, /ES operator chart \(SPX500 CFD proxy\)/);
  });
  it("three charts MNQ ES MES + NQ link, proxies labeled", () => {
    assert.match(chart, /three-charts-panel/);
    assert.match(chart, /MNQ \+ ES \+ MES/);
    assert.match(lib, /CME_MINI:ES1!/); assert.match(lib, /CME_MINI:MES1!/);
    assert.match(lib, /CME_MINI:NQ1!/); assert.match(lib, /CAPITALCOM:SPX500/);
    assert.match(lib, /not ES futures/); assert.match(chart, /paper = MNQ only/);
  });
});
