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

const MODES = ["summary", "research", "tour", "moment"];

const TEACHER_URL =
  "https://mrjosueayalaperez-dev.github.io/Mnqscalpstacks.-UNIVERSITY/";

const COPY = {
  en: {
    traderSlot: "THE ENFORCER",
    teacherSlot: "TEACHER",
    title: "THE ENFORCER",
    subtitle: "Summary · Research · Tour · Moment — from the eight agents",
    paperOnly: "PAPER / EDUCATION ONLY · NO TRADE PERMISSION",
    modes: {
      summary: "Summary",
      research: "Research",
      tour: "Tour",
      moment: "Moment",
    },
    placeholder: "Ask about this moment… (agents, gamma, journal, why WAIT)",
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
      "Education and paper practice only — not financial advice, not a trade signal, and no order can be placed from here. Paper now; real money only behind separate written gates. Apex evaluations stay manual-only.",
    unavailable:
      "Backend context unavailable right now — nothing invented. Check the Agent Context panel and try again.",
    sourceScripted: "SCRIPTED/CONTEXT",
  },
  es: {
    traderSlot: "EL EJECUTOR",
    teacherSlot: "TEACHER",
    title: "EL EJECUTOR",
    subtitle: "Resumen · Investigación · Recorrido · Momento — desde los ocho agentes",
    paperOnly: "SOLO PAPER / EDUCACIÓN · SIN PERMISO PARA OPERAR",
    modes: {
      summary: "Resumen",
      research: "Investigación",
      tour: "Recorrido",
      moment: "Momento",
    },
    placeholder: "Pregunta sobre este momento… (agentes, gamma, diario, por qué ESPERAR)",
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
      "Solo educación y práctica paper — no es asesoramiento financiero, no es una señal de operación y desde aquí no se puede colocar ninguna orden. Paper ahora; dinero real solo detrás de puertas escritas separadas. Las evaluaciones Apex siguen solo manuales.",
    unavailable:
      "Contexto del backend no disponible ahora — nada inventado. Revisa el panel de Contexto de Agentes e inténtalo de nuevo.",
    sourceScripted: "SCRIPTED/CONTEXT",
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
    "• MNQ Terminal 1m → 5m → 15m (founder TradingView layout): indicator panel toggles red VWAP, white EMA21, orange last price, ESTIMATED volume bubbles (not BigTrades, SIGNAL view), volume; RSI OFF. Honest DELAYED/STALE feed label.",
    "• Agent Context: A1 Director over A2–A9 evidence. Supporting only — no agent grants trade permission.",
    "• THE ENFORCER (this panel, read-only — name only, no execution authority): summary/research/tour/moment from agent, gamma, journal and operator context. Teacher slot: University lessons; the avatar below keeps its sway.",
    "• Checklist/journal/More Tools: discipline and review. Paper now; real money only behind separate written gates; Apex manual-only.",
  ],
  es: [
    "Recorrido del panel (Command Center paper):",
    "• Franja de ejecución + selector de gráfico (Standard / Footprint / Delta / Volume Profile / DOM). El DOM es cinta ESTIMADA, no profundidad real.",
    "• Terminal MNQ 1m → 5m → 15m (layout TradingView del fundador): panel de indicadores con VWAP rojo, EMA21 blanca, último precio naranja, burbujas de volumen ESTIMADAS (no BigTrades, vista SIGNAL), volumen; RSI OFF. Etiqueta honesta DELAYED/STALE.",
    "• Contexto de Agentes: Director A1 sobre la evidencia A2–A9. Solo apoyo — ningún agente otorga permiso para operar.",
    "• EL EJECUTOR (este panel, solo lectura — solo el nombre, sin autoridad de ejecución): resumen/investigación/recorrido/momento desde agentes, gamma, diario y operador. Espacio Teacher: lecciones de University; el avatar abajo conserva su balanceo.",
    "• Checklist/diario/Más Herramientas: disciplina y revisión. Paper ahora; dinero real solo detrás de puertas escritas separadas; Apex solo manual.",
  ],
};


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
function buildFallbackAnswer(mode, question, payload, lang) {
  const t = COPY[lang] || COPY.en;
  const ctx = (payload && payload.agentContext) || null;
  const head = `[${t.sourceScripted} · ${mode} · ${
    lang === "es" ? "solo paper" : "paper only"
  }${ctx && ctx.generated_at ? ` · ${ctx.generated_at}` : ""}]`;
  if (isExecutionRequest(question)) {
    const refusal =
      lang === "es"
        ? "No puedo colocar, enrutar, armar, cerrar ni cancelar nada \u2014 EL EJECUTOR es solo lectura (el nombre no da autoridad de ejecución) (educaci\u00f3n/paper), sin herramientas de escritura."
        : "I can't place, route, arm, flatten, or cancel anything \u2014 THE ENFORCER is read-only (the name grants no execution authority) (education/paper), with no write tools.";
    return [head, refusal, "", sourcesLine(payload, lang), "", t.disclaimer].join("\n");
  }
  if (!ctx && mode !== "tour") {
    return [head, t.unavailable, "", sourcesLine(payload, lang), "", t.disclaimer].join("\n");
  }
  let body = [];
  if (mode === "tour") {
    body = [...TOUR[lang]];
    if (ctx) body.push("", directorLine(ctx, lang));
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
          ? "Gráfico: rojo VWAP, blanco EMA21, naranja último precio; burbujas ESTIMADAS, no BigTrades. Solo cito valores presentes en el contexto — nada inventado."
          : "Chart: red VWAP, white EMA21, orange last price; ESTIMATED bubbles, not BigTrades. I only quote values present in context — nothing invented."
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
  buildFallbackAnswer,
  directorLine,
  agentLines,
  gammaLine,
  operatorLine,
  journalLine,
  isExecutionRequest,
  sourcesLine,
};
