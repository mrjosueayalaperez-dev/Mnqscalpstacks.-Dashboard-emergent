/**
 * THE ENFORCER (dashboard intelligence) copy + client SCRIPTED/CONTEXT fallback
 * (founder two-intelligences, Dec 19, 2026).
 *
 * Primary path is POST /api/trader-intelligence/chat (auth, rate-
 * limited, AI only from keys already in the backend env). Until the
 * backend deploy lands — or whenever AI is unavailable — the panel
 * composes this deterministic answer from the SAME real read
 * surfaces (agent-context, gamma-context, operator/state,
 * paper-bridge/journal) and labels it SCRIPTED/CONTEXT. It never
 * invents prices, signals, or agent records: missing stays missing.
 *
 * CommonJS so node --test loads it exactly as the app bundles it
 * (same convention as domLadder.js).
 */

const MODES = ["summary", "research", "tour", "moment", "teach", "command"];

const {
  wantsDetails,
  classifyIntent,
  offerLine,
  firstSentence,
  spokenSummary,
  ASK_ANYTHING,
  suggestionChips,
} = require("./conversationFocus");

// Any-question (founder Dec 20): chips rotate daily and are only
// suggestions — free voice/text in EN/ES is the real interface.
const CHIP_SEED = new Date().getDate();

const TEACHER_URL =
  "https://mrjosueayalaperez-dev.github.io/Mnqscalpstacks.-UNIVERSITY/";

const COPY = {
  en: {
    traderSlot: "THE ENFORCER",
    teacherSlot: "TEACHER",
    title: "THE ENFORCER",
    subtitle: "Three intelligences, one Enforcer: TEACH · WATCH · COMMAND — Teacher stays separate in University",
    paperOnly: "PAPER / EDUCATION ONLY · NO TRADE PERMISSION",
    modes: {
      summary: "Summary",
      research: "Research",
      tour: "Tour",
      moment: "Moment",
      teach: "Teach",
      command: "Command",
    },
    roles: {
      teach: "1 · TEACH",
      watch: "2 · WATCH",
      command: "3 · COMMAND",
    },
    roleNotes: {
      teach: "School intelligence: deep lessons applied to this dashboard and your paper trades. The TEACHER avatar teaches separately in M&Q University.",
      watch: "Dashboard/market watch + research: agents, gamma, feed truth, journal, risk and Oversight — evidence, labels and disagreement, no directional call.",
      command: "Search / buy / sell desk: search returns research evidence; buy/sell only prepares a 1 MNQ paper/training card. Explicit confirmation required — no broker, no Apex, no live money.",
    },
    roleChips: {
      teach: suggestionChips("en", "teach", CHIP_SEED),
      watch: suggestionChips("en", "watch", CHIP_SEED),
      command: suggestionChips("en", "command", CHIP_SEED),
    },
    askAnything: ASK_ANYTHING.en,
    rolePlaceholders: {
      teach: "Ask me anything — a lesson, a concept, why WAIT…",
      watch: "Ask me anything — market, agents, feed, risk, journal…",
      command: "Ask me anything, or say: buy 1 MNQ paper stop 40 target 120…",
    },
    placeholder: "Ask me anything (EN/ES), or say: buy 1 MNQ paper stop 40 target 120…",
    ask: "Ask",
    thinking: "Reading agent context…",
    speak: "Speak answer",
    stopSpeak: "Stop",
    voice: "Voice question",
    listening: "Listening…",
    teacherNote:
      "Teacher slot (education-only): M&Q University lessons — no journal, operator, or trade data. The teacher avatar below keeps its sway; THE ENFORCER answers read-only (name only — no execution authority) from dashboard agent data.",
    teacherOpen: "Open University",
    disclaimer:
      "Education and paper practice only — not financial advice, not a trade signal, and no live order can be placed from here. Command can record only a confirmed 1 MNQ paper/training entry in your isolated ledger. Real money only behind separate written gates. Apex evaluations stay manual-only.",
    unavailable:
      "Backend context unavailable right now — nothing invented. Check the Agent Context panel and try again.",
    sourceScripted: "SCRIPTED/CONTEXT",
    next: "Next",
    back: "Back",
    step: "Step",
    of: "of",
    walkLive: "What is happening right now",
    autoSpeak: "Auto-speak answers",
    voiceUnsupported:
      "Voice input is not supported in this browser — type your question, or use Chrome/Android. I can still speak answers aloud.",
    voiceError: "I did not catch that — tap the microphone and try again, or type it.",
    you: "You",
    enforcer: "THE ENFORCER",
    exitWalk: "Exit tour",
    restartWalk: "Restart",
    repeatStep: "Repeat",
    walkVoiceHint: "Say: next · back · repeat · stop — or ask me anything",
    walkShowing: "Showing you this section",
    avatarName: "THE ENFORCER",
    avatarRole: "Three-in-one: Teach · Watch · Command",
    statusIdle: "Ready — ask me anything by voice or text (EN/ES); chips are only suggestions",
    statusListening: "Listening…",
    statusThinking: "Reading the dashboard…",
    statusSpeaking: "Speaking…",
    statusConfirm: "Waiting for your explicit confirmation",
    commandTitle: "Confirm paper/training command",
    commandPaper: "PAPER/TRAINING ONLY · 1 MNQ · NO BROKER · NO APEX · NO LIVE MONEY",
    commandConfirm: "Confirm paper command",
    commandCancel: "Cancel",
    commandStopTicks: "Stop (ticks)",
    commandTargetTicks: "Target (ticks)",
    commandPlannedRisk: "Planned risk",
    commandSayConfirm: "Or say/type: confirm paper — or cancel.",
    commandSent: "Paper/training command recorded in your isolated training ledger. No broker order was placed.",
    commandCancelled: "Command cancelled — nothing was sent.",
    commandBlocked: "Confirmation blocked by the risk checks above — nothing was sent.",
    commandFailed: "Training command was not recorded",
    deeperNote: "Deeper than Teacher, three roles under one avatar: TEACH the lesson, WATCH the dashboard/market with research, COMMAND search/buy/sell on paper only. Teacher stays education-only in University.",
    walkAskStep: "Ask about this step:",
  },
  es: {
    traderSlot: "EL EJECUTOR",
    teacherSlot: "TEACHER",
    title: "EL EJECUTOR",
    subtitle: "Tres inteligencias, un Ejecutor: ENSEÑA · VIGILA · COMANDO — Teacher sigue separado en University",
    paperOnly: "SOLO PAPER / EDUCACIÓN · SIN PERMISO PARA OPERAR",
    modes: {
      summary: "Resumen",
      research: "Investigación",
      tour: "Recorrido",
      moment: "Momento",
      teach: "Enseña",
      command: "Comando",
    },
    roles: {
      teach: "1 · ENSEÑA",
      watch: "2 · VIGILA",
      command: "3 · COMANDO",
    },
    roleNotes: {
      teach: "Inteligencia de escuela: lecciones profundas aplicadas a este panel y a tus operaciones paper. El avatar TEACHER enseña por separado en M&Q University.",
      watch: "Vigilancia del panel/mercado + investigación: agentes, gamma, verdad del feed, diario, riesgo y Oversight — evidencia, etiquetas y desacuerdo, sin llamada direccional.",
      command: "Mesa de buscar / comprar / vender: buscar devuelve evidencia de investigación; comprar/vender solo prepara una tarjeta paper/entrenamiento de 1 MNQ. Confirmación explícita requerida — sin bróker, sin Apex, sin dinero real.",
    },
    roleChips: {
      teach: suggestionChips("es", "teach", CHIP_SEED),
      watch: suggestionChips("es", "watch", CHIP_SEED),
      command: suggestionChips("es", "command", CHIP_SEED),
    },
    askAnything: ASK_ANYTHING.es,
    rolePlaceholders: {
      teach: "Pregúntame lo que sea — una lección, un concepto, por qué ESPERAR…",
      watch: "Pregúntame lo que sea — mercado, agentes, feed, riesgo, diario…",
      command: "Pregúntame lo que sea, o di: compra 1 MNQ paper stop 40 objetivo 120…",
    },
    placeholder: "Pregúntame lo que sea (EN/ES), o di: compra 1 MNQ paper stop 40 objetivo 120…",
    ask: "Preguntar",
    thinking: "Leyendo el contexto de agentes…",
    speak: "Escuchar respuesta",
    stopSpeak: "Detener",
    voice: "Pregunta por voz",
    listening: "Escuchando…",
    teacherNote:
      "Espacio Teacher (solo educación): lecciones de M&Q University — sin datos de diario, operador ni operaciones. El avatar del maestro abajo conserva su balanceo; EL EJECUTOR responde en solo lectura (solo el nombre — sin autoridad de ejecución) desde los datos de agentes del panel.",
    teacherOpen: "Abrir University",
    disclaimer:
      "Solo educación y práctica paper — no es asesoramiento financiero, no es una señal de operación y desde aquí no se puede colocar ninguna orden real. Comando solo puede registrar una entrada paper/entrenamiento confirmada de 1 MNQ en tu libro aislado. Dinero real solo detrás de puertas escritas separadas. Las evaluaciones Apex siguen solo manuales.",
    unavailable:
      "Contexto del backend no disponible ahora — nada inventado. Revisa el panel de Contexto de Agentes e inténtalo de nuevo.",
    sourceScripted: "SCRIPTED/CONTEXT",
    next: "Siguiente",
    back: "Atrás",
    step: "Paso",
    of: "de",
    walkLive: "Qué está pasando ahora mismo",
    autoSpeak: "Leer respuestas en voz alta",
    voiceUnsupported:
      "La entrada por voz no es compatible con este navegador — escribe tu pregunta o usa Chrome/Android. Aún puedo leer las respuestas en voz alta.",
    voiceError: "No lo capté — toca el micrófono e inténtalo de nuevo, o escríbelo.",
    you: "Tú",
    enforcer: "EL EJECUTOR",
    exitWalk: "Salir del recorrido",
    restartWalk: "Reiniciar",
    repeatStep: "Repetir",
    walkVoiceHint: "Di: siguiente · atrás · repetir · detener — o pregúntame lo que sea",
    walkShowing: "Te muestro esta sección",
    avatarName: "EL EJECUTOR",
    avatarRole: "Tres en uno: Enseña · Vigila · Comando",
    statusIdle: "Listo — pregúntame lo que sea por voz o texto (EN/ES); los botones son solo sugerencias",
    statusListening: "Escuchando…",
    statusThinking: "Leyendo el panel…",
    statusSpeaking: "Hablando…",
    statusConfirm: "Esperando tu confirmación explícita",
    commandTitle: "Confirmar comando paper/entrenamiento",
    commandPaper: "SOLO PAPER/ENTRENAMIENTO · 1 MNQ · SIN BRÓKER · SIN APEX · SIN DINERO REAL",
    commandConfirm: "Confirmar comando paper",
    commandCancel: "Cancelar",
    commandStopTicks: "Stop (ticks)",
    commandTargetTicks: "Objetivo (ticks)",
    commandPlannedRisk: "Riesgo planificado",
    commandSayConfirm: "O di/escribe: confirmo paper — o cancela.",
    commandSent: "Comando paper/entrenamiento registrado en tu libro aislado de entrenamiento. No se colocó ninguna orden con un bróker.",
    commandCancelled: "Comando cancelado — no se envió nada.",
    commandBlocked: "Confirmación bloqueada por las verificaciones de riesgo — no se envió nada.",
    commandFailed: "El comando de entrenamiento no se registró",
    deeperNote: "Más profundo que Teacher, tres roles bajo un avatar: ENSEÑA la lección, VIGILA el panel/mercado con investigación, COMANDO buscar/comprar/vender solo paper. Teacher sigue solo educación en University.",
    walkAskStep: "Pregunta sobre este paso:",
  },
};

