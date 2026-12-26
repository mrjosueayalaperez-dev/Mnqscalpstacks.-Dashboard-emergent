const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const facial = require("../src/components/dashboard/facialIntelligence");
const mouth = fs.readFileSync(path.join(__dirname, "..", "src", "components", "dashboard", "AvatarMouth.js"), "utf8");
const face = mouth.slice(mouth.indexOf("export function FaceOverlay"));

test("no double face: no pupils/brow bars; blink lids only at measured anchors", () => {
  assert.doesNotMatch(face, /bg-black/);
  assert.doesNotMatch(face, /brow\(anchors/);
  assert.doesNotMatch(face, /eye\(anchors/);
  assert.doesNotMatch(face, /rgba\(122,78,48/);
  // Dec 26 audit: blink must be visible, not data-attribute only.
  assert.match(face, /face-lid-/);
  assert.match(face, /anchors\.eyeLX/);
  assert.match(face, /ex\.blink/);
});

test("facial movement preserved: head sway + expression data", () => {
  assert.match(face, /ex\.head\.tilt/);
  assert.match(face, /data-blink/);
  const a = facial.expressionFor({ state: "speaking", character: "enforcer", viseme: { open: 0.6 }, nowMs: 1000 });
  const b = facial.expressionFor({ state: "speaking", character: "enforcer", viseme: { open: 0.6 }, nowMs: 2000 });
  assert.notStrictEqual(a.head.tilt, b.head.tilt);
});

test("mouth overlay untouched (speech movement stays)", () => {
  assert.match(mouth, /export function MouthOverlay|function MouthOverlay/);
  assert.match(mouth, /mouthY|anchors\.mouth/);
});
