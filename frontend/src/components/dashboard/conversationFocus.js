/**
 * Conversation focus (founder Dec 20, 2026): "Enforcer works but the
 * answer is off track / too much — dumping research, journal, gamma,
 * records."
 *
 * Rules both characters (Teacher + THE ENFORCER), EN/ES:
 *  - Recognize the exact question/intent first (including a
 *    search/research ask and its topic) and answer THAT first.
 *  - Direct answer first, concise spoken summary (~2-4 sentences).
 *  - Stay on topic: no journal / gamma / agent-record dump unless
 *    the question asked for it, or details were requested.
 *  - Details only on request ("tell me more", "full details",
 *    "dime más", "detalles") — otherwise end with ONE short
 *    follow-up offer.
 * Any-question (Dec 20, later): chips are suggestions only —
 * broad EN/ES intents + open questions to gateway AI / honest
 * labeled scripted attempt. Never "only 3 choices".
 * Pure logic, CommonJS for node --test.
 */

function norm(text) {
  return String(text || "").trim().toLowerCase();
}

/** Explicit request for the fuller picture. */
function wantsDetails(question) {
  const q = norm(question);
  if (!q) return false;
  return /\b(more|details?|detailed|full|everything|all (the )?(agents|records|details)|deep dive|expand|elaborate|in depth)\b/.test(q) ||
    /\b(más|mas|detalles?|detallado|completo|todo|todos los (agentes|registros)|profundiza|amplía|amplia)\b/.test(q);
}

/** Bare follow-up asking for more of the last answer. */
function isDetailsFollowUp(question) {
  const q = norm(question).replace(/^[\s¿¡]+/, "").replace(/[.!¡!¿?]+$/g, "");
  return /^(more|tell me more|explain more|go deeper|details|full details|and then|and|what else|continue|go on|más|mas|dime más|dime mas|cuéntame más|cuentame mas|detalles|más detalle|mas detalle|profundiza|y luego|y|qué más|que mas|sigue|continúa|continua)$/.test(q);
}

/** Bare "why?" follow-up on the previous answer. */
function isWhyFollowUp(question) {
  const q = norm(question).replace(/^[\s¿¡]+/, "").replace(/[.!¡!¿?]+$/g, "");
  return /^(why|why is that|how come|por qué|por que|y por qué|y por que)$/.test(q);
}

/**
 * Any-question intent (founder Dec 20, 2026: "only 3 choices...
 * cannot answer other questions, give more intelligence"). Chips
 * are suggestions, never limits: broad EN/ES intents first, and
 * anything still unmatched is "unknown" — an OPEN question routed
 * to gateway AI with grounded context, or an honest labeled
 * scripted attempt + clarifying options. Never a dead end.
 * Ordered specific-first so one question gets one on-topic answer.
 */