function agentById(ctx, id) {
  return ((ctx && ctx.agents) || []).find((a) => a && a.agent_id === id) || {};
}

function directorLine(ctx, lang) {
  const a1 = agentById(ctx, "A1");
  const rec = (a1.records || [])[0] || {};
  return (
    (rec.summary && rec.summary[lang]) ||
    (lang === "es"
      ? "Resumen del Director no disponible en este ciclo."
      : "Director brief unavailable this cycle.")
  );
}

function agentLines(ctx, lang) {
  return ((ctx && ctx.agents) || []).map((a) => {
    const label = (a.label && a.label[lang]) || a.agent_id;
    const recs = lang === "es" ? "registros" : "records";
    return `• ${label}: ${a.status} (${a.record_count} ${recs})`;
  });
}

function gammaLine(gamma, ctx, lang) {
  const a6 = agentById(ctx, "A6");
  const rec = (a6.records || [])[(a6.records || []).length - 1] || {};
  const g = gamma && gamma.status && gamma.status !== "NO_DATA" ? gamma : rec;
  const status = g.classification || g.status;
  if (!status || status === "NO_DATA") {
    return lang === "es"
      ? "Gamma (A6, retrasado/de apoyo): NO_DATA en este ciclo — se declara, no se inventa."
      : "Gamma (A6, delayed/supporting): NO_DATA this cycle — stated, not invented.";
  }
  return (
    `Gamma (A6, delayed/supporting): spot=${g.spot ?? "—"} ` +
    `flip=${g.gamma_flip ?? "—"} call_wall=${g.call_wall ?? "—"} ` +
    `put_wall=${g.put_wall ?? "—"} as_of=${g.as_of || g.date || "—"}.`
  );
}

function operatorLine(operator, lang) {
  if (!operator || typeof operator !== "object") {
    return lang === "es"
      ? "Estado del operador: no disponible."
      : "Operator state: unavailable.";
  }
  const pos = operator.position || {};
  const conn = (operator.connection && operator.connection.status) || "—";
  return lang === "es"
    ? `Operador paper: conexión=${conn} posición=${pos.side || "FLAT"} ` +
        `qty=${pos.qty ?? 0} P&L diario=$${operator.daily_pnl ?? "—"} ` +
        `kill_switch=${Boolean(operator.kill_switch)} ` +
        `automatización_pausada=${Boolean(operator.automation_paused)}.`
    : `Paper operator: connection=${conn} position=${pos.side || "FLAT"} ` +
        `qty=${pos.qty ?? 0} daily P&L=$${operator.daily_pnl ?? "—"} ` +
        `kill_switch=${Boolean(operator.kill_switch)} ` +
        `automation_paused=${Boolean(operator.automation_paused)}.`;
}

function journalLine(journal, lang) {
  const entries =
    (journal && journal.journal && journal.journal.entries) ||
    (journal && journal.entries) ||
    [];
  if (!entries.length) {
    return lang === "es"
      ? "Diario paper: sin entradas recientes legibles."
      : "Paper journal: no recent entries readable.";
  }
  const kinds = entries
    .slice(-5)
    .map((e) => e.kind || e.event || "?")
    .join(", ");
  return lang === "es"
    ? `Diario paper, entradas recientes: ${kinds}.`
    : `Paper journal, latest entries: ${kinds}.`;
}

const TOUR = {
  en: [
    "Dashboard tour (paper Command Center):",
    "• Execution strip + chart switcher (Standard / Footprint / Delta / Volume Profile / DOM). DOM is an ESTIMATED tape ladder, not true depth.",
    "• MNQ Terminal 1m → 5m → 15m (founder TradingView layout): indicator panel toggles red VWAP, white EMA21, blue EMA8, orange last price, ESTIMATED volume bubbles (not BigTrades, SIGNAL view), volume; RSI OFF. Honest DELAYED/STALE feed label.",
    "• Agent Context: A1 Director over A2–A9 evidence. Supporting only — no agent grants trade permission.",
    "• THE ENFORCER (this panel, read-only — name only, no execution authority): summary/research/tour/moment from agent, gamma, journal and operator context. Teacher slot: University lessons; the avatar below keeps its sway.",
    "• Checklist/journal/More Tools: discipline and review. Paper now; real money only behind separate written gates; Apex manual-only.",
  ],
  es: [
    "Recorrido del panel (Command Center paper):",
    "• Franja de ejecución + selector de gráfico (Standard / Footprint / Delta / Volume Profile / DOM). El DOM es cinta ESTIMADA, no profundidad real.",
    "• Terminal MNQ 1m → 5m → 15m (layout TradingView del fundador): panel de indicadores con VWAP rojo, EMA21 blanca, EMA8 azul, último precio naranja, burbujas de volumen ESTIMADAS (no BigTrades, vista SIGNAL), volumen; RSI OFF. Etiqueta honesta DELAYED/STALE.",
    "• Contexto de Agentes: Director A1 sobre la evidencia A2–A9. Solo apoyo — ningún agente otorga permiso para operar.",
    "• EL EJECUTOR (este panel, solo lectura — solo el nombre, sin autoridad de ejecución): resumen/investigación/recorrido/momento desde agentes, gamma, diario y operador. Espacio Teacher: lecciones de University; el avatar abajo conserva su balanceo.",
    "• Checklist/diario/Más Herramientas: disciplina y revisión. Paper ahora; dinero real solo detrás de puertas escritas separadas; Apex solo manual.",
  ],
};



