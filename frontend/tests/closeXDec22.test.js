const test = require("node:test");
const assert = require("node:assert");
const fs = require("fs");
const path = require("path");
const src = fs.readFileSync(path.join(__dirname, "../src/components/dashboard/TraderIntelligence.js"), "utf8");
test("prominent X closes character window EN/ES", () => {
  assert.match(src, /data-testid="character-close-x"/);
  assert.match(src, /Close character window/);
  assert.match(src, /Cerrar ventana del personaje/);
  assert.match(src, /h-12 w-12/);
  assert.match(src, /setImmersive\(false\); setOpen\(false\)/);
});
