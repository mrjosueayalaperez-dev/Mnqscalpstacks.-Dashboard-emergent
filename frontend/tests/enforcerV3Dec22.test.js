/** Enforcer v3 (founder Dec 22, 2026): deeper grounded answers,
 * character voice, show-indicators actually visible. */
const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const dash = path.join(__dirname, "..", "src", "components", "dashboard");
const { voiceProfile, pickVoice } = require(path.join(dash, "characterVoice"));
const { SECTION_TARGETS, parseNavigationIntent, sectionAnswer } =
  require(path.join(dash, "enforcerVoiceControl"));
const { routeDecision } = require(path.join(dash, "conversationFocus"));
const { attentionAgents, deepAttentionLines } =
  require(path.join(dash, "traderIntelligenceCopy"));

const ctx = { agents: [
  { agent_id: "A1", status: "ATTENTION", record_count: 1,
    label: { en: "A1 Director", es: "A1 Director" }, classifications: {} },
  { agent_id: "A5", status: "OK", record_count: 0,
    label: { en: "A5 Volume", es: "A5 Volumen" }, classifications: {},
    thresholds_status: "PROPOSED_UNRATIFIED", note: "proposed" },
  { agent_id: "A6", status: "OK_DELAYED", record_count: 1,
    label: { en: "A6", es: "A6" }, classifications: {} },
  { agent_id: "A9", status: "COMPLIANT", record_count: 1,
    label: { en: "A9", es: "A9" }, classifications: {} },
]};

describe("enforcer v3", () => {
  it("attention: silent/unratified in, healthy out", () => {
    assert.deepEqual(attentionAgents(ctx).map((a) => a.agent_id),
      ["A1", "A5"]);
    const lines = deepAttentionLines(ctx, "en").join("\n");
    assert.match(lines, /SILENT/);
    assert.match(lines, /unratified/);
    assert.match(lines, /WAIT/);
    assert.match(deepAttentionLines(ctx, "es").join("\n"), /SILENCIOSO/);
  });

  it("agent questions route AI-first, exact facts stay scripted", () => {
    assert.equal(routeDecision("Which agents need attention?", "moment", []),
      "ai_first");
    assert.equal(routeDecision("What are the risk caps?", "moment", []),
      "scripted_exact_fact");
  });

  it("character voice: enforcer markedly deeper/slower than teacher", () => {
    const e = voiceProfile("enforcer");
    const t = voiceProfile("teacher");
    assert.ok(e.pitch <= 0.68 && e.pitch < t.pitch - 0.2, e);
    assert.ok(e.rate < t.rate, e);
    const voices = [
      { name: "Microsoft David", lang: "en-US" },
      { name: "Microsoft Zira", lang: "en-US" },
      { name: "Google US English", lang: "en-US" },
    ];
    assert.match(pickVoice(voices, "en", "enforcer").name, /David/);
  });

  it("show me the indicators: nav + chart target + minimize copy", () => {
    assert.deepEqual(parseNavigationIntent("Show me the indicators"),
      { type: "show", section: "indicators", followUp: false });
    assert.equal(SECTION_TARGETS.indicators[0], "live-terminal-chart");
    assert.match(sectionAnswer("indicators", "en", true), /Minimizing/);
    assert.match(sectionAnswer("indicators", "es", true), /Minimizo/);
    const src = fs.readFileSync(
      path.join(dash, "TraderIntelligence.js"), "utf8");
    // Immersive overlay must minimize before the highlight paints.
    assert.match(src, /setImmersive\(false\);[\s\S]{0,400}SECTION_TARGETS|showSection[\s\S]{0,600}setImmersive\(false\)/);
    assert.match(src, /setTimeout\(\(\) => paint\(el\), 380\)/);
  });
});