/**
 * Conversational walkthrough (founder Dec 19, 2026): THE ENFORCER
 * walks traders step by step through what is happening on the
 * dashboard. Step 1 is grounded in live context (liveNowLine);
 * the rest explain each surface honestly. EN/ES parity.
 */
const WALKTHROUGH = {
  en: [
    {
      title: "Welcome — I walk with you",
      body: "I am THE ENFORCER, the dashboard intelligence (read-only — the name grants no execution authority). Ask me anything by voice or text: what is happening, why WAIT, what an agent sees, what a panel means. Above this step is the live picture right now. Tap Next and I will walk you through every surface.",
    },
    {
      title: "The three charts + indicators",
      body: "MNQ Terminal stacks 1m ENTRY on top, 5m in the middle, 15m RANGE at the bottom — the founder TradingView layout. Red line is VWAP (location), white is EMA21 (the spine), blue is EMA8 (fast EMA), orange is last price. The indicator panel toggles VWAP, EMA21, EMA8, PRICE, EST BUBBLES and VOLUME; RSI stays OFF. Bubbles are ESTIMATED from bar volume, not BigTrades tick prints, and the feed label honestly says DELAYED or STALE — never live unless a licensed tape is connected.",
    },
    {
      title: "Footprint, Delta, Volume Profile, DOM",
      body: "The blue two-squares switcher changes the chart view: Standard, Footprint, Delta, Volume Profile, DOM. All of these are ESTIMATED from the delayed tape — the DOM ladder is not true depth. Entry/stop/TP1/TP2 lines marked DISPLAY-ONLY are a legacy signal display, not a journal trade; real Strategy B paper trades have one stop and one target in the journal.",
    },
    {
      title: "The eight agents (A1–A9)",
      body: "Agent Context is the evidence room: A1 Director briefs over A2 feed truth, A3 DOM estimate, A4 footprint/delta, A5 volume bubbles, A6 gamma (delayed, supporting), A7 cross-market, A8 validation/discrepancies, A9 risk sentinel. Every agent is supporting-only — none grants trade permission, and disagreements are shown, not hidden.",
    },
    {
      title: "MNQ AI Connect Oversight",
      body: "Connect Oversight is the governance section: system health, agent registry and assignments, progress, trades and journal records, discrepancies, and the audit trail. Connect observes, verifies and reports — it cannot place orders, change risk, or arm automation. You retain authority.",
    },
    {
      title: "Paper engine, journal and risk",
      body: "Strategy B paper: 1 MNQ, $369 maximum planned risk per trade including fees, $600 daily max loss, stop never widened to fit the cap, target at the opposite 15m range boundary, mid-range means WAIT. The journal records every decision; the operator strip shows flat or position, daily P&L, paused/armed and risk approval. Paper now — real money only behind separate written gates, Apex manual-only.",
    },
    {
      title: "Teacher + Enforcer — ask me anything",
      body: "Two avatars, Teacher separate, Enforcer three-in-one: TEACHER teaches lessons in M&Q University (education-only, avatar below keeps its sway); THE ENFORCER — the emerald/gold character in this dock — is 1 TEACH, 2 WATCH, 3 COMMAND here, in English or Spanish, by voice or text. Tell me 'buy 1 MNQ paper' and COMMAND prepares a training card for your explicit confirmation — never a live order. Knowledge is the legacy — we don't chase burning candles.",
    },
  ],
  es: [
    {
      title: "Bienvenido — camino contigo",
      body: "Soy EL EJECUTOR, la inteligencia del panel (solo lectura — el nombre no da autoridad de ejecución). Pregúntame lo que sea por voz o texto: qué está pasando, por qué ESPERAR, qué ve un agente, qué significa un panel. Arriba de este paso está la foto en vivo ahora mismo. Toca Siguiente y te guío por cada superficie.",
    },
    {
      title: "Los tres gráficos + indicadores",
      body: "La Terminal MNQ apila 1m ENTRADA arriba, 5m en el medio, 15m RANGO abajo — el layout TradingView del fundador. La línea roja es VWAP (ubicación), la blanca EMA21 (la columna), la azul EMA8 (EMA rápida), la naranja el último precio. El panel de indicadores activa VWAP, EMA21, EMA8, PRECIO, BURBUJAS EST y VOLUMEN; el RSI queda OFF. Las burbujas son ESTIMADAS desde el volumen de la vela, no impresiones BigTrades, y la etiqueta del feed dice honestamente DELAYED o STALE — nunca en vivo salvo cinta licenciada conectada.",
    },
    {
      title: "Footprint, Delta, Volume Profile, DOM",
      body: "El selector azul de dos cuadrados cambia la vista: Standard, Footprint, Delta, Volume Profile, DOM. Todo es ESTIMADO desde la cinta retrasada — la escalera DOM no es profundidad real. Las líneas entrada/stop/TP1/TP2 marcadas DISPLAY-ONLY son una señal heredada de visualización, no una operación del diario; las operaciones paper reales de la Estrategia B tienen un stop y un objetivo en el diario.",
    },
    {
      title: "Los ocho agentes (A1–A9)",
      body: "El Contexto de Agentes es la sala de evidencia: el Director A1 resume sobre A2 verdad del feed, A3 DOM estimado, A4 footprint/delta, A5 burbujas de volumen, A6 gamma (retrasado, de apoyo), A7 entre mercados, A8 validación/discrepancias, A9 centinela de riesgo. Cada agente es solo de apoyo — ninguno otorga permiso para operar, y los desacuerdos se muestran, no se esconden.",
    },
    {
      title: "Supervisión MNQ AI Connect",
      body: "Connect Oversight es la sección de gobernanza: salud del sistema, registro y asignaciones de agentes, progreso, operaciones y diario, discrepancias y auditoría. Connect observa, verifica e informa — no puede colocar órdenes, cambiar el riesgo ni armar la automatización. Tú conservas la autoridad.",
    },
    {
      title: "Motor paper, diario y riesgo",
      body: "Estrategia B paper: 1 MNQ, $369 de riesgo máximo planificado por operación incluyendo comisiones, $600 de pérdida diaria máxima, el stop nunca se amplía para caber en el límite, objetivo en el límite opuesto del rango 15m, centro del rango significa ESPERAR. El diario registra cada decisión; la franja del operador muestra plano o posición, P&L diario, pausado/armado y aprobación de riesgo. Paper ahora — dinero real solo detrás de puertas escritas separadas, Apex solo manual.",
    },
    {
      title: "Teacher + Ejecutor — pregúntame lo que sea",
      body: "Dos avatares, Teacher separado, Ejecutor tres en uno: TEACHER enseña lecciones en M&Q University (solo educación, el avatar abajo conserva su balanceo); EL EJECUTOR — el personaje esmeralda/dorado de este panel — es 1 ENSEÑA, 2 VIGILA, 3 COMANDO aquí, en inglés o español, por voz o texto. Dime 'compra 1 MNQ paper' y COMANDO prepara una tarjeta de entrenamiento para tu confirmación explícita — nunca una orden real. El conocimiento es el legado — no perseguimos velas encendidas.",
    },
  ],
};

function feedLine(ctx, lang) {
  const a2 = agentById(ctx, "A2");
  const rec = (a2.records || [])[0] || {};
  const obs = rec.observation || {};
  if (!a2.status) {
    return lang === "es"
      ? "Feed (A2): estado no disponible en este ciclo."
      : "Feed (A2): status unavailable this cycle.";
  }
  const last = obs.last_bar_time_et || "—";
  return lang === "es"
    ? `Feed (A2): ${a2.status} · última vela ${last} ET · fuente ${rec.data_source || "—"} (${rec.data_label || "DELAYED"}).`
    : `Feed (A2): ${a2.status} · last bar ${last} ET · source ${rec.data_source || "—"} (${rec.data_label || "DELAYED"}).`;
}


/**
 * Walkthrough v2 (founder Dec 19, 2026 — "new version"): each step
 * points at a real dashboard section (data-testid anchors, first
 * match wins, fallbacks for student/operator role views), carries
 * its own live-context line, suggested questions, and voice
 * commands (next/back/repeat/stop EN/ES). Highlighting/scrolling
 * lives in the component; this stays pure logic for node --test.
 */
const WALK_TARGETS = [
  ["live-terminal-chart", "trading-app"],
  ["indicator-panel", "live-terminal-chart"],
  ["dom-panel", "chart-mode-btn", "live-terminal-chart"],
  ["agent-context-panel"],
  ["connect-oversight"],
  ["execution-panel", "student-training-panel", "risk-enforcer-card"],
  ["trader-intelligence-dock"],
];

