/**
 * THE ENFORCER voice/text dashboard control (founder Dec 19-20, 2026).
 * Clicky-pattern, M&Q rules: avatar companion points at / highlights
 * the real section and explains — never screenshots everything,
 * never clicks trading controls, never acts without confirmation.
 * Dec 20 acceptance: "show me the indicators" and every section
 * (DOM, charts, agents, Oversight, journal, risk, feed, External AI)
 * must ALWAYS answer + scroll/highlight, EN/ES, typed or spoken,
 * desktop and phone — never silent. Follow-ups ("and the DOM?",
 * "explain that") resolve against the last section shown.
 * Pure logic, CommonJS for node --test.
 */

const SECTION_TARGETS = {
  charts: ["live-terminal-chart", "chart-section", "trading-app"],
  indicators: ["live-terminal-chart", "indicator-panel", "chart-section"],
  dom: ["dom-panel", "chart-mode-btn", "chart-section", "live-terminal-chart"],
  agents: ["agent-context-panel", "agent-context-section"],
  oversight: ["connect-oversight", "connect-oversight-section"],
  risk: ["execution-panel", "student-training-panel", "exec-top"],
  journal: ["execution-panel", "student-training-panel", "exec-top"],
  feed: ["live-terminal-chart", "chart-section", "trading-app"],
  external: ["external-ai-section"],
  enforcer: ["trader-intelligence-dock"],
};

// Ordered: specific before generic (external AI before agents,
// journal P&L before risk, DOM before charts).
const SECTION_PATTERNS = [
  ["external", /external ai|chatgpt|grok|copilot|ia externa|inteligencia externa/],
  ["oversight", /oversight|governance|supervisi|gobernanza|supervisión/],
  ["indicators", /indicators?|indicadores?|\bvwap\b|\bema ?(8|21)?\b|bubbles?|burbujas?|\brsi\b/],
  ["dom", /\bdom\b|footprint|delta|volume profile|depth|profundidad|huella/],
  ["journal", /journal|diario|trades|operaciones|p&l|pnl|historial/],
  ["agents", /agents?|agentes?|director|\ba[1-9]\b|sentinel|centinela/],
  ["feed", /\bfeed\b|tape|price feed|delay|retraso|cinta|live data|datos en vivo/],
  ["risk", /risk|riesgo|execution|ejecución|ejecucion|position|posición|posicion|limits?|límites|limites/],
  ["charts", /charts?|gráfic|grafic|candles?|velas?|terminal/],
  ["enforcer", /enforcer|ejecutor/],
];

function matchSection(text) {
  const q = String(text || "").toLowerCase();
  for (const [section, re] of SECTION_PATTERNS) {
    if (re.test(q)) return section;
  }
  return null;
}

const NAV_VERB =
  /^(?:please\s+|por favor\s+)?(?:show|open|go(?:\s+to)?|take me(?:\s+to)?|point(?:\s+to)?|highlight|explain|describe|tell me about|what(?:'s| is| are)|where(?:'s| is| are)|find|muestra|muéstrame|muestrame|enséñame|ensename|abre|abrir|ve(?:\s+a)?|llévame(?:\s+a)?|llevame(?:\s+a)?|señala|resalta|explica|explícame|explicame|describe|háblame de|hablame de|qué es|que es|qué son|que son|dónde está|donde esta|dónde están|donde estan|busca)(?=\s|$)/;

/** Navigation intent or null: show/go/open/explain/where + section
 * (EN/ES), bare section noun, follow-ups vs lastSection. */
