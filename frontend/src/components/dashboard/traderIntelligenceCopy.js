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
      teach: ["Teach me this trade setup", "Review my last paper trade", "Why is WAIT disciplined?"],
      watch: ["What is happening?", "Research this moment", "Show me the indicators"],
      command: ["Search for an MNQ setup", "Buy 1 MNQ paper stop 40 target 120", "Sell 1 MNQ paper stop 40 target 120"],
    },
    rolePlaceholders: {
      teach: "Ask for a lesson: teach me this setup…",
      watch: "Ask the watch: what is happening, gamma, agents…",
      command: "Search a setup, or say: buy 1 MNQ paper stop 40 target 120…",
    },
    placeholder: "Ask, or say: buy 1 MNQ paper stop 40 target 120…",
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
    statusIdle: "Ready — ask by voice or text",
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
      teach: ["Enséñame esta configuración", "Revisa mi última operación paper", "¿Por qué ESPERAR es disciplina?"],
      watch: ["¿Qué está pasando?", "Investiga este momento", "Muéstrame los indicadores"],
      command: ["Busca una configuración MNQ", "Compra 1 MNQ paper stop 40 objetivo 120", "Vende 1 MNQ paper stop 40 objetivo 120"],
    },
    rolePlaceholders: {
      teach: "Pide una lección: enséñame esta configuración…",
      watch: "Pregunta a la vigilancia: qué pasa, gamma, agentes…",
      command: "Busca una configuración, o di: compra 1 MNQ paper stop 40 objetivo 120…",
    },
    placeholder: "Pregunta, o di: compra 1 MNQ paper stop 40 objetivo 120…",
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
    statusIdle: "Listo — pregunta por voz o texto",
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

