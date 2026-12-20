/**
 * Lip-sync + audible voice + Enforcer never-empty chat (Dec 20, 2026).
 * Run: node --test frontend/tests/lipSyncVoice.test.js
 * Founder defects pinned: mouths must move with speech (Teacher +
 * Enforcer), voice must be audible/unlocked, and typed Enforcer
 * Teach/Watch/Command must ALWAYS return an answer EN/ES — even
 * when gateway/auth/context all fail. Paper only.
 */
const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {
  VOICE_COPY,
  REST_VISEME,
  VISEMES,
  visemeForWord,
  visemeAtChar,
  visemeTimeline,
  chunkForSpeech,
  pickVoice,
  gatewayErrorLabel,
} = require("../src/components/dashboard/characterVoice");
const { buildFallbackAnswer } = require(
  "../src/components/dashboard/traderIntelligenceCopy"
);
const read = (p) =>
  fs.readFileSync(path.join(__dirname, "..", "src", "components", "dashboard", p), "utf8");

describe("visemes follow the spoken words", () => {
  it("bilabial onset closes, vowels open/round/widen", () => {
    assert.equal(visemeForWord("paper").label, "closed");
    assert.equal(visemeForWord("market").label, "open");
    assert.equal(visemeForWord("to").label, "round");
    assert.equal(visemeForWord("risk").label, "wide");
    assert.ok(VISEMES.open.open > VISEMES.wide.open);
    assert.ok(REST_VISEME.open < 0.1);
  });
  it("boundary charIndex maps to that word's mouth shape", () => {
    const text = "Paper only. Market watch now.";
    assert.equal(visemeAtChar(text, 0).label, "closed");
    assert.equal(visemeAtChar(text, text.indexOf("Market")).label, "open");
    assert.equal(visemeAtChar(text, text.indexOf("watch")).label, "open");
  });
  it("fallback timeline varies amplitude and rests at punctuation", () => {
    const frames = visemeTimeline("Wait at mid-range. Risk first, always.");
    assert.ok(frames.length > 8);
    assert.ok(new Set(frames.map((f) => f.open.toFixed(2))).size > 3);
    assert.ok(frames.some((f) => f.label === "rest"));
    assert.ok(frames.every((f) => f.open >= 0 && f.open <= 1));
  });
  it("idle/listening/thinking mouths are distinct", () => {
    assert.notEqual(VISEMES.listen.open, REST_VISEME.open);
    assert.ok(VISEMES.think.width < REST_VISEME.width);
  });
});

describe("TTS audibility helpers", () => {
  it("chunks long answers under the stall threshold, keeps words", () => {
    const long = "Risk before reward. ".repeat(30).trim();
    const chunks = chunkForSpeech(long, 180);
    assert.ok(chunks.length > 1);
    assert.ok(chunks.every((c) => c.length <= 180));
    assert.equal(chunks.join(" ").replace(/\s+/g, " "), long);
    assert.deepEqual(chunkForSpeech(""), []);
  });
  it("picks male voice in-language EN and ES", () => {
    const voices = [
      { name: "Microsoft Zira", lang: "en-US" },
      { name: "Microsoft David", lang: "en-US" },
      { name: "Google español", lang: "es-ES" },
      { name: "Microsoft Jorge", lang: "es-MX" },
    ];
    assert.equal(pickVoice(voices, "en").name, "Microsoft David");
    assert.equal(pickVoice(voices, "es").name, "Microsoft Jorge");
    assert.equal(pickVoice([], "en"), null);
  });
  it("gateway failures get a visible EN/ES label", () => {
    assert.match(gatewayErrorLabel({ response: { status: 401 } }, "en"), /401/);
    assert.match(gatewayErrorLabel({ code: "ECONNABORTED" }, "es"), /tiempo/);
    assert.ok(VOICE_COPY.en.voiceTest && VOICE_COPY.es.voiceTest);
    assert.ok(VOICE_COPY.en.gatewayFallback && VOICE_COPY.es.gatewayFallback);
  });
});