function parseNavigationIntent(input, lastSection) {
  const q = String(input || "").trim().toLowerCase().replace(/[.!¡!¿?]+$/g, "");
  if (!q) return null;
  if (/^(explain that|explain it|more|tell me more|go on|and that|explícalo|explica eso|más|mas|cuéntame más|cuentame mas|sigue)$/.test(q)) {
    return lastSection
      ? { type: "show", section: lastSection, followUp: true }
      : { type: "clarify", section: null, followUp: true };
  }
  const follow = q.match(/^(?:and|what about|how about|y|qué hay de|que hay de)\s+(?:the\s+|el\s+|la\s+|los\s+|las\s+)?(.+)$/);
  if (follow) {
    const section = matchSection(follow[1]);
    if (section) return { type: "show", section, followUp: true };
  }
  if (NAV_VERB.test(q)) {
    const section = matchSection(q);
    if (section) return { type: "show", section, followUp: false };
    if (/^(show|open|go|take|muestra|muéstrame|abre|ve|llévame)/.test(q)) {
      return { type: "clarify", section: null, followUp: false };
    }
    return null;
  }
  const bare = q.replace(/^(the|el|la|los|las)\s+/, "");
  if (bare.split(/\s+/).length <= 3 && bare.length <= 24) {
    const section = matchSection(bare);
    if (section) return { type: "show", section, followUp: false };
  }
  return null;
}

// Conversation focus (founder Dec 20): navigation answers are
// direct + concise (2-3 sentences incl. one follow-up offer),
// EN/ES — highlight first, no record/journal/gamma dump.
const SECTION_ANSWERS = {
  en: {
    indicators: "Minimizing so you can see them — indicators highlighted on the chart. Red VWAP is location, white EMA21 the spine, blue EMA8 the fast line; EMA8 crossing EMA21 shows short-term direction, and bubbles are ESTIMATED, not BigTrades — location first, boundary decides. Want the EMA cross explained?",
    dom: "Here is the DOM, highlighted. It is ESTIMATED from the delayed tape — not true depth, not BigTrades — so read it as pressure context only. Want the charts or the agents next?",
    charts: "Here are the charts, highlighted. 15m range boundary first, then 5m and 1m agreement, or WAIT; screen lines are DISPLAY-ONLY unless the journal confirms a trade. Want the indicators explained?",
    agents: "Minimizing — agents highlighted. Ask me which ones need attention and I will give you the why for each: status, records, and what it means for the paper decision. Supporting-only, trade_permission=false; none can trade.",
    oversight: "Here is Connect Oversight, highlighted. Read-only records of agent activity and behavior; no trading controls live there. Want the agents or the journal next?",
    journal: "Here is the paper journal, highlighted. Journal numbers are the truth — display lines are not trades; paper only, $369 max risk, $600 daily max loss. Want today's position and P&L?",
    risk: "Here is the risk area, highlighted. Paper only, broker disconnected: 1 MNQ, $369 maximum planned risk, $600 daily max loss, stop never widened. Want the journal next?",
    feed: "Here is the chart and tape, highlighted. The feed is DELAYED/supplied, not real-time CME — stale tape means WAIT, never a chase. Want the indicators or the DOM next?",
    external: "Here is External AI Integration, highlighted. ChatGPT, Grok and Copilot consultation with an approved, timestamped, secrets-free context package; no external AI can authorize anything. Want Oversight next?",
    enforcer: "That is me — THE ENFORCER, paper only. Teach, Watch or Command: ask naturally, or say show me the indicators. What shall we look at?",
    clarify: "I can take you to: indicators, DOM, charts, agents, Oversight, journal, risk, feed, or External AI. Which one — say show me the indicators, for example.",
    notFound: "I could not find that section in this view, so I will not pretend I highlighted it.",
  },
  es: {
    indicators: "Minimizo para que los veas — indicadores resaltados en la gráfica. VWAP rojo es ubicación, EMA21 blanca la columna, EMA8 azul la línea rápida; el cruce EMA8/EMA21 muestra la dirección corta, y las burbujas son ESTIMADAS, no BigTrades — primero ubicación, el límite decide. ¿Explico el cruce EMA?",
    dom: "Aquí está el DOM, resaltado. Es ESTIMADO desde la cinta retrasada — no profundidad real, no BigTrades — léelo solo como contexto de presión. ¿Gráficas o agentes?",
    charts: "Aquí están las gráficas, resaltadas. Primero el límite del rango 15m, luego acuerdo 5m y 1m, o ESPERAR; las líneas en pantalla son SOLO VISUALES salvo que el diario confirme. ¿Explico los indicadores?",
    agents: "Minimizo — agentes resaltados. Pregúntame cuáles necesitan atención y te doy el porqué de cada uno: estado, registros y qué significa para la decisión paper. Solo apoyo, trade_permission=false; ninguno puede operar.",
    oversight: "Aquí está Connect Oversight, resaltado. Registros de solo lectura de la actividad de los agentes; ahí no hay controles de operación. ¿Agentes o diario?",
    journal: "Aquí está el diario paper, resaltado. Los números del diario son la verdad — las líneas visuales no son operaciones; solo paper, $369 máximo, $600 diario. ¿La posición y el P&L de hoy?",
    risk: "Aquí está el área de riesgo, resaltada. Solo paper, bróker desconectado: 1 MNQ, $369 de riesgo máximo planificado, $600 de pérdida diaria máxima, el stop nunca se amplía. ¿El diario?",
    feed: "Aquí está la gráfica y la cinta, resaltada. El feed es RETRASADO/suministrado, no CME en tiempo real — cinta vieja significa ESPERAR, nunca perseguir. ¿Indicadores o DOM?",
    external: "Aquí está la Integración de IA Externa, resaltada. Consulta a ChatGPT, Grok y Copilot con contexto aprobado, con hora y sin secretos; ninguna IA externa puede autorizar nada. ¿Oversight?",
    enforcer: "Ese soy yo — EL EJECUTOR, solo paper. Enseña, Vigila o Comando: pregunta natural, o di muéstrame los indicadores. ¿Qué miramos?",
    clarify: "Puedo llevarte a: indicadores, DOM, gráficas, agentes, Oversight, diario, riesgo, feed o IA Externa. ¿Cuál — di por ejemplo muéstrame los indicadores?",
    notFound: "No encontré esa sección en esta vista, así que no fingiré que la resalté.",
  },
};