function classifyIntent(question) {
  const q = norm(question);
  if (!q) return "generic";
  if (isDetailsFollowUp(q)) return "details";
  if (isWhyFollowUp(q)) return "followup_why";
  if (/^(hi|hello|hey|hola|buenas|buenos días|buenos dias|buenas tardes|buenas noches|good morning|good afternoon|good evening)[\s,!.]*(enforcer|teacher|maestro|ejecutor)?[.!?]*$/.test(q)) return "greeting";
  // Buy/sell card ask (frontend prepares the paper card + confirm).
  if (/\b(buy|sell|compra|comprar|vende|vender)\b/.test(q) &&
      /\b(paper|training|entrenamiento|stop|target|objetivo)\b/.test(q)) return "command_card";
  // Search/research ask: keep its topic, answer with evidence only.
  if (/\b(search|research|look for|find|investigate|look into|busca|buscar|investiga|investigar|encuentra|averigua)\b/.test(q)) {
    if (/gamma|flip|wall|muro/.test(q)) return "gamma";
    if (/journal|diario|trade|operaci/.test(q)) return "journal";
    if (/agent|agente/.test(q)) return "agents_attention";
    if (/\bfeed\b|delay|retras|stale/.test(q)) return "feed";
    if (/risk|riesgo|369|600/.test(q)) return "risk";
    if (/indicator|indicador|vwap|ema|rsi/.test(q)) return "indicators";
    if (/\bdom\b|depth|profundidad/.test(q)) return "dom";
    return "search_research";
  }
  if (/a1\s*(?:-|–|to|a)\s*a9|all (the )?agents|todos los agentes/.test(q)) return "agents";
  if (/\ba[1-9]\b/.test(q)) return "agent_single";
  if (/six gates|seis puertas|strategy a|estrategia a|gate [1-6]\b|puerta [1-6]\b/.test(q)) return "strategy_a";
  if (/strategy b|estrategia b|breakout|ruptura|breaks? (out|above|below)|rompe (arriba|abajo|el límite|el limite)/.test(q)) return "strategy_b";
  if (/kill switch|interruptor de (paro|emergencia)|botón de pánico|boton de panico|emergency stop/.test(q)) return "kill_switch";
  if (/what time|when does|session (times?|hours|open|close)|flatten|last entry|horario|a qué hora|a que hora|cuándo (abre|cierra|termina)|cuando (abre|cierra|termina)|última entrada|ultima entrada|cierre de sesión|cierre de sesion/.test(q)) return "session_times";
  if (/external ai|chatgpt|grok|copilot|ia externa|otra ia|other ai/.test(q)) return "external_ai";
  if (/simulat|training mode|practice mode|training practice|simulador|modo (de )?entrenamiento|práctica|practica|student training/.test(q)) return "training";
  if (/reject|rechaz|why (was|did).*(skip|block)|por qué.*(saltó|salto|bloque)/.test(q)) return "rejections";
  if (/take.?profit|stop.?loss|how did (we|it) exit|exit reason|salida de|por qué salimos|por que salimos|cómo salimos|como salimos|objetivo alcanzado/.test(q)) return "exits";
  if (/p&l|pnl|profit (today|so far)|how much (did|have) (we|i) (make|made|lose|lost)|ganancia|pérdida de hoy|perdida de hoy|cuánto (ganamos|perdimos|llevo|llevamos)|cuanto (ganamos|perdimos|llevo|llevamos)/.test(q)) return "pnl";
  if (/review.*(last|paper) trade|last (paper )?trade|última operación|ultima operacion|revisa.*operaci/.test(q)) return "journal";
  if (/journal|diario|my trades|mis operaciones|historial|trade history/.test(q)) return "journal";
  if (/gamma|flip|call wall|put wall|muro/.test(q)) return "gamma";
  if (/(ema|cruce|cross)/.test(q) && /(cross|cruce|crossing|cruz)/.test(q)) return "ema_cross";
  if (/\bvwap\b/.test(q)) return "vwap";
  if (/\brsi\b/.test(q)) return "rsi";
  if (/bubbles?|burbujas?|bigtrades|volume|volumen/.test(q)) return "bubbles_volume";
  if (/indicators?|indicadores?|\bema ?(8|21)?\b/.test(q)) return "indicators";
  if (/\bdom\b|footprint|\bdelta\b|volume profile|\bdepth\b|profundidad|display-only|display only|solo visual/.test(q)) return "dom";
  if (/oversight|\bconnect\b|governance|supervisi|gobernanza|protector/.test(q)) return "oversight";
  if (/\bfeed\b|stale|delayed|retras|frescura|fresh|tape|cinta|live data|datos en vivo|real.?time|tiempo real|data source|fuente de datos|licensed|licenciad|tradingview data|datos de tradingview/.test(q)) return "feed";
  if (/range|boundary|boundaries|mid-range|mid range|support|resistance|rango|límite del rango|limite del rango|centro del rango|soporte|resistencia/.test(q)) return "range_boundary";
  if (/tick (value|size|worth)|value of a tick|how much.*tick|tick.*worth|per point|point value|cuánto vale (un|el) tick|cuanto vale (un|el) tick|valor del tick|por punto|\$ ?2 (a|per) point/.test(q)) return "tick_value";
  if (/\bmargin\b|margen|buying power|poder de compra/.test(q)) return "margin";
  if (/engulf|envolvente|candlestick|candle pattern|patrón de vela|patron de vela|wick|mecha/.test(q)) return "candles";
  if (/what is (a |an )?(future|futures|mnq|contract)|qué es (un |el )?(futuro|mnq|contrato)|que es (un |el )?(futuro|mnq|contrato)|futures contract|contrato de futuros|leverage|apalancamiento/.test(q)) return "futures";
  if (/verified|estimated|unverifiable|proposed|evidence labels?|qué significa (verified|estimated|delayed)|que significa (verified|estimated|delayed)|etiquetas? de evidencia|ai interpretation/.test(q)) return "labels";
  if (/price (now|right now)|where is (mnq|price|the market)|current price|precio (ahora|actual)|dónde está (mnq|el precio)|donde esta (mnq|el precio)/.test(q)) return "market_price";
  if (/risk|riesgo|369|600|daily (max )?loss|pérdida diaria|perdida diaria|limits?|límites|limites|max(imum)? risk/.test(q)) return "risk";
  if (/flat|position|posici|armed|armado|paused|pausado|are we in|estamos (planos|en posición|en posicion)/.test(q)) return "position";
  if (/which agents|agents? (need|needing|require) attention|attention.*agents?|qué agentes|que agentes|agentes.*(atención|atencion|necesitan)/.test(q)) return "agents_attention";
  if (/agents?|agentes?|director|sentinel|centinela/.test(q)) return "agents";
  if (/why.*wait|por qué.*esper|por que.*esper|wait|esperar|espera|no trade|sin operar/.test(q)) return "wait";
  if (/university|universidad|\blearn\b|aprend|teacher|maestro|curriculum|currículo|curriculo|lesson plan/.test(q)) return "university";
  if (/real money|live money|dinero real|apex|prop firm|broker|bróker/.test(q)) return "live_money";
  if (/who are you|quién eres|quien eres|what can you do|qué puedes hacer|que puedes hacer|your (roles|job)|tus roles|help me|ayúdame|ayudame|^\s*(help|ayuda)\s*[.!?]*$/.test(q)) return "help";
  if (/where (is|do i find)|how do i (get to|find|use)|show me the|explain (this|the) (section|panel|screen|dashboard)|walk me|tour|checklist|header|banner|more tools|dónde (está|encuentro)|donde (esta|encuentro)|muéstrame (la|el|los|las)|muestrame (la|el|los|las)|explica (esta|la) (sección|seccion|pantalla)|recorrido|qué es esta (sección|pantalla)|que es esta (seccion|pantalla)/.test(q)) return "navigation";
  if (/happening|looking at|what.*now|pasando|qué pasa|que pasa|mirando|market (now|today)|mercado (ahora|hoy)/.test(q)) return "happening";
  if (/teach|lesson|setup|enséñame|ensenamé|enseña|lección|leccion|configuraci|explain|explica|what is|qué es|que es|how does|how do|cómo funciona|como funciona|quiz/.test(q)) {
    if (/^(teach me|teach|enséñame|ensenamé|enseña|lección|leccion)[.!?]*$/.test(q)) return "generic";
    return "teach_topic";
  }
  if (/price|precio|chart|gráfic|grafic|candle|vela/.test(q)) return "charts";
  if (/^(summary|resumen|research|investigación|investigacion|brief me|resúmeme|resumeme)[.!?]*$/.test(q)) return "generic";
  return "unknown";
}

