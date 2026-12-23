const test = require("node:test"); const assert = require("node:assert");
const fs = require("fs");
const layout = fs.readFileSync(__dirname + "/../src/components/dashboard/sixChartLayout.js", "utf8");
const grid = fs.readFileSync(__dirname + "/../src/components/dashboard/SixChartGrid.js", "utf8");
const chart = fs.readFileSync(__dirname + "/../src/components/dashboard/SignalChart.js", "utf8");
const terminal = fs.readFileSync(__dirname + "/../src/components/LiveTerminalChart.js", "utf8");
test("three top three bottom, explicit rows, always 3-across", () => {
  assert.match(layout, /topCells/); assert.match(layout, /bottomCells/);
  assert.match(grid, /grid grid-cols-3/); assert.match(grid, /six-chart-top-row/);
  assert.match(grid, /six-chart-bottom-row/); assert.match(grid, /min-w-0/);
  assert.doesNotMatch(grid, /lg:grid-cols-3/); assert.doesNotMatch(grid, /<iframe/);
});
test("default ES top indicators, MNQ bottom operational entry", () => {
  assert.match(layout, /top = "ES"/); assert.match(layout, /operational: true/);
  assert.match(grid, /six_chart_top_v2/); assert.match(grid, /OPERATIONAL/);
});
test("honest delayed feeds, no live CME / proxy claim", () => {
  assert.match(layout, /delayed Yahoo ES=F/); assert.match(layout, /not live CME/);
  assert.doesNotMatch(layout, /SPX500 CFD proxy/);
});
test("bottom levels journal-first, ES never inherits MNQ", () => {
  assert.match(chart, /paper-bridge\/status/); assert.match(chart, /JOURNAL LEVELS/);
  assert.match(chart, /AWAITING ES SIGNAL/); assert.match(chart, /data\.symbol !== symbol/);
  assert.doesNotMatch(chart, /display-only-badge/);
});
test("six charts render before two-card ES/MES panel", () => {
  assert.ok(terminal.indexOf("<SixChartGrid") < terminal.indexOf("<EsMesChartsPanel"));
  assert.match(terminal, /terminal_tf_v4/);
});
test("levels never invented/copied", () => {
  assert.match(layout, /AWAITING SIGNAL/); assert.match(layout, /signals\[instrument\]/);
});

test("two 1m trigger charts entry/stop/TP1/TP2", () => {
  assert.match(layout, /t\.tf === "1m" \? "trigger"/);
  assert.match(grid, /1m TRIGGER/);
  assert.match(chart, /role !== "trigger"/);
});