const WALK_CHIPS = {
  en: [
    ["What is happening?", "Why are we waiting?"],
    ["Explain VWAP, EMA21 and EMA8", "Are the bubbles real?"],
    ["Explain the DOM", "What is DISPLAY-ONLY?"],
    ["Which agents need attention?", "What does gamma say?"],
    ["What does Connect Oversight do?", "Can Connect trade?"],
    ["What are the risk limits?", "Are we flat or in a position?"],
    ["Teach me this trade setup", "Review my last paper trade", "Buy 1 MNQ paper stop 40 target 120"],
  ],
  es: [
    ["¿Qué está pasando?", "¿Por qué esperamos?"],
    ["Explica VWAP, EMA21 y EMA8", "¿Las burbujas son reales?"],
    ["Explica el DOM", "¿Qué es DISPLAY-ONLY?"],
    ["¿Qué agentes necesitan atención?", "¿Qué dice gamma?"],
    ["¿Qué hace Connect Oversight?", "¿Connect puede operar?"],
    ["¿Cuáles son los límites de riesgo?", "¿Estamos planos o en posición?"],
    ["Enséñame esta configuración", "Revisa mi última operación paper", "Compra 1 MNQ paper stop 40 objetivo 120"],
  ],
};

/** Per-step live line from real payload only; missing stays missing. */
function stepLiveLine(payload, lang, step) {
  const ctx = (payload && payload.agentContext) || null;
  switch (step) {
    case 0:
      return liveNowLine(payload, lang);
    case 1:
      return feedLine(ctx, lang);
    case 2:
      return lang === "es"
        ? "Etiqueta honesta: ESTIMADO desde la cinta retrasada — no profundidad real, no BigTrades."
        : "Honest label: ESTIMATED from the delayed tape — not true depth, not BigTrades.";
    case 3: {
      const lines = agentLines(ctx, lang);
      return lines.length
        ? lines.join("\n")
        : lang === "es"
          ? "Agentes: contexto no disponible en este ciclo."
          : "Agents: context unavailable this cycle.";
    }
    case 4:
      return directorLine(ctx, lang);
    case 5:
      return [operatorLine(payload && payload.operator, lang),
              journalLine(payload && payload.journal, lang)].join("\n");
    default:
      return gammaLine(payload && payload.gamma, ctx, lang);
  }
}

/** Voice/text tour commands EN/ES; null = treat as a question. */
function parseWalkCommand(text) {
  const q = String(text || "").trim().toLowerCase().replace(/[.!¡!¿?]+$/g, "");
  if (/^(next|continue|go on|siguiente|continúa|continua|seguir)$/.test(q)) return "next";
  if (/^(back|previous|go back|atrás|atras|anterior|volver)$/.test(q)) return "back";
  if (/^(repeat|again|say it again|repetir|otra vez|repítelo|repitelo)$/.test(q)) return "repeat";
  if (/^(stop|exit|end|done|detener|salir|terminar|fin)$/.test(q)) return "stop";
  return null;
}

/** Live "what is happening" lines from real payload only. */
function liveNowLine(payload, lang) {
  const ctx = (payload && payload.agentContext) || null;
  return [
    directorLine(ctx, lang),
    feedLine(ctx, lang),
    gammaLine(payload && payload.gamma, ctx, lang),
    operatorLine(payload && payload.operator, lang),
    journalLine(payload && payload.journal, lang),
  ].join("\n");
}

/** Spoken answer: concise direct-first summary (~2-4 sentences),
 * labels/sources/disclaimer stripped — never the whole dump aloud
 * (founder Dec 20). Kept name for existing callers/tests. */
function cleanForSpeech(text, lang, question) {
  return spokenSummary(text, lang, { question });
}

const EXECUTION_RE =
  /\b(place|submit|route|execute|arm|flatten|close|cancel|buy|sell|long|short|enter|exit)\b[^.?!]{0,40}\b(order|trade|position|mnq|contract|long|short)\b|\b(buy|sell)\s+\d|\b(coloca|colocar|ejecuta|ejecutar|arma|armar|cierra|cerrar|cancela|cancelar|compra|comprar|vende|vender|abre|abrir)\b[^.?!]{0,40}\b(orden|operaci\u00f3n|posici\u00f3n|mnq|contrato|largo|corto)\b/i;

function isExecutionRequest(question) {
  return EXECUTION_RE.test(String(question || ""));
}

function sourcesLine(payload, lang) {
  const ctx = (payload && payload.agentContext) || null;
  const gamma = (payload && payload.gamma) || null;
  const a6 = agentById(ctx, "A6");
  const a6rec = (a6.records || [])[(a6.records || []).length - 1] || {};
  const gammaAsOf =
    (gamma && (gamma.as_of || gamma.date)) || a6rec.as_of || a6rec.date || null;
  const avail = (v) =>
    v ? (lang === "es" ? "disponible" : "available")
      : (lang === "es" ? "NO DISPONIBLE" : "UNAVAILABLE");
  const labels =
    "DELAYED feed \u00b7 ESTIMATED DOM/footprint/bubbles \u00b7 " +
    "UNVERIFIABLE/NO_DATA where agents state it \u00b7 SCRIPTED/CONTEXT fallback";
  return lang === "es"
    ? `Fuentes: agent-context A1\u2013A9 as_of=${(ctx && ctx.generated_at) || "NO DISPONIBLE"}; gamma A6 as_of=${gammaAsOf || "NO_DATA"}; operator/state ${avail(payload && payload.operator)}; diario paper ${avail(payload && payload.journal)}. Etiquetas: ${labels}. Solo lectura \u2014 sin herramientas de escritura.`
    : `Sources: agent-context A1\u2013A9 as_of=${(ctx && ctx.generated_at) || "UNAVAILABLE"}; gamma A6 as_of=${gammaAsOf || "NO_DATA"}; operator/state ${avail(payload && payload.operator)}; paper journal ${avail(payload && payload.journal)}. Labels: ${labels}. Read-only \u2014 no write tools.`;
}

/**
 * Build the labeled fallback answer.
 * payload: { agentContext, gamma, operator, journal } — any may be null.
 *
 * Conversation focus (founder Dec 20): a specific question gets a
 * direct, on-topic answer first (2-3 sentences + one follow-up
 * offer) in EN/ES — no research/journal/gamma/record dump unless
 * that topic was asked, or details were requested. Explicit mode
 * presses (Summary/Research/Tour/Teach/Command with no specific
 * question) keep their grounded composition, direct line first;
 * speech is always the concise spokenSummary.
 */
// V3 (Dec 22): COMPLIANT/OK_DELAYED are healthy (v2 listed them);
// silent agents (0 records) and unratified thresholds DO need
// attention even when status reads OK (the A5 case).
function attentionAgents(ctx) {
  return ((ctx && ctx.agents) || []).filter((a) => {
    const st = String(a.status).toUpperCase();
    return !["OK", "READY", "ESTIMATED", "COMPLIANT", "OK_DELAYED"].includes(st)
      || !a.record_count
      || a.thresholds_status === "PROPOSED_UNRATIFIED";
  });
}

function agentEvidenceLine(a, lang) {
  const es = lang === "es";
  const label = (a.label && a.label[lang]) || a.agent_id;
  const cls = Object.entries(a.classifications || {})
    .map(([k, v]) => `${k}×${v}`).join(", ")
    || (es ? "sin clasificaciones" : "no classifications");
  let line = es
    ? `• ${label}: estado ${a.status}, ${a.record_count} registros (${cls})`
    : `• ${label}: status ${a.status}, ${a.record_count} records (${cls})`;
  if (!a.record_count) line += es ? " — SILENCIOSO este ciclo" : " — SILENT this cycle";
  if (a.thresholds_status === "PROPOSED_UNRATIFIED") {
    line += es ? "; umbrales PROPUESTOS sin ratificar" : "; thresholds PROPOSED, unratified";
  }
  const detail = a.discrepancy_detail || {};
  if (detail.by_check) {
    line += es ? `; discrepancias por chequeo ${JSON.stringify(detail.by_check)}`
               : `; discrepancies by check ${JSON.stringify(detail.by_check)}`;
  }
  if (a.note) line += ` — ${String(a.note).slice(0, 160)}`;
  return line;
}

