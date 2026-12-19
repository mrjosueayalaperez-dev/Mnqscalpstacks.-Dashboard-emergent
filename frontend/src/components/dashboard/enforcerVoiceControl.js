/**
 * THE ENFORCER voice dashboard control (founder Dec 19, 2026).
 *
 * Clicky-pattern, M&Q rules: the avatar companion beside the work
 * listens, points at / highlights the real dashboard section, and
 * explains from structured agent data — it does NOT screenshot
 * everything, autonomously click trading controls, or act without
 * explicit confirmation. Voice can navigate, switch mode/language,
 * start the tour, and prepare a paper/training command card (see
 * enforcerCommand.js); only an explicit confirmation submits that
 * card, and only to the isolated training ledger.
 *
 * Pure logic, CommonJS for node --test.
 */

const SECTION_TARGETS = {
  charts: ["live-terminal-chart", "trading-app"],
  indicators: ["indicator-panel", "live-terminal-chart"],
  dom: ["dom-panel", "chart-mode-btn", "live-terminal-chart"],
  agents: ["agent-context-panel"],
  oversight: ["connect-oversight"],
  risk: ["execution-panel", "student-training-panel", "risk-enforcer-card"],
  journal: ["execution-panel", "student-training-panel", "connect-oversight"],
  external: ["external-ai-section"],
  enforcer: ["trader-intelligence-dock"],
};

function parseVoiceControl(input) {
  const q = String(input || "").trim().toLowerCase().replace(/[.!¡!¿?]+$/g, "");
  if (!q) return null;
  if (/^(stop speaking|be quiet|silence|detén la voz|para de hablar|silencio)$/.test(q)) {
    return { type: "stop_speaking" };
  }
  if (/^(english|inglés|ingles|speak english|habla inglés)$/.test(q)) {
    return { type: "language", lang: "en" };
  }
  if (/^(spanish|español|espanol|speak spanish|habla español)$/.test(q)) {
    return { type: "language", lang: "es" };
  }
  if (/^(summary|resumen|brief me|resúmeme|resumeme)$/.test(q)) {
    return { type: "mode", mode: "summary" };
  }
  if (/^(research|investigation|investigación|investigacion|research this|investiga esto)$/.test(q)) {
    return { type: "mode", mode: "research" };
  }
  if (/^(tour|walkthrough|walk me through|recorrido|guíame|guiame|muéstrame el panel|muestrame el panel)$/.test(q)) {
    return { type: "mode", mode: "tour" };
  }
  if (/^(teacher|open teacher|open university|maestro|abre teacher|abre university|abre la universidad)$/.test(q)) {
    return { type: "slot", slot: "teacher" };
  }
  if (/^(enforcer|ejecutor|open enforcer|abre el ejecutor)$/.test(q)) {
    return { type: "slot", slot: "trader" };
  }
  const show = q.match(
    /^(?:show|open|go to|take me to|point to|highlight|muestra|muéstrame|muestrame|abre|ve a|llévame a|llevame a|señala|resalta)\s+(?:me\s+)?(?:the\s+|el\s+|la\s+|los\s+|las\s+)?(.+)$/
  );
  const targetText = show ? show[1] : q;
  const sections = [
    ["indicators", /indicator|vwap|ema|bubble|indicador|burbuja/],
    ["dom", /\bdom\b|footprint|delta|volume profile|depth|profundidad/],
    ["oversight", /oversight|connect|governance|supervisi|gobernanza/],
    ["agents", /agent|agente|director/],
    ["external", /external ai|chatgpt|grok|copilot|ia externa/],
    ["journal", /journal|diario|trades|operaciones|p&l|pnl/],
    ["risk", /risk|riesgo|execution|ejecución|ejecucion|position|posición|posicion/],
    ["charts", /chart|gráfic|grafic|candle|vela/],
    ["enforcer", /enforcer|ejecutor/],
  ];
  if (show) {
    for (const [section, re] of sections) {
      if (re.test(targetText)) return { type: "show", section };
    }
  }
  return null;
}

module.exports = { SECTION_TARGETS, parseVoiceControl };
