const test = require("node:test");
const assert = require("node:assert");
const { alertTitle, alertBody, newAlerts } =
  require("../src/components/dashboard/signalAlerts");

const a = { seq: 4, kind: "EXIT", action: "EXIT_LONG", symbol: "MNQ",
  fill_price: 28191.75, daily_pnl: 97.5,
  label_en: "PAPER EXIT", label_es: "SALIDA PAPER" };

test("titles EN/ES", () => {
  assert.match(alertTitle(a, "en"), /PAPER EXIT/);
  assert.match(alertTitle(a, "es"), /SALIDA PAPER/);
});
test("body honest paper/delayed", () => {
  assert.match(alertBody(a, "en"), /28191\.75/);
  assert.match(alertBody(a, "es"), /retrasados/);
});
test("newAlerts dedup by seq", () => {
  assert.deepEqual(newAlerts([a, { seq: 9 }], 4).map((x) => x.seq), [9]);
  assert.deepEqual(newAlerts([a], 4), []);
});