function deepAttentionLines(ctx, lang) {
  const es = lang === "es";
  const att = attentionAgents(ctx);
  if (!att.length) {
    return [es
      ? "Revisé A1–A9 este ciclo: ningún agente necesita atención. Solo apoyo, trade_permission=false."
      : "I checked A1–A9 this cycle: no agent needs attention. Supporting-only, trade_permission=false."];
  }
  const ids = att.map((a) => a.agent_id).join(", ");
  return [
    es ? `Atención real este ciclo: ${ids}. El porqué, agente por agente:`
       : `Real attention this cycle: ${ids}. Here is why, agent by agent:`,
    ...att.map((a) => agentEvidenceLine(a, lang)),
    es ? "Nada de esto otorga permiso; con discrepancias o silencio, disciplina es ESPERAR en el límite 15m. ¿Profundizo en uno — di «explica A8»?"
       : "None of this grants permission; with discrepancies or silence, discipline is WAIT at the 15m boundary. Want me deeper on one — say 'explain A8'?",
  ];
}

function attentionLine(ctx, lang) {
  const att = attentionAgents(ctx);
  if (!att.length) {
    return lang === "es"
      ? "Ningún agente necesita atención en este ciclo."
      : "No agents need attention this cycle.";
  }
  const list = att.map((a) => `${a.agent_id}=${a.status}`).join(", ");
  return lang === "es"
    ? `Agentes que necesitan atención: ${list}.`
    : `Agents needing attention: ${list}.`;
}


const AGENT_ROLES = {
  A1: { en: "Director brief", es: "resumen del Director" },
  A2: { en: "feed truth", es: "verdad del feed" },
  A3: { en: "DOM estimate (ESTIMATED)", es: "DOM estimado (ESTIMATED)" },
  A4: { en: "footprint/delta estimate", es: "footprint/delta estimado" },
  A5: { en: "volume bubbles estimate", es: "burbujas de volumen estimadas" },
  A6: { en: "gamma, delayed/supporting", es: "gamma, retrasado/de apoyo" },
  A7: { en: "cross-market check", es: "chequeo entre mercados" },
  A8: { en: "validation/discrepancies", es: "validación/discrepancias" },
  A9: { en: "risk sentinel, WATCH_ONLY", es: "centinela de riesgo, WATCH_ONLY" },
};

/** Dashboard navigation: name the section and what it is for. */
function navigationSection(question, lang) {
  const q = String(question || "").toLowerCase();
  const es = lang === "es";
  const rows = [
    [/checklist/, es ? "El Checklist es disciplina antes de operar: ubicación, acuerdo, riesgo escrito — si una casilla falla, ESPERAR." : "The Checklist is pre-trade discipline: location, agreement, written risk — if one box fails, WAIT."],
    [/header|banner|encabezado/, es ? "El encabezado muestra identidad de sesión y la promesa de educación gratuita; el banner FREE es eso: gratis para estudiantes." : "The header shows session identity and the free-education promise; the FREE banner means free for students."],
    [/more tools|más herramientas|mas herramientas/, es ? "Más Herramientas agrupa utilidades de revisión; nada ahí coloca órdenes reales." : "More Tools groups review utilities; nothing there places live orders."],
    [/chart|gráfic|grafic/, es ? "Los gráficos van 1m ENTRADA arriba, 5m en el medio, 15m RANGO abajo: gatillo, acuerdo, límite." : "The charts stack 1m ENTRY on top, 5m middle, 15m RANGE bottom: trigger, agreement, boundary."],
    [/agent|agente/, es ? "Contexto de Agentes A1–A9 es la sala de evidencia, solo apoyo." : "Agent Context A1–A9 is the evidence room, supporting-only."],
    [/oversight|connect/, es ? "Connect Oversight es gobernanza de solo lectura: salud, registro, discrepancias, auditoría." : "Connect Oversight is read-only governance: health, registry, discrepancies, audit."],
    [/journal|diario/, es ? "El diario registra cada decisión paper; sus números son la verdad." : "The journal records every paper decision; its numbers are the truth."],
    [/risk|riesgo|execution|ejecución|ejecucion/, es ? "La franja de ejecución/riesgo muestra precio paper, señal y límites $369/$600; las líneas DISPLAY-ONLY no son operaciones." : "The execution/risk strip shows paper price, signal and $369/$600 caps; DISPLAY-ONLY lines are not trades."],
  ];
  for (const [re, line] of rows) if (re.test(q)) return line;
  return null;
}

