/**
 * Avatar alive (founder Dec 21, 2026): Teacher + Enforcer portraits
 * were frozen stills (opacity pulse only while speaking). Pin little
 * character-matched movement in idle/listening/thinking/speaking,
 * viseme jaw transform, and prefers-reduced-motion. Static reads only.
 * Run: node --test frontend/tests/avatarAliveDec21.test.js
 */
const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const src = (p) => fs.readFileSync(path.join(__dirname, "..", p), "utf8");
const css = src("src/index.css");
const mouth = src("src/components/dashboard/AvatarMouth.js");
const teacher = src("src/components/dashboard/TeacherIntelligence.js");
const trader = src("src/components/dashboard/TraderIntelligence.js");

describe("avatar-alive movement system (Dec 21)", () => {
  it("both characters move in every state, transform-only", () => {
    for (const who of ["teacher", "enforcer"]) {
      for (const state of ["idle", "listening", "thinking", "speaking"]) {
        assert.ok(css.includes(`@keyframes avatar-alive-${who}-${state}`), `${who}/${state}`);
      }
      assert.ok(css.includes(`.avatar-alive--${who}`), who);
      assert.ok(css.includes(`.avatar-alive--${who}.avatar-alive--speaking`), `${who} speaking class`);
    }
    // Teacher warmer/larger sway than the firmer Enforcer.
    assert.match(css, /avatar-alive-teacher-idle[\s\S]*?rotate\(-1\.3deg\)/);
    assert.match(css, /avatar-alive-enforcer-idle[\s\S]*?rotate\(-0\.55deg\)/);
    // No layout properties animated in the alive block.
    const block = css.slice(css.indexOf("avatar-alive (founder"));
    assert.doesNotMatch(block, /\b(width|height|margin|padding|top|left)\s*:/);
  });
  it("speaking bob is fast/synced; idle breathing is slow", () => {
    assert.match(css, /avatar-alive-teacher-speaking 0\.46s/);
    assert.match(css, /avatar-alive-enforcer-speaking 0\.4s/);
    assert.match(css, /avatar-alive-teacher-idle 4\.8s/);
    assert.match(css, /avatar-alive-enforcer-idle 5\.6s/);
  });
  it("mouth/jaw: viseme scaleY + jaw drop, breathing when not speaking", () => {
    assert.ok(mouth.includes("avatar-alive-mouth"));
    assert.match(mouth, /scaleY\(\$\{\(0\.78 \+ v\.open \* 0\.5\)/);
    assert.match(mouth, /translateY\(\$\{\(v\.open \* 1\.6\)/);
    assert.ok(css.includes('.avatar-alive-mouth[data-mouth-state="idle"]'));
    assert.ok(css.includes('.avatar-alive-mouth[data-mouth-state="listening"]'));
  });
  it("every visible face carries the alive classes; opacity pulse gone", () => {
    assert.ok(teacher.includes("avatar-alive avatar-alive--teacher avatar-alive--${faceState}"));
    assert.ok((trader.match(/avatar-alive--enforcer/g) || []).length >= 3, "enforcer main+duo+toggle");
    assert.ok((trader.match(/avatar-alive--teacher/g) || []).length >= 2, "teacher duo+toggle");
    assert.doesNotMatch(teacher, /speaking \? "animate-pulse"/);
    assert.doesNotMatch(trader, /speaking \? "animate-pulse"/);
    for (const state of ["listening", "thinking", "speaking", "idle"]) {
      assert.ok(trader.includes(`"${state}"`), `enforcer state ${state}`);
    }
  });
  it("prefers-reduced-motion stills the avatars", () => {
    assert.match(css, /@media \(prefers-reduced-motion: reduce\) \{[\s\S]*?\.avatar-alive, \.avatar-alive-mouth \{[\s\S]*?animation: none !important/);
  });
});
