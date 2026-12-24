const test = require("node:test");
const assert = require("node:assert");
const fs = require("fs");
const grid = fs.readFileSync(__dirname + "/../src/components/dashboard/SixChartGrid.js", "utf8");
const layout = fs.readFileSync(__dirname + "/../src/components/dashboard/sixChartLayout.js", "utf8");
const terminal = fs.readFileSync(__dirname + "/../src/components/LiveTerminalChart.js", "utf8");

test("MNQ top x3 / ES bottom x3 default, fresh v3 key", () => {
  assert.match(layout, /top = "MNQ"/);
  assert.match(grid, /six_chart_top_v3/);
  assert.match(grid, /\|\| "MNQ"/);
});
test("explicit 3-across rows, no cutoff, desktop heights fit 3+3", () => {
  assert.match(grid, /repeat\(3, minmax\(0, 1fr\)\)/);
  assert.match(grid, /six-chart-top-row/); assert.match(grid, /six-chart-bottom-row/);
  assert.match(grid, /lg:h-\[300px\]/); assert.doesNotMatch(grid, /lg:h-\[360px\]/);
  assert.match(grid, /min-w-0/);
});
test("six total: duplicate 2-chart ES+MES panel gone", () => {
  assert.ok(!terminal.includes("<EsMesChartsPanel"));
  assert.ok(!terminal.includes("es-mes-charts-panel"));
});
test("trigger levels honest: MNQ only, ES monitor only", () => {
  assert.match(grid, /MNQ LEVELS ONLY · ES MONITOR ONLY/);
  assert.match(layout, /levels never copied from MNQ/);
});
