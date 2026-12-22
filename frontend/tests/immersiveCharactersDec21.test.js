/** Immersive living characters (founder Dec 21, 2026): press a face,
 * character expands large over the dashboard (visible behind),
 * greets/listens/converses, interrupt/minimize/close/wake controls.
 * Presentation only — paper gates untouched.
 * Run: node --test frontend/tests/immersiveCharactersDec21.test.js */
const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const src = fs.readFileSync(path.join(__dirname, "../src/components/dashboard/TraderIntelligence.js"), "utf8");
const css = fs.readFileSync(path.join(__dirname, "../src/index.css"), "utf8");

describe("immersive living characters", () => {
  it("pressing either face expands immersive", () => {
    assert.match(src, /const \[immersive, setImmersive\] = useState\(false\)/);
    assert.ok((src.match(/setImmersive\(true\)/g) || []).length >= 2);
  });
  it("dashboard stays behind translucent backdrop, click minimizes", () => {
    assert.match(src, /immersive-character-backdrop/);
    assert.match(src, /bg-black\/60 backdrop-blur/);
  });
  it("large portrait with character-matched avatar-alive movement + mouth", () => {
    assert.match(src, /immersive-character-portrait/);
    assert.match(src, /h-40 w-40[\s\S]*md:h-56 md:w-56/);
    assert.match(src, /immersive-character-mouth/);
  });
  it("wake/interrupt/minimize/close controls EN/ES", () => {
    for (const id of ["immersive-wake", "immersive-interrupt", "immersive-minimize", "immersive-close"])
      assert.ok(src.includes(id), id);
    assert.match(src, /INTERRUMPIR/); assert.match(src, /MINIMIZAR/);
  });
  it("wake entrance animation, reduced-motion respected", () => {
    assert.match(css, /immersive-character-wake/);
    assert.match(css, /prefers-reduced-motion: reduce\) \{\s*\.immersive-character \{ animation: none/);
  });
  it("paper-only label stays in hero", () => {
    assert.match(src, /\{avatarStatus\} · \{t\.paperOnly\}/);
  });
});