/** Strip labels/sources/disclaimer so speech sounds like a person. */
function cleanForSpeech(text) {
  return String(text || "")
    .replace(/^\[.*?\]\s*/m, "")
    .split(/\n\s*(Sources:|Fuentes:)/)[0]
    .replace(/^[•\-]\s*/gm, "")
    .replace(/\n{2,}/g, ". ")
    .replace(/\n/g, " ")
    .replace(/\s+/g, " ")
    .trim();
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
 */
function buildFallbackAnswer(mode, question, payload, lang, role) {
  const t = COPY[lang] || COPY.en;
  const ctx = (payload && payload.agentContext) || null;
  const head = `[${t.sourceScripted} · ${mode} · ${
    lang === "es" ? "solo paper" : "paper only"
  }${ctx && ctx.generated_at ? ` · ${ctx.generated_at}` : ""}]`;
  if (isExecutionRequest(question)) {
    const refusal =
      lang === "es"
        ? "No puedo colocar ninguna orden real \u2014 EL EJECUTOR no tiene autoridad de ejecución en vivo, sin bróker y sin Apex. En este panel sí puedo preparar un comando paper/entrenamiento de 1 MNQ y esperar tu confirmación explícita; nada se envía sin esa confirmación."
        : "I can't place any live order \u2014 THE ENFORCER has no live execution authority, no broker and no Apex. In this dock I can prepare a 1 MNQ paper/training command and wait for your explicit confirmation; nothing is sent without that confirmation.";
    return [head, refusal, "", sourcesLine(payload, lang), "", t.disclaimer].join("\n");
  }
  if (!ctx && mode !== "tour") {
    // Dec 20 founder defect: typed Enforcer returned NOTHING when the
    // gateway/auth/context path failed. The scripted answer must
    // still answer Teach/Watch/Command in EN/ES from standing rules
    // (no invented live numbers) and say live context is unavailable.
    const roleLine = (mode === "teach" || role === "teach")
      ? (lang === "es"
        ? "TEACH: lección de hoy — evidencia → interpretación → riesgo → diario. Límite del rango 15m o centro (centro = ESPERAR); 1 MNQ, riesgo planificado máximo $369, pérdida diaria máxima $600, objetivo en el límite opuesto, stop nunca se amplía. Pregúntame por VWAP/EMA, la regla de las seis puertas o revisa tu última operación paper."
        : "TEACH: today's lesson — evidence → interpretation → risk → journal. 15m range boundary or mid-range (mid-range = WAIT); 1 MNQ, max planned risk $369, $600 daily max loss, target the opposite boundary, stop never widened. Ask me about VWAP/EMA, the Six Gates, or review your last paper trade.")
      : (mode === "command" || role === "command")
      ? (lang === "es"
        ? "COMMAND: buscar devuelve evidencia, no una orden. Comprar/vender solo prepara una tarjeta paper/entrenamiento de 1 MNQ con verificaciones visibles; nada se envía hasta que digas confirmo paper. Sin bróker, sin Apex, sin dinero real; riesgo máximo $369 y $600 diario. Ejemplo: Compra 1 MNQ paper stop 40 objetivo 120."
        : "COMMAND: search returns evidence, not an order. Buy/sell only prepares a 1 MNQ paper/training card with visible risk checks; nothing is sent until you say confirm paper. No broker, no Apex, no live money; $369 max risk and $600 daily. Example: Buy 1 MNQ paper stop 40 target 120.")
      : (lang === "es"
        ? "WATCH: estoy vigilando el panel en modo paper. Sin contexto en vivo en este ciclo no invento precios ni posiciones: revisa la cinta y el diario en pantalla, y pregúntame qué significa cualquier sección. Reglas firmes: 1 MNQ, $369 máximo por operación, $600 diario, centro del rango = ESPERAR."
        : "WATCH: I am watching the dashboard in paper mode. With no live context this cycle I invent no prices or positions: check the tape and journal on screen, and ask me what any section means. Firm rules: 1 MNQ, $369 max per trade, $600 daily, mid-range = WAIT.");
    return [head, roleLine, "", t.unavailable, "", sourcesLine(payload, lang), "", t.disclaimer].join("\n");
  }
  let body = [];
  if (mode === "teach" || role === "teach") {
    body = lang === "es"
      ? [
          "TEACH — inteligencia de escuela de EL EJECUTOR (Teacher sigue separado en University):",
          "Lección profunda: evidencia → interpretación → riesgo → diario. Primero agentes/feed/gamma; luego límite del rango 15m o centro (centro = ESPERAR); después riesgo (1 MNQ, stop estructural dentro de $369, objetivo en el límite opuesto, $600 diario); por último qué registrar en el diario.",
          directorLine(ctx, lang), gammaLine(payload.gamma, ctx, lang),
          journalLine(payload.journal, lang), operatorLine(payload.operator, lang),
          "Sin llamada direccional y sin permiso para operar. Para la lección de escuela completa abre el espacio TEACHER.",
        ]
      : [
          "TEACH — THE ENFORCER school intelligence (Teacher stays separate in University):",
          "Deep lesson: evidence → interpretation → risk → journal. First agents/feed/gamma; then 15m range boundary or mid-range (mid-range = WAIT); then risk (1 MNQ, structural stop inside $369, target at the opposite boundary, $600 daily); finally what to record in the journal.",
          directorLine(ctx, lang), gammaLine(payload.gamma, ctx, lang),
          journalLine(payload.journal, lang), operatorLine(payload.operator, lang),
          "No directional call and no trade permission. For the full school lesson open the TEACHER slot.",
        ];
  } else if (mode === "command" || role === "command") {
    body = lang === "es"
      ? [
          "COMMAND — buscar / comprar / vender, solo paper/entrenamiento:",
          "Buscar devuelve evidencia de investigación, no una orden. Comprar/vender solo prepara una tarjeta de 1 MNQ con verificaciones de riesgo visibles; nada se envía hasta que digas confirmo paper. Sin bróker, sin Apex, sin dinero real.",
          directorLine(ctx, lang), gammaLine(payload.gamma, ctx, lang),
          journalLine(payload.journal, lang), operatorLine(payload.operator, lang),
        ]
      : [
          "COMMAND — search / buy / sell, paper/training only:",
          "Search returns research evidence, not an order. Buy/sell only prepares a 1 MNQ card with visible risk checks; nothing is sent until you say confirm paper. No broker, no Apex, no live money.",
          directorLine(ctx, lang), gammaLine(payload.gamma, ctx, lang),
          journalLine(payload.journal, lang), operatorLine(payload.operator, lang),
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
  } else if (mode === "summary") {
    const signed = (ctx && ctx.signed_reports) || {};
    body = [
      directorLine(ctx, lang),
      "",
      ...agentLines(ctx, lang),
      "",
      gammaLine(payload.gamma, ctx, lang),
      journalLine(payload.journal, lang),
      operatorLine(payload.operator, lang),
      lang === "es"
        ? `Informes firmados: ${signed.signed_count ?? "—"}/9 (${signed.status || "—"}).`
        : `Signed agent reports: ${signed.signed_count ?? "—"}/9 (${signed.status || "—"}).`,
    ];
  } else if (mode === "research") {
    const attention = ((ctx && ctx.agents) || [])
      .filter((a) => !["OK", "READY", "ESTIMATED"].includes(String(a.status).toUpperCase()))
      .map((a) => `${a.agent_id}=${a.status}`)
      .join(", ");
    body =
      lang === "es"
        ? [
            "Lectura de investigación (evidencia, no llamada direccional):",
            directorLine(ctx, lang),
            `Agentes que necesitan atención: ${attention || "ninguno"}.`,
            gammaLine(payload.gamma, ctx, lang),
            journalLine(payload.journal, lang),
            "Verifica: frescura del feed (A2), discrepancias A8, pata A7, y si el precio está en un límite del rango 15m o en el centro (centro = ESPERAR). DOM/footprint/burbujas son ESTIMADOS.",
          ]
        : [
            "Research read (evidence, not a directional call):",
            directorLine(ctx, lang),
            `Agents needing attention: ${attention || "none"}.`,
            gammaLine(payload.gamma, ctx, lang),
            journalLine(payload.journal, lang),
            "Verify: A2 feed freshness, A8 discrepancies, A7 leg, and whether price is at a 15m range boundary or mid-range (mid-range = WAIT). DOM/footprint/bubbles are ESTIMATED.",
          ];
  } else {
    const q = String(question || "").toLowerCase();
    if (/happening|looking at|walk|tour|explain.*dashboard|pasando|mirando|recorrido|explica.*panel|qué pasa|que pasa/.test(q)) {
      body.push(liveNowLine(payload, lang));
    }
    if (/dom|footprint|delta|volume profile|depth|profundidad|display-only|bubble|burbuja/.test(q)) {
      body.push(
        lang === "es"
          ? "DOM/Footprint/Delta/Volume Profile (selector azul): ESTIMADOS desde la cinta retrasada — el DOM no es profundidad real y las burbujas no son BigTrades. Las líneas DISPLAY-ONLY no son operaciones del diario."
          : "DOM/Footprint/Delta/Volume Profile (blue switcher): ESTIMATED from the delayed tape — DOM is not true depth and bubbles are not BigTrades. DISPLAY-ONLY lines are not journal trades."
      );
    }
    if (/oversight|connect|governance|supervisi|gobernanza|protector/.test(q)) {
      body.push(
        lang === "es"
          ? "Connect Oversight: salud del sistema, registro/asignaciones de agentes, progreso, operaciones/diario, discrepancias y auditoría. Solo observa e informa — sin autoridad de operación."
          : "Connect Oversight: system health, agent registry/assignments, progress, trades/journal, discrepancies and audit trail. Observe-and-report only — no trading authority."
      );
      body.push(directorLine(ctx, lang));
    }
    if (/risk|riesgo|369|600|limit|límite|limite|stop/.test(q)) {
      body.push(
        lang === "es"
          ? "Riesgo paper Estrategia B: 1 MNQ, $369 máximo planificado por operación con comisiones, $600 pérdida diaria máxima, stop nunca ampliado para caber, objetivo en el límite opuesto del rango 15m."
          : "Strategy B paper risk: 1 MNQ, $369 max planned risk per trade including fees, $600 daily max loss, stop never widened to fit, target at the opposite 15m range boundary."
      );
      body.push(operatorLine(payload.operator, lang));
    }
    if (/feed|stale|delayed|retras|frescura|fresh/.test(q)) {
      body.push(feedLine(ctx, lang));
    }
    if (/armed|paused|armado|pausado|session|sesi|flat|plano|position|posici/.test(q)) {
      body.push(operatorLine(payload.operator, lang));
    }
    if (/help|can you do|ayuda|puedes hacer|who are you|quién eres|quien eres/.test(q)) {
      body.push(WALKTHROUGH[lang][0].body, WALKTHROUGH[lang][6].body);
    }
    if (/gamma|flip|wall/.test(q)) body.push(gammaLine(payload.gamma, ctx, lang));
    if (/journal|diario|position|posici|p&l|pnl|trade|operaci/.test(q)) {
      body.push(journalLine(payload.journal, lang));
      body.push(operatorLine(payload.operator, lang));
    }
    if (/agent|agente|director|status|estado|summary|resumen/.test(q)) {
      body.push(directorLine(ctx, lang), ...agentLines(ctx, lang));
    }
    if (/why|por qu|wait|esper|signal|señal/.test(q)) {
      body.push(directorLine(ctx, lang));
      body.push(
        lang === "es"
          ? "ESPERAR disciplinado es seguir las reglas: centro del rango, conflicto de temporalidades, feed retrasado o riesgo fuera del límite. Ningún agente otorga permiso para operar."
          : "A disciplined WAIT is rule-following: mid-range, timeframe conflict, stale feed, or risk outside the cap. No agent grants trade permission."
      );
    }
    if (/price|precio|vwap|ema|chart|gráfic|grafic/.test(q)) {
      body.push(operatorLine(payload.operator, lang));
      body.push(
        lang === "es"
          ? "Gráfico: rojo VWAP, blanco EMA21, azul EMA8, naranja último precio; burbujas ESTIMADAS, no BigTrades. Solo cito valores presentes en el contexto — nada inventado."
          : "Chart: red VWAP, white EMA21, blue EMA8, orange last price; ESTIMATED bubbles, not BigTrades. I only quote values present in context — nothing invented."
      );
    }
    if (/teach|lesson.*trade|setup|review.*trade|last trade|mistake|entry|exit|stop|target|ens[eé]ñame|configuraci[oó]n|revisa.*operaci|última operaci|error|entrada|salida|objetivo/.test(q)) {
      body.push(
        lang === "es"
          ? "Enseñanza profunda de EL EJECUTOR (evidencia → interpretación → riesgo → lección): primero la evidencia de agentes/feed/gamma, luego si el precio está en un límite del rango 15m o en el centro (centro = ESPERAR), después el chequeo de riesgo (1 MNQ, stop estructural dentro de $369, objetivo en el límite opuesto, $600 diario) y por último la lección del diario. Teacher enseña el concepto en University; yo lo aplico a este panel y a tus operaciones paper. Sin llamada direccional y sin permiso para operar."
          : "THE ENFORCER deep teaching (evidence → interpretation → risk → lesson): first agent/feed/gamma evidence, then whether price is at a 15m range boundary or mid-range (mid-range = WAIT), then the risk check (1 MNQ, structural stop inside $369, target at the opposite boundary, $600 daily), then the journal lesson. Teacher teaches the concept in University; I apply it to this dashboard and your paper trades. No directional call, no trade permission."
      );
      body.push(directorLine(ctx, lang), gammaLine(payload.gamma, ctx, lang),
        journalLine(payload.journal, lang), operatorLine(payload.operator, lang));
    }
    if (/university|universidad|learn|aprend|teacher|maestro|lesson|lecci/.test(q)) {
      body.push(
        lang === "es"
          ? "M&Q University (espacio TEACHER): lecciones gratuitas EN/ES, modo entrenamiento y el avatar maestro — educación solamente, sin datos de operaciones. Abre el espacio TEACHER arriba para entrar."
          : "M&Q University (TEACHER slot): free EN/ES lessons, training mode and the teacher avatar — education only, no trade data. Open the TEACHER slot above to enter."
      );
    }
    if (/real|live|dinero|money|apex|prop/.test(q)) {
      body.push(
        lang === "es"
          ? "Paper ahora. Dinero real: programa futuro detrás de puertas escritas separadas. Apex solo manual, sin IA."
          : "Paper now. Real money: future program behind separate written gates. Apex manual-only, untouched by AI."
      );
    }
    if (!body.length) {
      body = [
        directorLine(ctx, lang),
        gammaLine(payload.gamma, ctx, lang),
        journalLine(payload.journal, lang),
        lang === "es"
          ? "Pregúntame sobre agentes, gamma, diario/posición, por qué ESPERAR, precio/VWAP/EMA — o usa Resumen/Investigación/Recorrido."
          : "Ask about agents, gamma, journal/position, why WAIT, price/VWAP/EMA — or use Summary/Research/Tour.",
      ];
    }
  }
  return [head, ...body, "", sourcesLine(payload, lang), "", t.disclaimer].join("\n");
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
};
