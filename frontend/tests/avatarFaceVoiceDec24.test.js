// Founder device test Dec 24, 2026: misplaced overlay eyes/brows,
// mouth on chest, Enforcer "Speaking..." with no audio, voices must
// match characters. Pure-logic + source-wiring checks (no JSX run).
const test = require("node:test");
const assert = require("node:assert");
const fs = require("fs");
const path = require("path");
const dash = path.join(__dirname, "..", "src", "components", "dashboard");
const { faceAnchors } = require(path.join(dash, "facialIntelligence"));
const { voiceProfile, pickVoice } = require(path.join(dash, "characterVoice"));
const read = (f) => fs.readFileSync(path.join(dash, f), "utf8");

test("enforcer anchors sit on the portrait face, not cheeks/chest", () => {
  const a = faceAnchors("enforcer", "top");
  assert.ok(a.eyeLX > 38 && a.eyeRX < 62 && a.eyeLX < a.eyeRX);
  assert.ok(a.eyeY > 32 && a.eyeY < 39);
  assert.ok(a.browY < a.eyeY && a.browY > 27);
  assert.ok(a.mouthY > 48 && a.mouthY < 58); // was bottom-pinned ~94%
  assert.deepStrictEqual(faceAnchors("enforcer", "center"), a); // square source
});

test("teacher anchors differ by crop (768x1152 source)", () => {
  const top = faceAnchors("teacher", "top");
  const center = faceAnchors("teacher", "center");
  assert.ok(top.eyeY > 40 && top.mouthY > 58 && top.mouthY < 65);
  assert.ok(center.eyeY < top.eyeY - 20 && center.mouthY < top.mouthY - 20);
  assert.strictEqual(faceAnchors("unknown", "top"), null); // hide, never wrong face
});

test("voices match characters: teacher warm, enforcer deeper+slower", () => {
  const t = voiceProfile("teacher"), e = voiceProfile("enforcer");
  assert.ok(t.pitch > e.pitch + 0.2);
  assert.ok(e.rate < t.rate);
  assert.ok(e.pitch >= 0.7); // 0.64 could fail on Android TTS
  const voices = [
    { name: "Microsoft David", lang: "en-US", localService: true },
    { name: "Microsoft Daniel", lang: "en-US", localService: true },
    { name: "Google español Jorge", lang: "es-MX", localService: true },
    { name: "Google español Miguel", lang: "es-MX", localService: true },
  ];
  assert.notStrictEqual(pickVoice(voices, "en", "teacher"), pickVoice(voices, "en", "enforcer"));
  assert.notStrictEqual(pickVoice(voices, "es", "teacher"), pickVoice(voices, "es", "enforcer"));
});

test("speaking state only on actual TTS start; error clears it", () => {
  const mouth = read("AvatarMouth.js");
  assert.match(mouth, /onStart/);
  assert.match(mouth, /synth\.speaking\) \{ markStarted\(\)/); // Android no-onstart
  assert.match(mouth, /utter\.onerror = \(event\) => \{\s*if \(token !== activeToken\) return;/);
  for (const f of ["TraderIntelligence.js", "TeacherIntelligence.js"]) {
    const s = read(f);
    assert.match(s, /onStart: \(\) => \{ setSpeaking\(true\)/);
    assert.match(s, /onError: \(kind\) => \{\s*setSpeaking\(false\)/);
    assert.doesNotMatch(s, /lastSpokenRef\.current = text;\s*setSpeaking\(true\)/);
  }
});

test("overlay uses measured anchors, no pupil dots, mobile hero fits", () => {
  const mouth = read("AvatarMouth.js");
  assert.match(mouth, /faceAnchors\(character/);
  assert.doesNotMatch(mouth, /bg-black\/80/); // cheek pupil dots gone
  assert.doesNotMatch(mouth, /bottom: small/); // chest mouth gone
  const trader = read("TraderIntelligence.js");
  assert.match(trader, /h-32 w-32 shrink-0/);
  assert.match(trader, /overscroll-contain/);
  assert.match(trader, /character=\{slot === "teacher" \? "teacher" : "enforcer"\} testId="immersive-character-mouth"/);
});

test("spoken answer leads direct, drops status preamble unless asked", () => {
  const { spokenSummary } = require(path.join(dash, "conversationFocus"));
  const text = "Director only. Five agents need attention. EMA8 crossing above EMA21 means short-term momentum turned up, but mid-range still means WAIT. Extra detail here. More detail.";
  const out = spokenSummary(text, "en", { question: "What does EMA8 crossing mean?" });
  assert.match(out, /^EMA8 crossing/);
  assert.doesNotMatch(out, /Director only|Five agents/);
  const kept = spokenSummary(text, "en", { question: "What is the agent status?" });
  assert.match(kept, /Director only/);
});

test("intelligence layer: evidence answers EN/ES, missing/stale/unauthorized honest", () => {
  const ai = require(path.join(dash, "avatarIntelligence"));
  const packet = ai.evidencePacket({
    generatedAt: new Date(1000000).toISOString(),
    feed: { status: "DELAYED", live: false },
    agents: [{ agent_id: "A1", status: "OK" }, { agent_id: "A8", status: "UNVERIFIABLE" }],
    pnl: { day: 39.5, overnight: 132, calendar: 53, bridge: 97.5 },
    position: null,
    journal: [{ type: "REJECTION", reason: "R3 no engulfing", time: "10:02 ET" }],
  });
  assert.strictEqual(packet.canPlaceOrders, false);
  assert.match(ai.answerFromEvidence("What is P&L?", packet, "en", 1000000), /^Day 39\.5.*bridge counter 97\.5 labeled separately/);
  assert.match(ai.answerFromEvidence("¿Qué agentes necesitan atención?", packet, "es", 1000000), /A8=UNVERIFIABLE/);
  assert.match(ai.answerFromEvidence("Why was it rejected?", packet, "en", 1000000), /R3 no engulfing/);
  assert.match(ai.answerFromEvidence("Buy 1 MNQ now", packet, "en", 1000000), /cannot execute/);
  assert.match(ai.answerFromEvidence("P&L?", ai.evidencePacket({}), "en"), /UNAVAILABLE/);
  assert.strictEqual(ai.freshness(packet, 1000000 + 999999), "STALE");
  const prop = ai.learningProposal("widen stop");
  assert.strictEqual(prop.autoApply, false);
  assert.strictEqual(prop.canModifyRisk, false);
});
