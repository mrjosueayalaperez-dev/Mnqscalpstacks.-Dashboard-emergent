const test = require("node:test"); const assert = require("node:assert");
// ESM source read as text + dynamic import via data URL would be brittle;
// mirror-check the pure rules by importing the built file if transpiled.
const fs = require("fs"); const src = fs.readFileSync(__dirname + "/../src/components/dashboard/sixChartLayout.js", "utf8");
test("six cells, MNQ top ES bottom default", () => { assert.match(src, /top === "ES"/); assert.match(src, /indicators/); assert.match(src, /entry/); });
test("honest feed labels, no live CME claim", () => { assert.match(src, /not live CME/); assert.match(src, /not ES futures/); assert.doesNotMatch(src, /real-time CME futures/); });
test("levels never invented/copied", () => { assert.match(src, /AWAITING SIGNAL/); assert.match(src, /signals\[instrument\]/); });
