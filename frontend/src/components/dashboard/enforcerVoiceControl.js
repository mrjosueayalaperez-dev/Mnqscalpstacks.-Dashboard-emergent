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
  indicators: ["indicator-panel", "live-terminal-chart", "chart-section"],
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
  ["indicators", /indicator|indicador|vwap|\bema ?(8|21)?\b|bubble|burbuja|rsi/],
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

const SECTION_ANSWERS = {
  en: {
    indicators: "Here are the indicators, highlighted on the chart. VWAP is the red session anchor, EMA21 the white trend line, EMA8 the blue fast line — EMA8 crossing EMA21 shows short-term direction, and the bubbles are ESTIMATED from delayed tape volume, not true BigTrades. Indicators support the Six Gates; they never give trade permission alone. Want me to explain the EMA cross or the bubbles next?",
    dom: "Here is the DOM panel. It is ESTIMATED from the delayed tape — not true depth and not a licensed BigTrades feed, so read it as pressure context only, never as proof of size. Want the charts or the agents next?",
    charts: "Here are the charts — 15m range boundary first, then 5m and 1m agreement, or WAIT. Mid-range is WAIT; the opposite 15m boundary is the paper target. Screen entry/target lines are DISPLAY-ONLY unless the journal confirms a trade. Want the indicators explained?",
    agents: "Here are the agents A1-A9 plus the A9 Sentinel watch roles. They are supporting-only with trade_permission=false — they report evidence with VERIFIED / ESTIMATED / DELAYED / UNVERIFIABLE labels; none of them can trade. Want Oversight next?",
    oversight: "Here is Connect Oversight — the protectors of the Command Center. Read-only records of agent activity and behavior; no trading controls live there. Want the agents or the journal next?",
    journal: "Here is the paper journal and position area. Journal numbers are the truth — display lines on a chart are not trades. Paper only: 1 MNQ, $369 max planned risk, $600 daily max loss. Want risk limits or today's summary?",
    risk: "Here is the risk and execution area. Paper only, broker disconnected: 1 MNQ, $369 maximum planned risk per trade including fees and slippage, $600 daily max loss, stop never widened. Command can only prepare a training card for your explicit confirmation. Want the journal next?",
    feed: "Here is the chart and tape. The feed is DELAYED and supplied, not real-time CME data — every price read carries that label, and stale tape means WAIT, never a chase. Want the indicators or the DOM next?",
    external: "Here is External AI Integration — ChatGPT, Grok and Copilot consultation with an approved, timestamped, secrets-free context package. No external AI can authorize deploys, config, overrides or trades. Want Oversight next?",
    enforcer: "That is me — THE ENFORCER, paper only. Teach, Watch or Command: ask naturally, or say show me the indicators, the DOM, the agents. What shall we look at?",
    clarify: "I can take you to: indicators, DOM, charts, agents, Oversight, journal, risk, feed, or External AI. Which one — say show me the indicators, for example.",
    notFound: "I could not find that section in this view, so I will not pretend I highlighted it. The answer still stands; try the Chart tab, or ask me to explain it here.",
  },
  es: {
    indicators: "Aquí están los indicadores, resaltados en la gráfica. VWAP es el ancla roja de la sesión, EMA21 la línea blanca de tendencia y EMA8 la línea azul rápida — el cruce EMA8/EMA21 muestra la dirección corta, y las burbujas son ESTIMADAS desde la cinta retrasada, no BigTrades reales. Los indicadores apoyan las Seis Puertas; nunca dan permiso para operar solos. ¿Explico el cruce EMA o las burbujas?",
    dom: "Aquí está el panel DOM. Es ESTIMADO desde la cinta retrasada — no es profundidad real ni un feed BigTrades con licencia; léelo solo como contexto de presión, nunca como prueba de tamaño. ¿Seguimos con las gráficas o los agentes?",
    charts: "Aquí están las gráficas — primero el límite del rango 15m, luego acuerdo 5m y 1m, o ESPERAR. El centro del rango es ESPERAR; el límite opuesto 15m es el objetivo paper. Las líneas en pantalla son SOLO VISUALES salvo que el diario confirme la operación. ¿Explico los indicadores?",
    agents: "Aquí están los agentes A1-A9 y los roles de vigilancia A9 Sentinel. Solo apoyan, con trade_permission=false — reportan evidencia con etiquetas VERIFICADO / ESTIMADO / RETRASADO / NO VERIFICABLE; ninguno puede operar. ¿Seguimos con Oversight?",
    oversight: "Aquí está Connect Oversight — los protectores del Command Center. Registros de solo lectura de la actividad de los agentes; ahí no hay controles de operación. ¿Seguimos con los agentes o el diario?",
    journal: "Aquí está el diario paper y el área de posición. Los números del diario son la verdad — las líneas en la gráfica no son operaciones. Solo paper: 1 MNQ, $369 de riesgo máximo planificado, $600 de pérdida diaria máxima. ¿Límites de riesgo o resumen de hoy?",
    risk: "Aquí está el área de riesgo y ejecución. Solo paper, bróker desconectado: 1 MNQ, $369 de riesgo máximo planificado por operación con comisiones y deslizamiento, $600 de pérdida diaria máxima, el stop nunca se amplía. Comando solo prepara una tarjeta de entrenamiento para tu confirmación explícita. ¿Seguimos con el diario?",
    feed: "Aquí está la gráfica y la cinta. El feed es RETRASADO y suministrado, no datos CME en tiempo real — cada precio lleva esa etiqueta, y cinta vieja significa ESPERAR, nunca perseguir. ¿Indicadores o DOM?",
    external: "Aquí está la Integración de IA Externa — consulta a ChatGPT, Grok y Copilot con un paquete de contexto aprobado, con hora y sin secretos. Ninguna IA externa puede autorizar despliegues, configuración, anulaciones ni operaciones. ¿Seguimos con Oversight?",
    enforcer: "Ese soy yo — EL EJECUTOR, solo paper. Enseña, Vigila o Comando: pregunta natural, o di muéstrame los indicadores, el DOM, los agentes. ¿Qué miramos?",
    clarify: "Puedo llevarte a: indicadores, DOM, gráficas, agentes, Oversight, diario, riesgo, feed o IA Externa. ¿Cuál — di por ejemplo muéstrame los indicadores?",
    notFound: "No encontré esa sección en esta vista, así que no fingiré que la resalté. La respuesta sigue en pie; prueba la pestaña Chart o pídeme que lo explique aquí.",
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