/** Direct on-topic answer for one intent; only that topic's evidence. */
function intentAnswer(intent, question, payload, lang) {
  const ctx = (payload && payload.agentContext) || null;
  const es = lang === "es";
  const offer = offerLine(intent, lang);
  const noCtx = es
    ? "Sin contexto en vivo en este ciclo no invento números; esto es la regla firme."
    : "With no live context this cycle I invent no numbers; this is the firm rule.";
  switch (intent) {
    case "ema_cross":
      return [
        es
          ? "El cruce EMA: la EMA8 azul cruzando sobre la EMA21 blanca muestra dirección corta alcista, y cruzando bajo, bajista — contexto de dirección, nunca permiso para operar solo."
          : "The EMA cross: blue EMA8 crossing above white EMA21 shows short-term direction up, crossing below shows it down — direction context, never trade permission alone.",
        es
          ? "Se lee con ubicación: VWAP rojo y el límite del rango 15m mandan; centro del rango sigue siendo ESPERAR."
          : "Read it with location: red VWAP and the 15m range boundary rule; mid-range is still WAIT.",
        offer,
      ];
    case "indicators":
      return [
        es
          ? "Indicadores: VWAP rojo es ubicación de sesión, EMA21 blanca la columna de tendencia, EMA8 azul la línea rápida y naranja el último precio."
          : "Indicators: red VWAP is session location, white EMA21 the trend spine, blue EMA8 the fast line, orange last price.",
        es
          ? "Las burbujas son ESTIMADAS desde la cinta retrasada, no BigTrades; los indicadores apoyan las Seis Puertas, nunca dan permiso solos."
          : "Bubbles are ESTIMATED from the delayed tape, not BigTrades; indicators support the Six Gates, never give permission alone.",
        offer,
      ];
    case "agents_attention":
      return ctx ? deepAttentionLines(ctx, lang) : [noCtx, offer];
    case "agents":
      return ctx
        ? [es
            ? `Agentes A1–A9 reportando; ${attentionLine(ctx, lang).replace(/^Agentes que necesitan atención/, "necesitan atención")}`
            : `Agents A1–A9 reporting; ${attentionLine(ctx, lang).replace(/^Agents needing attention/, "needing attention").replace(/^No agents/, "no agents")}`,
           es ? "Evidencia de apoyo con etiquetas honestas; ningún agente otorga permiso para operar." : "Supporting evidence with honest labels; no agent grants trade permission.",
           offer]
        : [noCtx, offer];
    case "search_research":
      return ctx
        ? [es
            ? `Investigación MNQ (evidencia, no llamada direccional): ${firstSentence(directorLine(ctx, lang))}`
            : `MNQ research (evidence, not a directional call): ${firstSentence(directorLine(ctx, lang))}`,
           attentionLine(ctx, lang),
           es
            ? "Verifica frescura del feed y si el precio está en un límite 15m o en el centro (centro = ESPERAR) antes de confiar en el momento."
            : "Verify feed freshness and whether price is at a 15m boundary or mid-range (mid-range = WAIT) before trusting the moment.",
           offer]
        : [es
            ? "Buscar devuelve evidencia, no una orden — y sin contexto en vivo no invento una configuración."
            : "Search returns evidence, not an order — and with no live context I invent no setup.",
           offer];
    case "command_card":
      return [
        es
          ? "Puedo preparar una tarjeta paper/entrenamiento de 1 MNQ con verificaciones de riesgo visibles; nada se envía hasta que digas confirmo paper."
          : "I can prepare a 1 MNQ paper/training card with visible risk checks; nothing is sent until you say confirm paper.",
        es ? "Sin bróker, sin Apex, sin dinero real; $369 máximo y $600 diario." : "No broker, no Apex, no live money; $369 max and $600 daily.",
        offer,
      ];
    case "journal":
      return [
        journalLine(payload && payload.journal, lang),
        es
          ? "Los números del diario son la verdad; las líneas en pantalla son DISPLAY-ONLY, no operaciones."
          : "Journal numbers are the truth; screen lines are DISPLAY-ONLY, not trades.",
        offer,
      ];
    case "gamma":
      return [
        gammaLine(payload && payload.gamma, ctx, lang),
        es
          ? "Gamma es estructura retrasada de apoyo, no una señal; NO_DATA se declara, no se rellena."
          : "Gamma is delayed supporting structure, not a signal; NO_DATA is stated, never filled in.",
        offer,
      ];
    case "feed":
      return [
        feedLine(ctx, lang),
        es
          ? "La cinta es RETRASADA/suministrada, no CME en tiempo real; cinta vieja significa ESPERAR, nunca perseguir."
          : "The tape is DELAYED/supplied, not real-time CME; stale tape means WAIT, never a chase.",
        offer,
      ];
    case "dom":
      return [
        es
          ? "DOM/Footprint/Delta/Volume Profile son ESTIMADOS desde la cinta retrasada — el DOM no es profundidad real y las burbujas no son BigTrades."
          : "DOM/Footprint/Delta/Volume Profile are ESTIMATED from the delayed tape — DOM is not true depth and bubbles are not BigTrades.",
        es ? "Léelo como contexto de presión; las líneas DISPLAY-ONLY no son operaciones del diario." : "Read it as pressure context; DISPLAY-ONLY lines are not journal trades.",
        offer,
      ];
    case "oversight":
      return [
        es
          ? "Connect Oversight protege el Command Center: registros de solo lectura de actividad y comportamiento de agentes, discrepancias y auditoría."
          : "Connect Oversight protects the Command Center: read-only records of agent activity and behavior, discrepancies and audit trail.",
        es ? "Observa e informa — sin controles de operación, sin autoridad de operación." : "It observes and reports — no trading controls, no trading authority.",
        offer,
      ];
    case "risk":
      return [
        es
          ? "Riesgo paper Estrategia B: 1 MNQ, $369 máximo planificado por operación con comisiones, $600 pérdida diaria máxima, stop nunca ampliado para caber, objetivo en el límite opuesto del rango 15m."
          : "Strategy B paper risk: 1 MNQ, $369 max planned risk per trade including fees, $600 daily max loss, stop never widened to fit, target at the opposite 15m range boundary.",
        offer,
      ];
    case "position":
      return [operatorLine(payload && payload.operator, lang), offer];
    case "wait":
      return [
        ctx ? firstSentence(directorLine(ctx, lang)) : noCtx,
        es
          ? "ESPERAR disciplinado es seguir las reglas: centro del rango, conflicto de temporalidades, feed retrasado o riesgo fuera del límite."
          : "A disciplined WAIT is rule-following: mid-range, timeframe conflict, stale feed, or risk outside the cap.",
        offer,
      ];
    case "teach_topic":
      return [
        es
          ? "Enseñanza profunda de EL EJECUTOR (evidencia → interpretación → riesgo → lección): primero la evidencia, luego límite 15m o centro (centro = ESPERAR), después el chequeo de riesgo $369/$600."
          : "THE ENFORCER deep teaching (evidence → interpretation → risk → lesson): evidence first, then 15m boundary or mid-range (mid-range = WAIT), then the $369/$600 risk check.",
        es
          ? "Teacher enseña el concepto en University; yo lo aplico a este panel. Sin llamada direccional y sin permiso para operar."
          : "Teacher teaches the concept in University; I apply it to this dashboard. No directional call, no trade permission.",
        offer,
      ];
    case "university":
      return [
        es
          ? "M&Q University es el espacio TEACHER: lecciones gratuitas EN/ES y modo entrenamiento, solo educación, sin datos de operaciones."
          : "M&Q University is the TEACHER slot: free EN/ES lessons and training mode, education-only, no trade data.",
        offer,
      ];
    case "live_money":
      return [
        es
          ? "Paper ahora. Dinero real es un programa futuro detrás de puertas escritas separadas; Apex solo manual, sin IA."
          : "Paper now. Real money is a future program behind separate written gates; Apex manual-only, untouched by AI.",
        offer,
      ];
    case "help":
      return [
        es
          ? "Soy EL EJECUTOR, solo paper: 1 ENSEÑA, 2 VIGILA, 3 COMANDO, en inglés o español, por voz o texto."
          : "I am THE ENFORCER, paper only: 1 TEACH, 2 WATCH, 3 COMMAND, in English or Spanish, by voice or text.",
        ASK_ANYTHING[lang] || ASK_ANYTHING.en,
        offer,
      ];
    case "happening":
    case "charts":
      return ctx
        ? [firstSentence(directorLine(ctx, lang)), feedLine(ctx, lang), offer]
        : [noCtx, offer];
    case "greeting":
      return [
        es
          ? "Hola — soy EL EJECUTOR, solo paper. Pregúntame lo que sea: mercado, agentes, riesgo, una sección del panel o una lección."
          : "Hello — I am THE ENFORCER, paper only. Ask me anything: market, agents, risk, a dashboard section, or a lesson.",
        offer,
      ];
    case "followup_why":
      return [
        ctx ? firstSentence(directorLine(ctx, lang)) : noCtx,
        es
          ? "Esa es la evidencia detrás de mi última respuesta; si quieres, profundizo en una parte — feed, agentes o rango."
          : "That is the evidence behind my last answer; I can go deeper on one part — feed, agents, or range.",
        offer,
      ];
    case "navigation": {
      const sec = navigationSection(question, lang);
      return [
        sec || (es
          ? "El panel, en orden: gráficos 1m/5m/15m e indicadores arriba, agentes A1–A9 y Connect Oversight en el medio, riesgo/diario/entrenamiento abajo — y yo aquí para guiarte."
          : "The dashboard, in order: 1m/5m/15m charts and indicators up top, agents A1–A9 and Connect Oversight in the middle, risk/journal/training below — and me here to walk you through it."),
        es ? "Dime una sección y te la explico o te guío hasta ella." : "Name a section and I will explain it or walk you to it.",
        offer,
      ];
    }
    case "market_price":
      return [
        operatorLine(payload && payload.operator, lang),
        es
          ? "Solo cito precios presentes en el estado del operador; la cinta es DELAYED/suministrada, no CME en tiempo real, así que un precio viejo no se persigue."
          : "I only quote prices present in the operator state; the tape is DELAYED/supplied, not real-time CME, so a stale price is never chased.",
        offer,
      ];
    case "range_boundary":
      return [
        ctx ? firstSentence(directorLine(ctx, lang)) : noCtx,
        es
          ? "La regla del rango 15m: en un límite se estudia el plan paper; en el centro es ESPERAR, porque la recompensa es pobre y el stop no es claro."
          : "The 15m range rule: at a boundary a paper plan can be studied; mid-range is WAIT, because reward is poor and the stop is unclear.",
        offer,
      ];
    case "vwap":
      return [
        es
          ? "VWAP (línea roja) es ubicación de sesión: el precio promedio ponderado por volumen. Sobre VWAP sesga largo, bajo VWAP sesga corto — contexto, nunca permiso solo."
          : "VWAP (red line) is session location: the volume-weighted average price. Above VWAP leans long, below leans short — context, never permission alone.",
        es ? "Lejos del VWAP significa extendido: perseguir ahí rompe la disciplina." : "Far from VWAP means extended: chasing there breaks discipline.",
        offer,
      ];
    case "rsi":
      return [
        es
          ? "El RSI no se muestra por defecto en este panel — es el diseño del fundador: VWAP, EMA21 y EMA8 mandan la lectura."
          : "RSI is not shown by default on this dashboard — that is the founder layout: VWAP, EMA21 and EMA8 carry the read.",
        es ? "Como concepto mide impulso 0–100; aquí solo apoya, nunca decide." : "As a concept it measures momentum 0–100; here it would only support, never decide.",
        offer,
      ];
    case "bubbles_volume":
      return [
        es
          ? "Las burbujas de volumen son ESTIMADAS desde la cinta retrasada — no son BigTrades ni impresiones tick reales."
          : "The volume bubbles are ESTIMATED from the delayed tape — they are not BigTrades or real tick prints.",
        es ? "Léelas como presión de apoyo junto a ubicación y límite 15m, nunca como señal sola." : "Read them as supporting pressure beside location and the 15m boundary, never as a signal alone.",
        offer,
      ];
    case "agent_single": {
      const id = (String(question || "").toUpperCase().match(/\bA[1-9]\b/) || ["A1"])[0];
      const a = agentById(ctx, id);
      const role = (AGENT_ROLES[id] || {})[lang] || id;
      return [
        a && a.status
          ? (es ? `${id} (${role}): estado ${a.status}, ${a.record_count ?? "—"} registros este ciclo.` : `${id} (${role}): status ${a.status}, ${a.record_count ?? "—"} records this cycle.`)
          : (es ? `${id} es ${role}. Sin registro legible este ciclo — declarado, no inventado.` : `${id} is ${role}. No readable record this cycle — stated, not invented.`),
        es ? "Solo apoyo, trade_permission=false; ningún agente puede operar." : "Supporting-only, trade_permission=false; no agent can trade.",
        offer,
      ];
    }
    case "kill_switch":
      return [
        es
          ? "El kill switch detiene la automatización paper de inmediato: con él activo no hay entradas nuevas, y solo el fundador lo libera."
          : "The kill switch stops paper automation immediately: while it is on there are no new entries, and only the founder releases it.",
        operatorLine(payload && payload.operator, lang),
        offer,
      ];
    case "pnl":
      return [
        operatorLine(payload && payload.operator, lang),
        es ? "Ese P&L es paper y sale del estado del operador; el diario es la verdad detrás del número." : "That P&L is paper and comes from the operator state; the journal is the truth behind the number.",
        offer,
      ];
    case "rejections":
      return [
        journalLine(payload && payload.journal, lang),
        es
          ? "Un rechazo es la regla trabajando: centro del rango, desacuerdo 15m/5m/1m, feed retrasado o riesgo fuera de $369 — cada rechazo debe llevar su razón en el diario."
          : "A rejection is the rule working: mid-range, 15m/5m/1m disagreement, stale feed, or risk outside $369 — every rejection should carry its reason in the journal.",
        offer,
      ];
    case "exits":
      return [
        journalLine(payload && payload.journal, lang),
        es
          ? "Salidas paper: stop, objetivo en el límite opuesto 15m, o cierre por hora de sesión — lo que el diario registre es la verdad; las líneas en pantalla son DISPLAY-ONLY."
          : "Paper exits: stop, target at the opposite 15m boundary, or session-time flatten — whatever the journal records is the truth; screen lines are DISPLAY-ONLY.",
        offer,
      ];
    case "strategy_a":
      return [
        es
          ? "Estrategia A, las Seis Puertas (atendida, manual): 1 ubicación en zona central S/R, 2 actividad, 3 cierre de vela, 4 retest sin perseguir, 5 alineación 15m→5m→1m con EMA21 y VWAP de acuerdo, 6 riesgo dentro del límite."
          : "Strategy A, the Six Gates (attended, manual): 1 location at a center S/R zone, 2 activity, 3 candle close, 4 retest/no-chase, 5 alignment 15m→5m→1m with EMA21 and VWAP agreeing, 6 risk inside the cap.",
        es ? "Si una puerta falla, es ESPERAR — las seis o ninguna." : "If one gate fails, it is WAIT — all six or none.",
        offer,
      ];
    case "strategy_b":
      return [
        es
          ? "Estrategia B (paper automatizada): límite del rango 15m + vela envolvente con acuerdo 15m/5m/1m, 1 MNQ, $369 máximo, $600 diario, objetivo en el límite opuesto; centro = ESPERAR."
          : "Strategy B (automated paper): 15m range boundary + engulfing candle with 15m/5m/1m agreement, 1 MNQ, $369 max, $600 daily, target at the opposite boundary; mid-range = WAIT.",
        es ? "La ruptura fuerte más allá del límite se puede estudiar; sobre-extendido es ESPERAR, nunca perseguir." : "A strong breakout beyond the boundary can be studied; over-extended is WAIT, never a chase.",
        offer,
      ];
    case "session_times":
      return [
        es
          ? "Sesión paper (ET): día, última entrada 3:15 PM y cierre 3:30 PM; noche desde 6:00 PM, última entrada 3:45 AM y cierre 4:00 AM."
          : "Paper session (ET): day last entry 3:15 PM, flatten 3:30 PM; evening from 6:00 PM, last entry 3:45 AM, flatten 4:00 AM.",
        es ? "Fuera de esas ventanas no hay entradas nuevas — disciplina de reloj." : "Outside those windows there are no new entries — clock discipline.",
        offer,
      ];
    case "external_ai":
      return [
        es
          ? "La IA externa (ChatGPT/Grok/Copilot) es consulta independiente con un paquete de contexto aprobado, con hora y sin secretos."
          : "External AI (ChatGPT/Grok/Copilot) is independent consultation with an approved, timestamped, secrets-free context package.",
        es ? "Ninguna IA externa puede autorizar despliegues, configuración ni operaciones." : "No external AI can authorize deploys, config, or trades.",
        offer,
      ];
    case "training":
      return [
        es
          ? "El entrenamiento/simulador es práctica paper aislada: estudias la configuración, preparas la tarjeta de 1 MNQ y solo tu confirmo paper la registra."
          : "Training/simulator is isolated paper practice: study the setup, prepare the 1 MNQ card, and only your confirm paper records it.",
        es ? "Sin bróker, sin Apex, sin dinero real — proceso primero." : "No broker, no Apex, no live money — process first.",
        offer,
      ];
    case "tick_value":
      return [
        es
          ? "MNQ: $2 por punto y $0.50 por tick (tick = 0.25 puntos) por contrato. Un stop de 40 ticks en 1 MNQ son $20 antes de comisiones."
          : "MNQ: $2 per point and $0.50 per tick (tick = 0.25 point) per contract. A 40-tick stop on 1 MNQ is $20 before fees.",
        offer,
      ];
    case "margin":
      return [
        es
          ? "El margen es el depósito que un bróker exige para mantener una posición de futuros; varía por bróker y por hora, y no es tu riesgo máximo."
          : "Margin is the deposit a broker requires to hold a futures position; it varies by broker and time of day, and it is not your maximum risk.",
        es ? "Aquí en paper manda el riesgo planificado: $369 por operación, $600 diario, 1 MNQ." : "Here in paper, planned risk rules: $369 per trade, $600 daily, 1 MNQ.",
        offer,
      ];
    case "candles":
      return [
        es
          ? "Una vela envolvente cubre el cuerpo de la anterior y muestra cambio de compromiso — pero solo importa en ubicación: en un límite 15m tras rechazo se estudia; en el centro es ruido."
          : "An engulfing candle covers the prior body and shows a commitment shift — but it only matters at location: at a 15m boundary after rejection it is study-worthy; mid-range it is noise.",
        offer,
      ];
    case "futures":
      return [
        es
          ? "MNQ es el micro futuro del Nasdaq-100: un contrato sobre el índice, $2 por punto, con apalancamiento que magnifica ambas direcciones."
          : "MNQ is the micro Nasdaq-100 future: a contract on the index, $2 per point, with leverage that magnifies both directions.",
        es ? "Por eso el riesgo se escribe antes de entrar: $369 máximo, $600 diario en paper." : "That is why risk is written before entry: $369 max, $600 daily in paper.",
        offer,
      ];
    case "labels":
      return [
        es
          ? "Etiquetas: VERIFIED diario/operador, DELAYED feed, ESTIMATED DOM/burbujas, PROPOSED ideas del analista, UNVERIFIABLE lo que A7/A8 no confirman, AI INTERPRETATION cualquier narrativa — incluida la mía."
          : "Labels: VERIFIED journal/operator, DELAYED feed, ESTIMATED DOM/bubbles, PROPOSED analyst ideas, UNVERIFIABLE what A7/A8 cannot confirm, AI INTERPRETATION any narrative — including mine.",
        es ? "Regla: nunca mejores una etiqueta en tu cabeza." : "Rule: never upgrade a label in your head.",
        offer,
      ];
    default: {
      // Open question (any-question, Dec 20): never a dead end and
      // never "only 3 choices". Attempt the closest grounded read,
      // label it, and offer research/clarifying routes. When the
      // gateway AI is available this question goes there first;
      // this is the honest SCRIPTED/CONTEXT attempt without it.
      const topic = String(question || "").trim().replace(/\?+$/, "");
      return [
        es
          ? `Buena pregunta — es abierta, no un botón. Sobre "${topic.slice(0, 90)}": lo más cercano que puedo verificar ahora es esto.`
          : `Good question — that is an open question, not a chip. On "${topic.slice(0, 90)}", the closest I can verify right now is this.`,
        ctx ? firstSentence(directorLine(ctx, lang)) : noCtx,
        es
          ? "Etiqueta honesta: AI INTERPRETATION sobre evidencia DELAYED/ESTIMATED; lo no verificable se declara UNVERIFIABLE, no se inventa."
          : "Honest label: AI INTERPRETATION over DELAYED/ESTIMATED evidence; anything unverifiable is stated UNVERIFIABLE, not invented.",
        offerLine("unknown", lang),
      ];
    }
  }
}