function sectionAnswer(section, lang, shown) {
  const copy = SECTION_ANSWERS[lang] || SECTION_ANSWERS.en;
  const body = copy[section] || copy.clarify;
  return shown === false ? `${body} ${copy.notFound}` : body;
}

function parseVoiceControl(input, lastSection) {
  const q = String(input || "").trim().toLowerCase().replace(/[.!¡!¿?]+$/g, "");
  if (!q) return null;
  if (/^(stop speaking|be quiet|silence|detén la voz|para de hablar|silencio)$/.test(q)) return { type: "stop_speaking" };
  if (/^(english|inglés|ingles|speak english|habla inglés)$/.test(q)) return { type: "language", lang: "en" };
  if (/^(spanish|español|espanol|speak spanish|habla español)$/.test(q)) return { type: "language", lang: "es" };
  if (/^(summary|resumen|brief me|resúmeme|resumeme)$/.test(q)) return { type: "mode", mode: "summary" };
  if (/^(research|investigation|investigación|investigacion|research this|investiga esto)$/.test(q)) return { type: "mode", mode: "research" };
  if (/^(tour|walkthrough|walk me through|recorrido|guíame|guiame|muéstrame el panel|muestrame el panel)$/.test(q)) return { type: "mode", mode: "tour" };
  if (/^(teacher|open teacher|open university|maestro|abre teacher|abre university|abre la universidad)$/.test(q)) return { type: "slot", slot: "teacher" };
  if (/^(enforcer|ejecutor|open enforcer|abre el ejecutor)$/.test(q)) return { type: "slot", slot: "trader" };
  return parseNavigationIntent(q, lastSection);
}

module.exports = {
  SECTION_TARGETS,
  SECTION_PATTERNS,
  SECTION_ANSWERS,
  matchSection,
  parseNavigationIntent,
  sectionAnswer,
  parseVoiceControl,
};