/** Ask-anything copy: chips are suggestions, never the limit. */
const ASK_ANYTHING = {
  en: "Ask me anything — market, indicators, agents A1–A9, feed, risk, journal, Strategy A/B, a dashboard section, or a lesson. The chips are only suggestions, in English or Spanish.",
  es: "Pregúntame lo que sea — mercado, indicadores, agentes A1–A9, feed, riesgo, diario, Estrategia A/B, una sección del panel o una lección. Los botones son solo sugerencias, en inglés o español.",
};

/** Rotating suggestion pools (secondary to free voice/text). */
const SUGGESTION_POOLS = {
  en: {
    watch: ["What is happening?", "Research this moment", "Show me the indicators", "Why are we waiting?", "Which agents need attention?", "Is the feed delayed?", "Where is price in the 15m range?", "What does A9 say?", "Explain the DOM"],
    teach: ["Teach me this trade setup", "What are the Six Gates?", "Explain VWAP", "What is an engulfing candle?", "How much is one MNQ tick worth?", "Teach me Strategy B breakout rules", "Review my last paper trade", "What is margin?", "Why is WAIT disciplined?"],
    command: ["Search for an MNQ setup", "Buy 1 MNQ paper stop 40 target 120", "Sell 1 MNQ paper stop 40 target 120", "What are the risk caps?", "Are we flat or in a position?", "Show me the journal", "When is the last entry?", "What does the kill switch do?", "Research gamma walls"],
    lesson: ["Teach me VWAP and EMA21", "What are the Six Gates?", "Lesson: the 15m range and WAIT", "What is an engulfing candle?", "How much is one MNQ tick worth?", "Teach me risk: $369 and $600", "What is a futures contract?", "Explain margin simply", "Check yourself: quiz me"],
    coach: ["Coach me: show me the charts", "Show me the agents", "Where is Connect Oversight?", "Guide my training practice", "Explain this dashboard section", "Show me the risk section", "What does External AI do?", "Show me the journal", "When does the session flatten?"],
    research: ["Research: is the DOM real depth?", "What is VERIFIED vs ESTIMATED here?", "Research gamma evidence", "Is the feed real-time?", "What do agents disagree on?", "Research the feed truth", "What does A7 verify?", "Explain evidence labels", "Research Strategy B evidence"],
  },
  es: {
    watch: ["¿Qué está pasando?", "Investiga este momento", "Muéstrame los indicadores", "¿Por qué esperamos?", "¿Qué agentes necesitan atención?", "¿El feed está retrasado?", "¿Dónde está el precio en el rango 15m?", "¿Qué dice A9?", "Explica el DOM"],
    teach: ["Enséñame esta configuración", "¿Qué son las Seis Puertas?", "Explica VWAP", "¿Qué es una vela envolvente?", "¿Cuánto vale un tick de MNQ?", "Enséñame la ruptura de la Estrategia B", "Revisa mi última operación paper", "¿Qué es el margen?", "¿Por qué ESPERAR es disciplina?"],
    command: ["Busca una configuración MNQ", "Compra 1 MNQ paper stop 40 objetivo 120", "Vende 1 MNQ paper stop 40 objetivo 120", "¿Cuáles son los límites de riesgo?", "¿Estamos planos o en posición?", "Muéstrame el diario", "¿Cuándo es la última entrada?", "¿Qué hace el kill switch?", "Investiga los muros gamma"],
    lesson: ["Enséñame VWAP y EMA21", "¿Qué son las Seis Puertas?", "Lección: el rango 15m y ESPERAR", "¿Qué es una vela envolvente?", "¿Cuánto vale un tick de MNQ?", "Enséñame riesgo: $369 y $600", "¿Qué es un contrato de futuros?", "Explica el margen simple", "Compruébate: hazme un quiz"],
    coach: ["Guíame: muéstrame los gráficos", "Muéstrame los agentes", "¿Dónde está Connect Oversight?", "Guía mi práctica de entrenamiento", "Explica esta sección del panel", "Muéstrame la sección de riesgo", "¿Qué hace la IA externa?", "Muéstrame el diario", "¿Cuándo cierra la sesión?"],
    research: ["Investiga: ¿el DOM es profundidad real?", "¿Qué es VERIFIED vs ESTIMATED aquí?", "Investiga la evidencia de gamma", "¿El feed es en tiempo real?", "¿En qué discrepan los agentes?", "Investiga la verdad del feed", "¿Qué verifica A7?", "Explica las etiquetas de evidencia", "Investiga la evidencia de la Estrategia B"],
  },
};

