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
  const q = norm(question).replace(/[.!¡!¿?]+$/g, "");
  return /^(more|tell me more|explain more|go deeper|details|full details|and then|más|mas|dime más|dime mas|cuéntame más|cuentame mas|detalles|más detalle|mas detalle|profundiza)$/.test(q);
}

/**
 * Exact-question intent, ordered specific-first so one question gets
 * one on-topic answer (never a stack of every keyword that matched).
 */
function classifyIntent(question) {
  const q = norm(question);
  if (!q) return "generic";
  if (isDetailsFollowUp(q)) return "details";
  // Buy/sell card ask (frontend prepares the paper card + confirm).
  if (/\b(buy|sell|compra|comprar|vende|vender)\b/.test(q) &&
      /\b(paper|training|entrenamiento|stop|target|objetivo)\b/.test(q)) return "command_card";
  // Search/research ask: keep its topic, answer with evidence only.
  if (/\b(search|research|look for|find|investigate|busca|buscar|investiga|investigar|encuentra)\b/.test(q)) {
    if (/gamma|flip|wall|muro/.test(q)) return "gamma";
    if (/journal|diario|trade|operaci/.test(q)) return "journal";
    if (/agent|agente/.test(q)) return "agents_attention";
    return "search_research";
  }
  if (/(ema|cruce|cross)/.test(q) && /(cross|cruce|crossing|cruz)/.test(q)) return "ema_cross";
  if (/which agents|agents? (need|needing|require) attention|attention.*agents?|qué agentes|que agentes|agentes.*(atención|atencion|necesitan)/.test(q)) return "agents_attention";
  if (/review.*(last|paper) trade|last (paper )?trade|última operación|ultima operacion|revisa.*operaci/.test(q)) return "journal";
  if (/journal|diario|my trades|mis operaciones|p&l|pnl|historial/.test(q)) return "journal";
  if (/gamma|flip|call wall|put wall|muro/.test(q)) return "gamma";
  if (/indicators?|indicadores?|\bvwap\b|\bema ?(8|21)?\b|bubbles?|burbujas?|\brsi\b/.test(q)) return "indicators";
  if (/\bdom\b|footprint|\bdelta\b|volume profile|\bdepth\b|profundidad|display-only|display only|solo visual/.test(q)) return "dom";
  if (/oversight|\bconnect\b|governance|supervisi|gobernanza|protector/.test(q)) return "oversight";
  if (/\bfeed\b|stale|delayed|retras|frescura|fresh|tape|cinta|live data|datos en vivo/.test(q)) return "feed";
  if (/flat|position|posici|armed|armado|paused|pausado|session|sesi/.test(q)) return "position";
  if (/risk|riesgo|369|600|limits?|límites|limites/.test(q)) return "risk";
  if (/agents?|agentes?|director|sentinel|centinela|\ba[1-9]\b/.test(q)) return "agents";
  if (/why.*wait|por qué.*esper|por que.*esper|wait|esperar|espera|no trade|sin operar/.test(q)) return "wait";
  if (/teach|lesson|setup|enséñame|ensenamé|enseña|lección|leccion|configuraci/.test(q)) {
    // A bare "teach me" is the generic Teach mode, not a topic.
    if (/^(teach me|teach|enséñame|ensenamé|enseña|lección|leccion)[.!?]*$/.test(q)) return "generic";
    return "teach_topic";
  }
  if (/university|universidad|\blearn\b|aprend|teacher|maestro/.test(q)) return "university";
  if (/real money|live money|dinero real|apex|prop firm/.test(q)) return "live_money";
  if (/who are you|quién eres|quien eres|help|ayuda|can you do|puedes hacer/.test(q)) return "help";
  if (/happening|looking at|what.*now|pasando|qué pasa|que pasa|mirando/.test(q)) return "happening";
  if (/price|precio|chart|gráfic|grafic|candle|vela/.test(q)) return "charts";
  if (/^(summary|resumen|research|investigación|investigacion|tour|recorrido|brief me|resúmeme|resumeme)[.!?]*$/.test(q)) return "generic";
  return "unknown";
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
    unknown: "Ask about agents, gamma, journal/position, why WAIT, or price/VWAP/EMA — which one?",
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
    unknown: "Pregunta por agentes, gamma, diario/posición, por qué ESPERAR, o precio/VWAP/EMA — ¿cuál?",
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
function spokenSummary(text, lang, options) {
  const maxSentences = (options && options.maxSentences) || 4;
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
  if (sentences.length > maxSentences) {
    const last = sentences[sentences.length - 1];
    const keep = sentences.slice(0, maxSentences - 1);
    if (/\?\s*$/.test(last) && !keep.includes(last)) keep.push(last);
    else keep.push(sentences[maxSentences - 1]);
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

module.exports = {
  wantsDetails,
  isDetailsFollowUp,
  classifyIntent,
  offerLine,
  splitSentences,
  firstSentence,
  spokenSummary,
};