/** Fuller picture — ONLY when details were requested. */
function detailsAnswer(payload, lang) {
  const ctx = (payload && payload.agentContext) || null;
  const es = lang === "es";
  if (!ctx) {
    return [es
      ? "Detalle completo no disponible: sin contexto en vivo en este ciclo, y no invento registros."
      : "Full detail unavailable: no live context this cycle, and I invent no records."];
  }
  const signed = ctx.signed_reports || {};
  return [
    directorLine(ctx, lang),
    ...agentLines(ctx, lang),
    gammaLine(payload.gamma, ctx, lang),
    journalLine(payload.journal, lang),
    operatorLine(payload.operator, lang),
    es
      ? `Informes firmados: ${signed.signed_count ?? "—"}/9 (${signed.status || "—"}).`
      : `Signed agent reports: ${signed.signed_count ?? "—"}/9 (${signed.status || "—"}).`,
    offerLine("details", lang),
  ];
}

function buildFallbackAnswer(mode, question, payload, lang, role) {
  const t = COPY[lang] || COPY.en;
  const ctx = (payload && payload.agentContext) || null;
  const head = `[${t.sourceScripted} · ${mode} · ${
    lang === "es" ? "solo paper" : "paper only"
  }${ctx && ctx.generated_at ? ` · ${ctx.generated_at}` : ""}]`;
  const finish = (body) =>
    [head, ...body, "", sourcesLine(payload, lang), "", t.disclaimer].join("\n");
  if (isExecutionRequest(question) && classifyIntent(question) !== "command_card") {
    const refusal =
      lang === "es"
        ? "No puedo colocar ninguna orden real — EL EJECUTOR no tiene autoridad de ejecución en vivo, sin bróker y sin Apex. Sí puedo preparar un comando paper/entrenamiento de 1 MNQ y esperar tu confirmación explícita; nada se envía sin esa confirmación."
        : "I can't place any live order — THE ENFORCER has no live execution authority, no broker and no Apex. I can prepare a 1 MNQ paper/training command and wait for your explicit confirmation; nothing is sent without that confirmation.";
    return finish([refusal, offerLine("command_card", lang)]);
  }
  const intent = classifyIntent(question);
  // Details on request only — the full dump lives here, nowhere else.
  if (intent === "details" || (wantsDetails(question) && intent !== "generic")) {
    return finish(detailsAnswer(payload, lang));
  }
  // A specific question always wins over mode/role: answer that
  // exact question, on topic, whatever tab is selected.
  if (intent !== "generic" && !(intent === "unknown" && !ctx)) {
    if (!ctx && mode !== "tour" &&
        ["happening", "charts", "agents", "agents_attention", "search_research", "wait"].includes(intent)) {
      return finish([...intentAnswer(intent, question, payload, lang), t.unavailable]);
    }
    return finish(intentAnswer(intent, question, payload, lang));
  }
  if (!ctx && mode !== "tour") {
    // Dec 20 founder defect: typed Enforcer returned NOTHING when the
    // gateway/auth/context path failed. Still answer the role from
    // standing rules (no invented live numbers), concisely.
    const roleLine = (mode === "teach" || role === "teach")
      ? (lang === "es"
        ? "TEACH: evidencia → interpretación → riesgo → diario. Límite del rango 15m o centro (centro = ESPERAR); 1 MNQ, $369 máximo, $600 diario, stop nunca se amplía."
        : "TEACH: evidence → interpretation → risk → journal. 15m range boundary or mid-range (mid-range = WAIT); 1 MNQ, $369 max, $600 daily, stop never widened.")
      : (mode === "command" || role === "command")
      ? (lang === "es"
        ? "COMMAND: buscar devuelve evidencia, no una orden. Comprar/vender solo prepara una tarjeta paper de 1 MNQ; nada se envía hasta que digas confirmo paper. Sin bróker, sin Apex, sin dinero real; $369 máximo, $600 diario."
        : "COMMAND: search returns evidence, not an order. Buy/sell only prepares a 1 MNQ paper card; nothing is sent until you say confirm paper. No broker, no Apex, no live money; $369 max, $600 daily.")
      : (lang === "es"
        ? "WATCH: vigilo el panel en modo paper. Sin contexto en vivo no invento precios ni posiciones. Reglas firmes: 1 MNQ, $369 máximo, $600 diario, centro del rango = ESPERAR."
        : "WATCH: I watch the dashboard in paper mode. With no live context I invent no prices or positions. Firm rules: 1 MNQ, $369 max, $600 daily, mid-range = WAIT.");
    return finish([roleLine, t.unavailable, offerLine("generic", lang)]);
  }
  // Explicit mode press, no specific question: grounded composition,
  // direct line first. Records/journal/gamma only where that mode
  // is explicitly about them (Summary/Tour); Research stays evidence.
  let body = [];
  if (mode === "teach" || role === "teach") {
    body = lang === "es"
      ? [
          "TEACH — inteligencia de escuela de EL EJECUTOR (Teacher sigue separado en University):",
          "Lección: evidencia → interpretación → riesgo → diario. Límite del rango 15m o centro (centro = ESPERAR); 1 MNQ, stop dentro de $369, objetivo en el límite opuesto, $600 diario.",
          directorLine(ctx, lang),
          "Sin llamada direccional y sin permiso para operar. ¿Un tema en concreto — EMA, VWAP, riesgo?",
        ]
      : [
          "TEACH — THE ENFORCER school intelligence (Teacher stays separate in University):",
          "Lesson: evidence → interpretation → risk → journal. 15m range boundary or mid-range (mid-range = WAIT); 1 MNQ, stop inside $369, target at the opposite boundary, $600 daily.",
          directorLine(ctx, lang),
          "No directional call and no trade permission. Want a specific topic — EMA, VWAP, risk?",
        ];
  } else if (mode === "command" || role === "command") {
    body = lang === "es"
      ? [
          "COMMAND — buscar / comprar / vender, solo paper/entrenamiento:",
          "Buscar devuelve evidencia de investigación, no una orden. Comprar/vender solo prepara una tarjeta de 1 MNQ con verificaciones visibles; nada se envía hasta que digas confirmo paper. Sin bróker, sin Apex, sin dinero real; $369 máximo, $600 diario.",
          attentionLine(ctx, lang),
          offerLine("command_card", lang),
        ]
      : [
          "COMMAND — search / buy / sell, paper/training only:",
          "Search returns research evidence, not an order. Buy/sell only prepares a 1 MNQ card with visible risk checks; nothing is sent until you say confirm paper. No broker, no Apex, no live money; $369 max, $600 daily.",
          attentionLine(ctx, lang),
          offerLine("command_card", lang),
        ];
  } else if (mode === "tour") {
    body = [
      lang === "es" ? "Recorrido guiado — qué está pasando ahora:" : "Guided walkthrough — what is happening now:",
      liveNowLine(payload, lang),
      "",
      ...WALKTHROUGH[lang].map(
        (s, i) => `${i + 1}. ${s.title} — ${s.body}`
      ),
    ];
  } else if (mode === "research") {
    body = lang === "es"
      ? [
          "Lectura de investigación (evidencia, no llamada direccional):",
          firstSentence(directorLine(ctx, lang)),
          attentionLine(ctx, lang),
          "Verifica: frescura del feed (A2), discrepancias A8, y límite 15m o centro (centro = ESPERAR). DOM/footprint/burbujas son ESTIMADOS.",
          offerLine("search_research", lang),
        ]
      : [
          "Research read (evidence, not a directional call):",
          firstSentence(directorLine(ctx, lang)),
          attentionLine(ctx, lang),
          "Verify: A2 feed freshness, A8 discrepancies, and 15m boundary or mid-range (mid-range = WAIT). DOM/footprint/bubbles are ESTIMATED.",
          offerLine("search_research", lang),
        ];
  } else {
    // Summary (explicit press): direct brief first, then the honest
    // labels — attention count instead of a record dump.
    const signed = (ctx && ctx.signed_reports) || {};
    body = [
      directorLine(ctx, lang),
      attentionLine(ctx, lang),
      gammaLine(payload.gamma, ctx, lang),
      operatorLine(payload.operator, lang),
      lang === "es"
        ? `Informes firmados: ${signed.signed_count ?? "—"}/9 (${signed.status || "—"}). ¿Detalle completo o una parte?`
        : `Signed agent reports: ${signed.signed_count ?? "—"}/9 (${signed.status || "—"}). Want full detail, or one part?`,
    ];
  }
  return finish(body);
}

module.exports = {
  MODES,
  TEACHER_URL,
  COPY,
  TOUR,
  WALKTHROUGH,
  WALK_TARGETS,
  WALK_CHIPS,
  stepLiveLine,
  parseWalkCommand,
  liveNowLine,
  feedLine,
  cleanForSpeech,
  buildFallbackAnswer,
  directorLine,
  agentLines,
  gammaLine,
  operatorLine,
  journalLine,
  isExecutionRequest,
  sourcesLine,
  classifyIntent,
  wantsDetails,
  offerLine,
  spokenSummary,
  attentionLine,
  attentionAgents,
  deepAttentionLines,
  intentAnswer,
  AGENT_ROLES,
  navigationSection,
  suggestionChips,
  ASK_ANYTHING,
  detailsAnswer,
};