describe("Enforcer typed chat never returns nothing", () => {
  for (const [mode, role] of [["teach", "teach"], ["moment", "watch"], ["command", "command"]]) {
    for (const lang of ["en", "es"]) {
      it(`${role}/${lang} offline fallback answers with rules, no invented live data`, () => {
        const a = buildFallbackAnswer(mode, "typed question", null, lang, role);
        assert.ok(a.trim().length > 120, a);
        assert.match(a, /\$369/);
        assert.match(a, /paper/i);
      });
    }
  }
  it("component: empty gateway answer falls back, errors visible, ack immediate", () => {
    const src = read("TraderIntelligence.js");
    assert.match(src, /empty gateway answer/);
    assert.match(src, /gatewayErrorLabel\(e, lang\)/);
    assert.match(src, /setAnswer\(t\.thinking\)/);
    assert.match(src, /timeout: 18000/);
    assert.doesNotMatch(src, /now - lastAskRef\.current < 1500/);
    assert.match(src, /enforcer_auto_speak"\) !== "0"/);
    assert.match(src, /data-testid="enforcer-voice-test"|enforcer-voice-test/);
  });
});

describe("both faces lip-sync through the shared speech engine", () => {
  it("AvatarMouth: boundary sync, volume, unlock, watchdog, male voice", () => {
    const src = read("AvatarMouth.js");
    for (const pin of ["onboundary", "visemeAtChar", "utter.volume = 1",
      "unlockSpeech", "voiceschanged", "pickVoice", "chunkForSpeech",
      "synth.resume()", "data-mouth-state"]) {
      assert.ok(src.includes(pin), pin);
    }
  });
  it("Teacher + Enforcer render MouthOverlay and speak via engine", () => {
    for (const f of ["TraderIntelligence.js", "TeacherIntelligence.js"]) {
      const src = read(f);
      assert.match(src, /MouthOverlay/);
      assert.match(src, /speakCharacter\(/);
      assert.match(src, /onViseme: setViseme/);
      assert.doesNotMatch(src, /mq(Enforcer|Teacher)Mouth/);
    }
  });
});

const {
  parseNavigationIntent,
  parseVoiceControl,
  sectionAnswer,
  SECTION_TARGETS,
} = require("../src/components/dashboard/enforcerVoiceControl");

describe("navigation intents always answer + highlight (EN/ES)", () => {
  const cases = [
    ["show me the indicators", "indicators"],
    ["Show me the indicators.", "indicators"],
    ["muéstrame los indicadores", "indicators"],
    ["enséñame los indicadores", "indicators"],
    ["explain the indicators", "indicators"],
    ["explain EMA8", "indicators"],
    ["what is VWAP", "indicators"],
    ["open the DOM", "dom"],
    ["abre el DOM", "dom"],
    ["go to the charts", "charts"],
    ["ve a las gráficas", "charts"],
    ["show me the agents", "agents"],
    ["muéstrame los agentes", "agents"],
    ["open Oversight", "oversight"],
    ["abre la supervisión", "oversight"],
    ["show the journal", "journal"],
    ["muéstrame el diario", "journal"],
    ["explain the risk limits", "risk"],
    ["explica el riesgo", "risk"],
    ["where is the feed", "feed"],
    ["dónde está el feed", "feed"],
    ["show External AI", "external"],
    ["muéstrame la IA externa", "external"],
    ["indicators", "indicators"],
    ["los indicadores", "indicators"],
  ];
  for (const [input, section] of cases) {
    it(`"${input}" -> ${section}`, () => {
      const nav = parseNavigationIntent(input, null) || parseVoiceControl(input, null);
      assert.equal(nav && nav.type, "show", input);
      assert.equal(nav.section, section, input);
      assert.ok(SECTION_TARGETS[section].length >= 1);
      for (const lang of ["en", "es"]) {
        assert.ok(sectionAnswer(section, lang, true).length > 80);
        assert.ok(sectionAnswer(section, lang, false).length > 80);
      }
    });
  }
  it("follow-ups resolve against last section; unknown clarifies", () => {
    assert.equal(parseNavigationIntent("and the DOM?", "indicators").section, "dom");
    assert.equal(parseNavigationIntent("¿y el diario?", "risk").section, "journal");
    assert.equal(parseNavigationIntent("explain that", "indicators").section, "indicators");
    assert.equal(parseNavigationIntent("explain that", null).type, "clarify");
    assert.equal(parseNavigationIntent("show me the thing", null).type, "clarify");
    assert.match(sectionAnswer("clarify", "en", true), /indicators/);
    assert.match(sectionAnswer("clarify", "es", true), /indicadores/);
  });
  it("ordinary questions are not hijacked into navigation", () => {
    assert.equal(parseNavigationIntent("should I wait here", null), null);
    assert.equal(parseNavigationIntent("why are we waiting", null), null);
  });
  it("component: nav answers spoken, highlight robust, one-tap wake", () => {
    const src = read("TraderIntelligence.js");
    for (const pin of ["parseNavigationIntent(spoken, lastSectionRef.current)",
      "sectionAnswer(nav.section, lang, shown)", "more-tools-toggle",
      "document.getElementById(id)", "wakeEnforcer", "enforcer_history",
      "teacherWake"]) {
      assert.ok(src.includes(pin), pin);
    }
    const teacher = read("TeacherIntelligence.js");
    assert.ok(teacher.includes("wakeSignal"), "teacher wake");
  });
});

describe("press the avatar itself — no hands-free bar (founder Dec 20)", () => {
  it("bar and mic-off copy are gone EN/ES; press-face copy present", () => {
    for (const lang of ["en", "es"]) {
      assert.ok(VOICE_COPY[lang].pressAvatar.length > 5, lang);
      assert.ok(VOICE_COPY[lang].pressAvatarStop.length > 5, lang);
      assert.doesNotMatch(VOICE_COPY[lang].micState.idle, /mic off|apagado/i);
    }
    assert.match(VOICE_COPY.en.pressAvatar, /Press my face/);
    assert.match(VOICE_COPY.es.pressAvatar, /Presiona mi cara/);
    for (const f of ["TraderIntelligence.js", "TeacherIntelligence.js"]) {
      const src = read(f);
      assert.doesNotMatch(src, /talk-hands-free/, f);
      assert.doesNotMatch(src, /Talk hands-free|Hablar manos libres/, f);
    }
  });
  it("both faces are pressable toggles: wake alive, press again stops", () => {
    const teacher = read("TeacherIntelligence.js");
    for (const pin of ['data-testid="teacher-avatar-press"', "onClick={toggleAvatar}",
      "aria-pressed={handsFree}", "wakeConversation", "stopSignal",
      'data-testid="teacher-avatar-status"', "aria-live"]) {
      assert.ok(teacher.includes(pin), pin);
    }
    const enforcer = read("TraderIntelligence.js");
    for (const pin of ['data-testid="enforcer-avatar-press"', "toggleEnforcerAvatar",
      "toggleTeacherFace", "teacherStop", "onConversationChange={setTeacherHandsFree}",
      'data-testid="enforcer-avatar-status"', 'data-testid="enforcer-mic-state"']) {
      assert.ok(enforcer.includes(pin), pin);
    }
  });
  it("conversation tuning, navigation and confirm-paper preserved", () => {
    const enforcer = read("TraderIntelligence.js");
    for (const pin of ["parseNavigationIntent", "enforcer-command-confirm",
      "confirmCommand", "wakeEnforcer"]) {
      assert.ok(enforcer.includes(pin), pin);
    }
    const teacher = read("TeacherIntelligence.js");
    assert.ok(teacher.includes("cleanForSpeech(t.greeting)"), "greeting lip-sync path");
  });
});