/** Contextual rotating chips: seed rotates the window; lastIntent
 * pulls a relevant follow-up to the front. Suggestions only. */
function suggestionChips(lang, role, seed, lastIntent) {
  const table = SUGGESTION_POOLS[lang] || SUGGESTION_POOLS.en;
  const pool = table[role] || table.watch;
  const start = Math.abs(Number(seed) || 0) % pool.length;
  const rotated = pool.slice(start).concat(pool.slice(0, start));
  const follow = {
    feed: lang === "es" ? "¿Qué dice A2 del feed?" : "What does A2 say about the feed?",
    gamma: lang === "es" ? "¿Qué dice A6 de gamma?" : "What does A6 say about gamma?",
    risk: lang === "es" ? "¿Qué hace el kill switch?" : "What does the kill switch do?",
    journal: lang === "es" ? "¿Hubo rechazos recientes?" : "Any recent rejections?",
    indicators: lang === "es" ? "¿Y el cruce EMA?" : "What about the EMA cross?",
  }[lastIntent];
  const out = follow ? [follow, ...rotated.filter((c) => c !== follow)] : rotated;
  return out.slice(0, 6);
}


/** One short follow-up offer, on the same topic. */
function offerLine(intent, lang) {
  const en = {
    indicators: "Want the EMA cross or the bubbles next?",
    ema_cross: "Want me to show the indicators on the chart?",
    agents_attention: "Want the full agent list, or one agent in detail?",
    agents: "Want only the ones needing attention?",
    search_research: "Want me to research one part deeper — feed, agents, or the range?",
    command_card: "Want me to prepare the card — say the stop and target, then confirm paper?",
    journal: "Want today's position and P&L too?",
    gamma: "Want the agents or the feed next?",
    feed: "Want the indicators or the DOM next?",
    dom: "Want the charts or the agents next?",
    oversight: "Want the agents or the journal next?",
    risk: "Want the journal or today's position next?",
    position: "Want the journal entries behind that?",
    wait: "Want me to research this moment, or show the indicators?",
    teach_topic: "Want an example, or the full lesson?",
    university: "Want me to open the Teacher slot?",
    live_money: "Want the paper risk limits instead?",
    happening: "Want agents, feed, or indicators next?",
    charts: "Want the indicators explained?",
    help: "What shall we look at first?",
    greeting: "What shall we look at — market, agents, or a lesson?",
    navigation: "Want me to walk you to another section?",
    market_price: "Want the range boundaries or the indicators?",
    range_boundary: "Want Strategy B rules at the boundary?",
    vwap: "Want EMA8/EMA21 next?",
    rsi: "Want the indicators that are on the chart?",
    bubbles_volume: "Want the DOM, or volume profile?",
    agent_single: "Want the other agents, or only attention items?",
    kill_switch: "Want the risk caps next?",
    pnl: "Want the journal entries behind that?",
    rejections: "Want the Strategy B rules that rejected it?",
    exits: "Want the journal, or today's P&L?",
    strategy_a: "Want Strategy B, or a gate in detail?",
    strategy_b: "Want the Six Gates, or why WAIT?",
    session_times: "Want the risk caps, or today's position?",
    external_ai: "Want Connect Oversight next?",
    training: "Want a lesson first, or the command card?",
    tick_value: "Want to convert a stop to dollars together?",
    margin: "Want the $369 planned-risk rule?",
    candles: "Want the 15m range lesson?",
    futures: "Want tick value, or margin?",
    labels: "Want the feed truth next?",
    followup_why: "Want the evidence behind that in detail?",
    unknown: "Want me to research that deeper, or clarify — market, dashboard, or lesson?",
    generic: "Want more detail on any part?",
    details: "Want me to go deeper on one part?",
  };
  const es = {
    indicators: "¿Seguimos con el cruce EMA o las burbujas?",
    ema_cross: "¿Te muestro los indicadores en la gráfica?",
    agents_attention: "¿La lista completa de agentes, o uno en detalle?",
    agents: "¿Solo los que necesitan atención?",
    search_research: "¿Investigo una parte más a fondo — feed, agentes o el rango?",
    command_card: "¿Preparo la tarjeta — di el stop y el objetivo, y luego confirmo paper?",
    journal: "¿También la posición y el P&L de hoy?",
    gamma: "¿Seguimos con los agentes o el feed?",
    feed: "¿Indicadores o DOM?",
    dom: "¿Seguimos con las gráficas o los agentes?",
    oversight: "¿Seguimos con los agentes o el diario?",
    risk: "¿El diario o la posición de hoy?",
    position: "¿Las entradas del diario detrás de eso?",
    wait: "¿Investigo este momento o te muestro los indicadores?",
    teach_topic: "¿Un ejemplo, o la lección completa?",
    university: "¿Abro el espacio Teacher?",
    live_money: "¿Mejor los límites de riesgo paper?",
    happening: "¿Agentes, feed o indicadores?",
    charts: "¿Explico los indicadores?",
    help: "¿Qué miramos primero?",
    greeting: "¿Qué miramos — mercado, agentes o una lección?",
    navigation: "¿Te guío a otra sección?",
    market_price: "¿Los límites del rango o los indicadores?",
    range_boundary: "¿Las reglas de la Estrategia B en el límite?",
    vwap: "¿Seguimos con EMA8/EMA21?",
    rsi: "¿Los indicadores que sí están en la gráfica?",
    bubbles_volume: "¿El DOM o el perfil de volumen?",
    agent_single: "¿Los demás agentes, o solo los de atención?",
    kill_switch: "¿Seguimos con los límites de riesgo?",
    pnl: "¿Las entradas del diario detrás de eso?",
    rejections: "¿Las reglas de la Estrategia B que lo rechazaron?",
    exits: "¿El diario o el P&L de hoy?",
    strategy_a: "¿La Estrategia B, o una puerta en detalle?",
    strategy_b: "¿Las Seis Puertas, o por qué ESPERAR?",
    session_times: "¿Los límites de riesgo, o la posición de hoy?",
    external_ai: "¿Seguimos con Connect Oversight?",
    training: "¿Una lección primero, o la tarjeta de comando?",
    tick_value: "¿Convertimos un stop a dólares juntos?",
    margin: "¿La regla de riesgo planificado de $369?",
    candles: "¿La lección del rango 15m?",
    futures: "¿Valor del tick, o margen?",
    labels: "¿Seguimos con la verdad del feed?",
    followup_why: "¿La evidencia detrás de eso en detalle?",
    unknown: "¿Investigo eso más a fondo, o aclaramos — mercado, panel o lección?",
    generic: "¿Más detalle de alguna parte?",
    details: "¿Profundizo en una parte?",
  };
  const table = lang === "es" ? es : en;
  return table[intent] || table.generic;
}

