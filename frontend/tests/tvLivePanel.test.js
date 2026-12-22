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
  it("main embed defaults ES SPX500 CFD proxy, zero cash anywhere", () => {
    const cashSymbol = ["US", "100"].join("");
    assert.match(lib, /TV_SYMBOL = process\.env\.REACT_APP_TV_SYMBOL \|\| "CAPITALCOM:SPX500"/);
    assert.match(lib, /ES · Proxy: SPX500 CFD \(not ES futures\)/);
    assert.match(chart, /ES CHART · MNQ PAPER/);
    // Founder Dec 22, 2026: MNQ card removed — no cash symbol in lib/chart/operator.
    assert.ok(!lib.includes(cashSymbol), "lib must not contain the cash symbol");
    assert.ok(!chart.includes(cashSymbol), "chart must not contain the cash symbol");
    assert.ok(!operator.includes(cashSymbol), "operator must not contain the cash symbol");
    assert.doesNotMatch(lib, /key: "MNQ"/); // no MNQ embed card
    assert.match(operator, /ES operator chart \(SPX500 CFD proxy\)/);
  });
  it("ES + MES cards + MNQ LIVE CME button + NQ link, proxies labeled", () => {
    assert.match(chart, /es-mes-charts-panel/);
    assert.match(chart, /ES \+ MES CHARTS/);
    assert.match(chart, /MNQ LIVE CME/);
    assert.match(lib, /CME_MINI%3AMNQ1!/); // MNQ live button target
    assert.match(lib, /CME_MINI:ES1!/); assert.match(lib, /CME_MINI:MES1!/);
    assert.match(lib, /CME_MINI:NQ1!/); assert.match(lib, /CAPITALCOM:SPX500/);
    assert.match(lib, /not ES futures/); assert.match(chart, /paper = MNQ only/);
  });
});
