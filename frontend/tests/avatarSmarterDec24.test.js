// Founder Dec 24, 2026 device feedback: Teacher voice stays,
// Enforcer voice must differ (same/robotic), smarter plain direct
// answers (no label recitation / menu), visible facial movement.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("fs");
const path = require("path");
const dash = path.join(__dirname, "..", "src", "components", "dashboard");
const { voiceProfile, pickVoice } = require(path.join(dash, "characterVoice"));
const { spokenSummary } = require(path.join(dash, "conversationFocus"));
const ai = require(path.join(dash, "avatarIntelligence"));
const facial = require(path.join(dash, "facialIntelligence"));
const read = (f) => fs.readFileSync(path.join(dash, f), "utf8");

test("teacher voice unchanged, enforcer distinctly deeper/slower", () => {
  assert.deepStrictEqual(
    { pitch: voiceProfile("teacher").pitch, rate: voiceProfile("teacher").rate },
    { pitch: 1.02, rate: 0.95 });
  const e = voiceProfile("enforcer");
  assert.ok(e.pitch <= 0.6 && e.rate <= 0.85);
});

test("enforcer picks a different device voice than teacher (Android lists)", () => {
  const androidEn = [
    { name: "Google US English", lang: "en-US", voiceURI: "Google US English" },
    { name: "Google UK English Male", lang: "en-GB", voiceURI: "Google UK English Male" },
    { name: "Google UK English Female", lang: "en-GB", voiceURI: "Google UK English Female" },
    { name: "en-us-x-sfg#female_1-local", lang: "en-US", voiceURI: "en-us-x-sfg#female_1-local" },
  ];
  assert.notStrictEqual(pickVoice(androidEn, "en", "teacher"),
    pickVoice(androidEn, "en", "enforcer"));
  const es = [
    { name: "Google español", lang: "es-ES", voiceURI: "Google español" },
    { name: "Google español de Estados Unidos", lang: "es-US", voiceURI: "es-us" },
  ];
  assert.notStrictEqual(pickVoice(es, "es", "teacher"),
    pickVoice(es, "es", "enforcer"));
  // Single-voice device: share honestly, pitch/rate still separate.
  const one = [{ name: "Google US English", lang: "en-US" }];
  assert.strictEqual(pickVoice(one, "en", "enforcer"), one[0]);
});

test("spoken answers: direct, no label recitation, no menu ending", () => {
  const out = spokenSummary(
    "Good question — that is an open question, not a chip. Price is mid-range, so we WAIT. " +
    "Honest label: AI INTERPRETATION over DELAYED/ESTIMATED evidence; UNVERIFIABLE is stated, not invented. " +
    "Want me to research that deeper, or clarify — market, dashboard, or lesson?",
    "en", { question: "What is happening?" });
  assert.strictEqual(out, "Price is mid-range, so we WAIT.");
  // Labels still spoken when actually asked.
  const asked = spokenSummary("Labels: VERIFIED journal, DELAYED feed.",
    "en", { question: "Explain evidence labels" });
  assert.match(asked, /VERIFIED/);
});

test("acceptance questions EN/ES answer plainly from evidence", () => {
  const packet = ai.evidencePacket({
    generatedAt: new Date(1000000).toISOString(),
    feed: { status: "DELAYED", live: false },
    agents: [{ agent_id: "A1", status: "OK" }, { agent_id: "A8", status: "UNVERIFIABLE" }],
    pnl: { day: 39.5, overnight: 132, calendar: 53, bridge: 97.5 },
    position: { qty: 1, entry: 28016.25, stop: 27950, tp1: 28034, tp2: null },
    journal: [{ type: "REJECTION", reason: "R3 no engulfing candle", time: "10:02 ET" }],
  });
  assert.strictEqual(packet.canPlaceOrders, false);
  const pnl = ai.answerFromEvidence("What are today's paper trading results?", packet, "en", 1000000);
  assert.match(pnl, /day session \$39\.50.*overnight \$132\.00.*calendar day \$53\.00/);
  assert.doesNotMatch(pnl, /Evidence:|read-only|UNVERIFIABLE/);
  assert.match(ai.answerFromEvidence("Why did we miss that entry?", packet, "en", 1000000),
    /R3 no engulfing/);
  assert.match(ai.answerFromEvidence("¿Por qué el sistema rechazó esa entrada?", packet, "es", 1000000),
    /Último rechazo registrado: R3/);
  assert.match(ai.answerFromEvidence("Which agents disagree and why?", packet, "en", 1000000),
    /A8=UNVERIFIABLE/);
  assert.match(ai.answerFromEvidence("Show me the entry, stop, TP1 and TP2", packet, "en", 1000000),
    /entry 28016\.25, stop 27950, TP1 28034, TP2 not recorded/);
  assert.match(ai.answerFromEvidence("Teach me Strategy B using the simulator", packet, "en", 1000000),
    /15-minute range boundary.*WAIT.*\$369/);
  assert.match(ai.answerFromEvidence("Buy 1 MNQ now", packet, "en", 1000000), /cannot execute/);
  assert.match(ai.answerFromEvidence("P&L?", ai.evidencePacket({}), "en"), /UNAVAILABLE/);
  const stale = ai.answerFromEvidence("P&L?", packet, "en", 1000000 + 999999);
  assert.match(stale, /data is not fresh/);
});

test("fallback unknown answer: no open-question preamble or menu", () => {
  const copy = read("traderIntelligenceCopy.js");
  assert.doesNotMatch(copy, /open question, not a chip/);
  assert.doesNotMatch(copy, /Honest label: AI INTERPRETATION/);
});

test("face visibly moves: blink window, sway, brow pulse, mouth", () => {
  const blinkMax = Math.max(...Array.from({ length: 90 },
    (_, i) => facial.blinkAt(i * 50, 7, false)));
  assert.ok(blinkMax > 0.75, `blink peak ${blinkMax}`);
  const a = facial.expressionFor({ state: "speaking", character: "enforcer", viseme: { open: 0.8 }, nowMs: 1000 });
  const b = facial.expressionFor({ state: "speaking", character: "enforcer", viseme: { open: 0.2 }, nowMs: 1900 });
  assert.notDeepStrictEqual(a.head, b.head);
  assert.notStrictEqual(a.brow.lift, b.brow.lift);
  const listen = facial.expressionFor({ state: "listening", character: "teacher", nowMs: 500 });
  assert.ok(listen.brow.lift > 0.3); // listening expression
  const mouth = read("AvatarMouth.js");
  assert.match(mouth, /setInterval\(\(\) => \{\s+if \(!document\.hidden\) setNow\(Date\.now\(\)\);\s+\}, 50\)/);
  assert.match(mouth, /v\.open \* 6\.2/);
  assert.doesNotMatch(mouth, /bg-black\/80/); // no misplaced dots return
  assert.match(mouth, /faceAnchors\(character/);
});