function splitSentences(text) {
  const clean = String(text || "").replace(/\s+/g, " ").trim();
  if (!clean) return [];
  const parts = clean.match(/[^.!?¿¡]+[.!?]+["')\]]*|[^.!?¿¡]+$/g) || [clean];
  return parts.map((s) => s.trim()).filter(Boolean);
}

function firstSentence(text) {
  return splitSentences(text)[0] || String(text || "").trim();
}

/**
 * Concise spoken summary: strip labels/sources/disclaimer, keep the
 * direct answer first, ~2-4 sentences. If the display answer is
 * longer, keep the opening sentences plus the closing follow-up
 * offer (a trailing question) — never read the whole dump aloud.
 */
const STATUS_PREAMBLE_RE = /^(director|(five |two |no )?agents?( a1| need| needing)|a1[\u2013-]a9 reporting|teach|watch|command|research read|lectura de investigaci|guided walkthrough|recorrido guiado)\b/i;
const STATUS_QUESTION_RE = /\b(status|agents?|director|summary|happening|estado|agentes|resumen|pasando)\b/i;
// Founder Dec 24: no evidence-label recitation, no menu instead of
// an answer. Strip those sentences from SPEECH unless labels were
// actually asked about; display text keeps its labels/sources.
const LABEL_RECITATION_RE = /^(good question|buena pregunta|honest label|etiqueta honesta|labels?:|etiquetas?:|evidence:|evidencia:|search returns evidence|buscar devuelve evidencia|.*\bAI INTERPRETATION\b.*\b(UNVERIFIABLE|DELAYED|ESTIMATED)\b|.*\btrade_permission\b)/i;
const LABEL_QUESTION_RE = /\b(labels?|verified|estimated|unverifiable|evidence|etiquetas?|verificado|estimado|evidencia)\b/i;
const MENU_OFFER_RE = /^(want (me to|the|only|full|an|a|more)|want agents|what shall we|¿(quieres|seguimos|investigo|te muestro|la lista|solo|un ejemplo|más detalle|profundizo|qué miramos))/i;

function spokenSummary(text, lang, options) {
  const maxSentences = (options && options.maxSentences) || 3;
  const maxChars = (options && options.maxChars) || 560;
  let body = String(text || "")
    .replace(/^\[.*?\]\s*/m, "")
    .split(/\n\s*(Sources:|Fuentes:)/)[0]
    .replace(/^[•\-]\s*/gm, "")
    .replace(/\n{2,}/g, ". ")
    .replace(/\n/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  // Drop a trailing disclaimer paragraph if sources were absent.
  body = body
    .replace(/\s*(Education and paper practice only|Education and simulation only|Solo educación y práctica paper|Solo educación y simulación)[\s\S]*$/i, "")
    .trim();
  let sentences = splitSentences(body);
  // Founder Dec 24: lead with the direct answer — drop scripted
  // status/role preamble unless that status was actually asked.
  const q = String((options && options.question) || "");
  if (!STATUS_QUESTION_RE.test(q)) {
    const direct = sentences.filter((s) => !STATUS_PREAMBLE_RE.test(s.trim()));
    if (direct.length) sentences = direct;
  }
  if (!LABEL_QUESTION_RE.test(q)) {
    const plain = sentences.filter((s) => !LABEL_RECITATION_RE.test(s.trim()));
    if (plain.length) sentences = plain;
  }
  // Never end speech with a menu question instead of the answer.
  sentences = sentences.filter((s, i) =>
    !(i === sentences.length - 1 && sentences.length > 1 && MENU_OFFER_RE.test(s.trim())));
  if (sentences.length > maxSentences) {
    const last = sentences[sentences.length - 1];
    const keep = sentences.slice(0, maxSentences - 1);
    keep.push(sentences[maxSentences - 1]);
    sentences = keep;
  }
  let out = sentences.join(" ");
  while (out.length > maxChars && sentences.length > 2) {
    sentences.splice(sentences.length - 2, 1);
    out = sentences.join(" ");
  }
  if (out.length > maxChars) out = out.slice(0, maxChars).replace(/\s+\S*$/, "") + ".";
  return out;
}

/**
 * Advanced intelligence v2 routing (founder Dec 20, mirrors backend
 * trader_intelligence.route_decision): REAL AI FIRST for open /
 * teach / research / explain / why / compare; scripted deterministic
 * ONLY for pure exact-fact lookups (price, agents status, P&L,
 * position, risk caps, feed, journal numbers, rejections/exits,
 * kill switch, session times, range location, greeting, paper
 * command card). Open phrasing on an exact topic ("why is the feed
 * delayed?", "explain the risk caps") routes to AI grounded in the
 * exact context numbers. v1 scripted-first covered most topics and
 * the 40/day global AI cap exhausted — the scripted feel.
 */
const EXACT_FACT_INTENTS = [
  "market_price",
  "pnl", "position", "risk", "feed", "journal", "rejections",
  "exits", "kill_switch", "session_times", "range_boundary",
  "command_card", "greeting",
];
const OPEN_QUESTION_RE = /\b(why|how come|how (does|do|can|should)|explain|teach|lesson|compare|comparison|difference|versus|vs\.?|should i|research|search|investigate|analy[sz]e|what does .{0,40} mean|meaning of|help me understand|walk me through|deep dive|opinion|think about|plan for|strategy for|por qué|por que|cómo (funciona|puedo|debo)|como funciona|explica|explícame|explicame|enséñame|ensenamé|enseña|lección|leccion|compara|diferencia|debería|deberia|investiga|busca|analiza|qué significa|que significa|ayúdame a entender|ayudame a entender|profundiza)(?![a-z0-9áéíóúñü])/;

function isOpenQuestion(question) {
  const q = norm(question);
  if (!q) return true;
  return OPEN_QUESTION_RE.test(q) || wantsDetails(q);
}

/** "ai_first" | "scripted_exact_fact" — same truth as backend. */
function routeDecision(question, mode, history) {
  const intent = classifyIntent(question);
  if (intent === "command_card" || intent === "greeting") {
    return "scripted_exact_fact";
  }
  if (history && history.length) return "ai_first";
  if (isOpenQuestion(question)) return "ai_first";
  if (EXACT_FACT_INTENTS.includes(intent)) return "scripted_exact_fact";
  return "ai_first";
}

function scriptedFirst(question, mode, history) {
  return routeDecision(question, mode, history) === "scripted_exact_fact";
}

module.exports = {
  wantsDetails,
  isDetailsFollowUp,
  isWhyFollowUp,
  classifyIntent,
  ASK_ANYTHING,
  SUGGESTION_POOLS,
  suggestionChips,
  offerLine,
  splitSentences,
  firstSentence,
  spokenSummary,
  EXACT_FACT_INTENTS,
  isOpenQuestion,
  routeDecision,
  scriptedFirst,
};
