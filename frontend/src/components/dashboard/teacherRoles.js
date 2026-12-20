/**
 * TEACHER three intelligences (founder Dec 19, 2026) — the Teacher
 * gets the same depth as THE ENFORCER, as a distinct character:
 * navy/gold, warmer voice, education-only, trade_permission=false.
 *
 * Three roles under one Teacher face:
 *   1. lesson   — curriculum lessons (M&Q University Phase I),
 *                 concept -> example -> check yourself.
 *   2. coach    — dashboard/training guide: points at and
 *                 highlights real sections, walks practice steps.
 *   3. research — concepts with evidence labels (VERIFIED /
 *                 ESTIMATED / DELAYED / PROPOSED / UNVERIFIABLE /
 *                 AI INTERPRETATION), sources and disagreement.
 *
 * Primary: POST /api/trader-intelligence/chat persona="teacher"
 * (existing Render gateway, read-only, keys server-side only).
 * Fallback: this expanded SCRIPTED/CONTEXT curriculum composition,
 * labeled, never dressed as AI. The Teacher NEVER buys/sells:
 * execution requests cross-link to THE ENFORCER Command desk.
 * Pure logic, CommonJS for node --test.
 */

const TEACHER_ROLES = ["lesson", "coach", "research"];

const { wantsDetails, offerLine, classifyIntent, ASK_ANYTHING, suggestionChips } = require("./conversationFocus");
// Any-question parity: Teacher reuses the same grounded intent
// answers (education framing + disclaimer stay Teacher's), so a
// question outside the curriculum still gets a real attempt.
const { intentAnswer } = require("./traderIntelligenceCopy");
const CHIP_SEED = new Date().getDate();
const TEACHER_TRADE_PERMISSION = false;

const TEACHER_AVATAR_SRC =
  "https://mrjosueayalaperez-dev.github.io/Mnqscalpstacks.-UNIVERSITY/gv2-en.jpg";
const TEACHER_AVATAR_ALT =
  "M&Q Teacher — navy and gold University teacher character, distinct from the emerald Enforcer";

const TEACHER_COPY = {
  en: {
    name: "TEACHER",
    roleLine: "Three-in-one: Lesson · Coach · Research",
    subtitle: "M&Q University teacher inside the dashboard — navy/gold, education-only. THE ENFORCER (emerald) is the separate execution-side character.",
    paperOnly: "EDUCATION ONLY · trade_permission=false · NEVER BUYS OR SELLS",
    greeting: "Hello, I am your M&Q Teacher. Three intelligences under one face: LESSON teaches the curriculum, COACH guides you around this dashboard and your training, RESEARCH weighs concepts with evidence labels. Ask me anything by voice or text, in English or Spanish — the chips are only suggestions. Education before execution, knowledge is the legacy.",
    roles: { lesson: "1 · LESSON", coach: "2 · COACH", research: "3 · RESEARCH" },
    roleNotes: {
      lesson: "Curriculum intelligence: Phase I modules, concept → example → check yourself. Full lessons live in M&Q University.",
      coach: "Training guide: I point at and highlight real dashboard sections and coach your practice steps. You press every button — I never click for you.",
      research: "Concept research with evidence labels: VERIFIED / ESTIMATED / DELAYED / PROPOSED / UNVERIFIABLE / AI INTERPRETATION, with sources and disagreement shown.",
    },
    roleChips: {
      lesson: suggestionChips("en", "lesson", CHIP_SEED),
      coach: suggestionChips("en", "coach", CHIP_SEED),
      research: suggestionChips("en", "research", CHIP_SEED),
    },
    askAnything: ASK_ANYTHING.en,
    followUps: {
      lesson: ["Check yourself: quiz me", "Next lesson: candlesticks", "Coach me on the charts"],
      coach: ["Show me the risk section", "Show me Oversight", "Lesson: why WAIT?"],
      research: ["Research the feed truth", "What do agents disagree on?", "Lesson: market structure"],
    },
    placeholders: {
      lesson: "Ask me anything — a lesson or concept (EN/ES)…",
      coach: "Ask me anything — show me a section, guide my practice…",
      research: "Ask me anything — research a concept or label…",
    },
    ask: "Ask",
    thinking: "Teacher is thinking…",
    speak: "Speak answer",
    stopSpeak: "Stop",
    voice: "Voice question for Teacher",
    listening: "Listening…",
    statusIdle: "Ready — ask me anything by voice or text (EN/ES); chips are only suggestions",
    statusListening: "Listening to you…",
    statusThinking: "Preparing your lesson…",
    statusSpeaking: "Teaching aloud…",
    autoSpeak: "Auto-speak answers",
    sourceScripted: "SCRIPTED/CONTEXT",
    openUniversity: "Open M&Q University",
    toEnforcer: "Execution → THE ENFORCER",
    toEnforcerNote: "Buying/selling is not my job — I never place or prepare orders. For paper command practice, cross to THE ENFORCER (emerald) Command desk; it prepares a card and waits for your explicit confirmation.",
    disclaimer: "Education and simulation only — not financial advice, not a signal, no profit promises. Teacher trade_permission=false: I cannot buy, sell, arm, flatten or approve anything. Paper practice lives with THE ENFORCER Command / Student Training; Apex evaluations stay manual-only.",
    coachShowing: "Showing you",
    coachNotFound: "I could not find that section in this view — nothing invented. Try: charts, indicators, DOM, agents, Oversight, risk, journal.",
    you: "You",
  },
  es: {
    name: "TEACHER",
    roleLine: "Tres en uno: Lección · Coach · Investigación",
    subtitle: "Maestro de M&Q University dentro del panel — azul marino/dorado, solo educación. EL EJECUTOR (esmeralda) es el personaje separado del lado de ejecución.",
    paperOnly: "SOLO EDUCACIÓN · trade_permission=false · NUNCA COMPRA NI VENDE",
    greeting: "Hola, soy tu maestro de M&Q. Tres inteligencias bajo un rostro: LECCIÓN enseña el currículo, COACH te guía por este panel y tu entrenamiento, INVESTIGACIÓN pesa conceptos con etiquetas de evidencia. Pregúntame lo que sea por voz o texto, en inglés o español — los botones son solo sugerencias. Educación antes que ejecución, el conocimiento es el legado.",
    roles: { lesson: "1 · LECCIÓN", coach: "2 · COACH", research: "3 · INVESTIGACIÓN" },
    roleNotes: {
      lesson: "Inteligencia de currículo: módulos Fase I, concepto → ejemplo → compruébate. Las lecciones completas viven en M&Q University.",
      coach: "Guía de entrenamiento: señalo y resalto secciones reales del panel y guío tu práctica. Tú presionas cada botón — yo nunca hago clic por ti.",
      research: "Investigación de conceptos con etiquetas de evidencia: VERIFIED / ESTIMATED / DELAYED / PROPOSED / UNVERIFIABLE / AI INTERPRETATION, con fuentes y desacuerdo visibles.",
    },
    roleChips: {
      lesson: suggestionChips("es", "lesson", CHIP_SEED),
      coach: suggestionChips("es", "coach", CHIP_SEED),
      research: suggestionChips("es", "research", CHIP_SEED),
    },
    askAnything: ASK_ANYTHING.es,
    followUps: {
      lesson: ["Compruébate: hazme un quiz", "Siguiente lección: velas", "Guíame en los gráficos"],
      coach: ["Muéstrame la sección de riesgo", "Muéstrame Oversight", "Lección: ¿por qué ESPERAR?"],
      research: ["Investiga la verdad del feed", "¿En qué discrepan los agentes?", "Lección: estructura de mercado"],
    },
    placeholders: {
      lesson: "Pregúntame lo que sea — una lección o concepto (EN/ES)…",
      coach: "Pregúntame lo que sea — muéstrame una sección, guía mi práctica…",
      research: "Pregúntame lo que sea — investiga un concepto o etiqueta…",
    },
    ask: "Preguntar",
    thinking: "El maestro está pensando…",
    speak: "Escuchar respuesta",
    stopSpeak: "Detener",
    voice: "Pregunta por voz al maestro",
    listening: "Escuchando…",
    statusIdle: "Listo — pregúntame lo que sea por voz o texto (EN/ES); los botones son solo sugerencias",
    statusListening: "Te escucho…",
    statusThinking: "Preparando tu lección…",
    statusSpeaking: "Enseñando en voz alta…",
    autoSpeak: "Leer respuestas en voz alta",
    sourceScripted: "SCRIPTED/CONTEXT",
    openUniversity: "Abrir M&Q University",
    toEnforcer: "Ejecución → EL EJECUTOR",
    toEnforcerNote: "Comprar/vender no es mi trabajo — nunca coloco ni preparo órdenes. Para práctica de comando paper, cruza a la mesa COMANDO de EL EJECUTOR (esmeralda); prepara una tarjeta y espera tu confirmación explícita.",
    disclaimer: "Solo educación y simulación — no es asesoramiento financiero, no es una señal, sin promesas de ganancias. Teacher trade_permission=false: no puedo comprar, vender, armar, cerrar ni aprobar nada. La práctica paper vive con COMANDO de EL EJECUTOR / Entrenamiento; las evaluaciones Apex siguen solo manuales.",
    coachShowing: "Te muestro",
    coachNotFound: "No encontré esa sección en esta vista — nada inventado. Prueba: gráficos, indicadores, DOM, agentes, Oversight, riesgo, diario.",
    you: "Tú",
  },
};

function normalizeTeacherRole(value) {
  const role = String(value || "").trim().toLowerCase();
  return TEACHER_ROLES.includes(role) ? role : "lesson";
}

const EXECUTION_RE =
  /^(teacher[, ]+|maestro[, ]+)?(please\s+|por favor\s+)?(buy|sell|close|compra|comprar|vende|vender|cierra|cerrar)\b|\b(place|submit|execute|arm|flatten)\b[^.?!]{0,40}\b(order|trade|position|mnq)\b|\b(coloca|ejecuta|arma|cierra)\b[^.?!]{0,40}\b(orden|operaci[oó]n|posici[oó]n|mnq)\b|\b(go|enter|open|abre|entra)\s+(long|short|largo|corto)\b/i;

function isTeacherExecutionRequest(input) {
  return EXECUTION_RE.test(String(input || ""));
}

/** Route typed/spoken input to a Teacher role; null = keep current. */
function classifyTeacherRole(input) {
  const q = String(input || "").trim().toLowerCase();
  if (!q) return null;
  if (/^(lesson|lesson mode|lección|leccion|modo lección|modo leccion)$/.test(q) ||
      /\b(switch to|modo|cambia a)\s+(lesson|lección|leccion)\b/.test(q)) return { role: "lesson", kind: "role_switch" };
  if (/^(coach|coach mode|guía|guia|modo coach)$/.test(q) ||
      /\b(switch to|modo|cambia a)\s+(coach|guía|guia)\b/.test(q)) return { role: "coach", kind: "role_switch" };
  if (/^(research|research mode|investigación|investigacion|modo investigación|modo investigacion)$/.test(q) ||
      /\b(switch to|modo|cambia a)\s+(research|investigación|investigacion)\b/.test(q)) return { role: "research", kind: "role_switch" };
  if (/^(show|open|go to|point to|highlight|muestra|muéstrame|muestrame|abre|ve a|señala|resalta|guíame|guiame|coach me|guide me)\b/.test(q)) {
    return { role: "coach", kind: "coach_show" };
  }
  if (/\b(research|investiga|evidence|evidencia|verified|verificado|estimated|estimado|unverifiable|disagree|discrep|source|fuente|label|etiqueta)\b/.test(q)) {
    return { role: "research", kind: "research" };
  }
  if (/\b(teach|lesson|learn|explain|quiz|enséñame|ensenamé|enseña|lección|leccion|aprend|explica|concepto|concept)\b/.test(q)) {
    return { role: "lesson", kind: "lesson" };
  }
  return null;
}

/* Expanded curriculum concept library (Phase I). Each answer:
   concept -> example -> check yourself, EN/ES. */
const CONCEPTS = [
  { id: "vwap-ema", re: /vwap|ema|indicator|indicador/,
    en: ["LESSON · VWAP & EMA21 (Phase I, Modules 3–4)", "Concept: red VWAP is session location — where the average traded price sits; white EMA21 is the spine — short-term trend context. Neither is permission to enter.", "Example on this dashboard: price above a rising EMA21 but far above VWAP is extended, not 'strong buy' — location warns you are chasing. Orange is last price; bubbles are ESTIMATED, not BigTrades.", "Check yourself: if price is mid-range and stretched from VWAP, what does discipline say? (WAIT — location first.)"],
    es: ["LECCIÓN · VWAP y EMA21 (Fase I, Módulos 3–4)", "Concepto: el VWAP rojo es ubicación de sesión — dónde está el precio promedio operado; la EMA21 blanca es la columna — contexto de tendencia corta. Ninguno es permiso para entrar.", "Ejemplo en este panel: precio sobre una EMA21 subiendo pero lejos del VWAP está extendido, no es 'compra fuerte' — la ubicación avisa que persigues. Naranja es último precio; las burbujas son ESTIMADAS, no BigTrades.", "Compruébate: si el precio está en el centro del rango y estirado del VWAP, ¿qué dice la disciplina? (ESPERAR — ubicación primero.)"] },
  { id: "range-wait", re: /range|rango|wait|espera|boundary|l[ií]mite|15m|structure|estructura|support|resistance|soporte|resistencia/,
    en: ["LESSON · The 15m range & WAIT (Phase I, Module 5)", "Concept: Strategy B waits at the 15-minute range boundaries; mid-range is no-man's land where reward is poor and stops are unclear. WAIT is a position.", "Example: at the upper boundary with rejection and 15m/5m/1m agreement, a paper plan can be studied; in the middle, the same candle means nothing.", "Check yourself: name the two boundaries before any plan. If you cannot, you are not ready — study, don't press."],
    es: ["LECCIÓN · El rango 15m y ESPERAR (Fase I, Módulo 5)", "Concepto: la Estrategia B espera en los límites del rango de 15 minutos; el centro es tierra de nadie donde la recompensa es pobre y el stop no es claro. ESPERAR es una posición.", "Ejemplo: en el límite superior con rechazo y acuerdo 15m/5m/1m, un plan paper se puede estudiar; en el centro, la misma vela no significa nada.", "Compruébate: nombra los dos límites antes de cualquier plan. Si no puedes, no estás listo — estudia, no presiones."] },
  { id: "risk", re: /risk|riesgo|369|600|stop|size|tamaño|position sizing/,
    en: ["LESSON · Risk first (Phase I, Module 6)", "Concept: planned risk before entry — 1 MNQ, $369 maximum planned risk per paper trade including fees/slippage, $600 daily max loss, stop never widened to fit the cap.", "Example: a structural stop that needs $450 does not get squeezed to $369 — the trade is skipped. The cap protects the account; the stop protects the idea; both must agree.", "Check yourself: what is your planned risk in dollars before you look at the target? If you don't know, stop and compute."],
    es: ["LECCIÓN · Riesgo primero (Fase I, Módulo 6)", "Concepto: riesgo planificado antes de entrar — 1 MNQ, $369 de riesgo máximo planificado por operación paper con comisiones/deslizamiento, $600 de pérdida diaria máxima, el stop nunca se amplía para caber.", "Ejemplo: un stop estructural que necesita $450 no se comprime a $369 — la operación se salta. El límite protege la cuenta; el stop protege la idea; ambos deben acordar.", "Compruébate: ¿cuál es tu riesgo planificado en dólares antes de mirar el objetivo? Si no lo sabes, detente y calcula."] },
  { id: "candles", re: /candle|vela|engulf|envolvente|wick|mecha|price action|acción del precio/,
    en: ["LESSON · Candlesticks in context (Phase I, Module 2)", "Concept: bodies show commitment, wicks show rejection, indecision candles show balance — meaning comes from location, never shape alone.", "Example: a bullish engulfing candle at the lower 15m boundary after rejection is a study-worthy confirmation; the same candle mid-range is noise.", "Check yourself: where is the candle, what did it reject, and do 15m/5m/1m agree?"],
    es: ["LECCIÓN · Velas en contexto (Fase I, Módulo 2)", "Concepto: los cuerpos muestran compromiso, las mechas rechazo, las velas de indecisión equilibrio — el significado viene de la ubicación, nunca de la forma sola.", "Ejemplo: una vela envolvente alcista en el límite inferior 15m tras rechazo es confirmación digna de estudio; la misma vela en el centro es ruido.", "Compruébate: ¿dónde está la vela, qué rechazó, y acuerdan 15m/5m/1m?"] },
  { id: "futures", re: /future|futuro|contract|contrato|tick|point|punto|mnq|leverage|apalancamiento/,
    en: ["LESSON · Futures fundamentals (Phase I, Module 1)", "Concept: MNQ is the micro Nasdaq-100 future — $2 per point, $0.50 per tick (0.25 point). Leverage magnifies both directions, which is why planned risk is written before entry.", "Example: a 40-tick stop on 1 MNQ is 10 points = $20 planned risk before fees — small numbers, real discipline.", "Check yourself: convert any stop in ticks to dollars out loud before studying a setup."],
    es: ["LECCIÓN · Fundamentos de futuros (Fase I, Módulo 1)", "Concepto: MNQ es el micro futuro del Nasdaq-100 — $2 por punto, $0.50 por tick (0.25 puntos). El apalancamiento magnifica ambas direcciones, por eso el riesgo planificado se escribe antes de entrar.", "Ejemplo: un stop de 40 ticks en 1 MNQ son 10 puntos = $20 de riesgo planificado antes de comisiones — números pequeños, disciplina real.", "Compruébate: convierte cualquier stop en ticks a dólares en voz alta antes de estudiar una configuración."] },
  { id: "psychology", re: /psychology|psicolog|discipline|disciplina|journal|diario|emotion|emocion|patience|paciencia|quiz/,
    en: ["LESSON · Psychology & journal (Phase I, Modules 7–8)", "Concept: measure process, not outcome. Journal every decision — setup, location, planned risk, what you felt, what the rules said.", "Example: a skipped mid-range trade journaled as 'WAIT per rules' is a win for process even with $0 P&L.", "Check yourself (quiz): a setup wins but broke the $369 cap — good trade or bad process? (Bad process. Process is the legacy.)"],
    es: ["LECCIÓN · Psicología y diario (Fase I, Módulos 7–8)", "Concepto: mide el proceso, no el resultado. Registra cada decisión — configuración, ubicación, riesgo planificado, qué sentiste, qué dijeron las reglas.", "Ejemplo: una operación saltada en el centro registrada como 'ESPERAR según reglas' es una victoria de proceso aunque el P&L sea $0.", "Compruébate (quiz): una configuración gana pero rompió el límite de $369 — ¿buena operación o mal proceso? (Mal proceso. El proceso es el legado.)"] },  { id: "six-gates", re: /six gates|seis puertas|strategy a|estrategia a/,
    en: ["LESSON · Strategy A — the Six Gates", "Concept: attended/manual checklist — 1 location at a center S/R zone, 2 activity, 3 candle close, 4 retest/no-chase, 5 alignment 15m→5m→1m with EMA21 and VWAP agreeing, 6 risk inside the cap. All six or WAIT.", "Check yourself: which gate fails most often in your journal? That is your next lesson."],
    es: ["LECCIÓN · Estrategia A — las Seis Puertas", "Concepto: lista atendida/manual — 1 ubicación en zona central S/R, 2 actividad, 3 cierre de vela, 4 retest sin perseguir, 5 alineación 15m→5m→1m con EMA21 y VWAP de acuerdo, 6 riesgo dentro del límite. Las seis o ESPERAR.", "Compruébate: ¿qué puerta falla más en tu diario? Esa es tu próxima lección."] },
  { id: "margin", re: /\bmargin\b|margen/,
    en: ["LESSON · Margin, simply", "Concept: margin is the broker deposit required to hold a futures position; it varies by broker/time and is NOT your maximum risk. Planned risk is separate and written first.", "Check yourself: in paper here, what rules instead? ($369 per trade, $600 daily, 1 MNQ.)"],
    es: ["LECCIÓN · Margen, simple", "Concepto: el margen es el depósito que el bróker exige para mantener una posición de futuros; varía por bróker/hora y NO es tu riesgo máximo. El riesgo planificado es separado y se escribe primero.", "Compruébate: en paper aquí, ¿qué manda en su lugar? ($369 por operación, $600 diario, 1 MNQ.)"] },
  { id: "session", re: /session|sesión|sesion|flatten|last entry|última entrada|ultima entrada|what time|a qué hora|a que hora/,
    en: ["LESSON · Session clock (ET)", "Concept: paper day last entry 3:15 PM, flatten 3:30 PM; evening from 6:00 PM, last entry 3:45 AM, flatten 4:00 AM. The clock is a risk rule.", "Check yourself: is it inside an entry window right now? If not, study — do not press."],
    es: ["LECCIÓN · Reloj de sesión (ET)", "Concepto: paper día última entrada 3:15 PM, cierre 3:30 PM; noche desde 6:00 PM, última entrada 3:45 AM, cierre 4:00 AM. El reloj es una regla de riesgo.", "Compruébate: ¿estás dentro de una ventana de entrada ahora? Si no, estudia — no presiones."] },
];


const RESEARCH_TOPICS = [
  { id: "dom", re: /dom|depth|profundidad|footprint|delta|bubble|burbuja|bigtrades/,
    en: ["RESEARCH · Is the DOM real depth?", "ESTIMATED: DOM/footprint/delta/volume bubbles here are derived from delayed bars — not true depth, not BigTrades tick prints. VERIFIED: the labels say so on the panel. UNVERIFIABLE: any claim of real order-book imbalance from this feed.", "Use it as supporting context only; a licensed tape would be required to upgrade the label. Disagreement to watch: A3/A4/A5 estimates vs price location at the boundary."],
    es: ["INVESTIGACIÓN · ¿El DOM es profundidad real?", "ESTIMATED: DOM/footprint/delta/burbujas aquí derivan de velas retrasadas — no profundidad real, no impresiones BigTrades. VERIFIED: las etiquetas del panel lo dicen. UNVERIFIABLE: cualquier afirmación de desequilibrio real del libro desde este feed.", "Úsalo solo como contexto de apoyo; se requeriría una cinta licenciada para mejorar la etiqueta. Desacuerdo a vigilar: estimaciones A3/A4/A5 vs ubicación del precio en el límite."] },
  { id: "gamma", re: /gamma|flip|wall|muro/,
    en: ["RESEARCH · Gamma evidence", "DELAYED/supporting: A6 gamma levels (flip, call/put walls) are delayed structure, not a signal. NO_DATA cycles are stated, never filled in. AI INTERPRETATION: walls may act as magnets/pins — that is interpretation, not verified fact.", "Verify: as_of timestamp, spot vs flip, and whether A8 flags a discrepancy before leaning on it."],
    es: ["INVESTIGACIÓN · Evidencia de gamma", "DELAYED/de apoyo: los niveles gamma A6 (flip, muros call/put) son estructura retrasada, no una señal. Los ciclos NO_DATA se declaran, nunca se rellenan. AI INTERPRETATION: los muros pueden actuar como imanes — eso es interpretación, no hecho verificado.", "Verifica: marca as_of, spot vs flip, y si A8 marca discrepancia antes de apoyarte en ello."] },
  { id: "feed", re: /feed|delayed|retras|stale|fresh|frescura|verified|verificado|estimated|estimado|label|etiqueta|evidence|evidencia|disagree|discrep|agent|agente/,
    en: ["RESEARCH · Evidence labels on this dashboard", "VERIFIED: journal rows and operator state read from the backend. DELAYED: the market feed unless a licensed tape is connected. ESTIMATED: DOM/footprint/bubbles from bars. PROPOSED: analyst ideas awaiting proof. UNVERIFIABLE: A7 legs or claims A8 could not re-derive. AI INTERPRETATION: any narrative — including mine — over that evidence.", "Rule: never upgrade a label in your head. If it says ESTIMATED, plan like it is estimated."],
    es: ["INVESTIGACIÓN · Etiquetas de evidencia en este panel", "VERIFIED: filas del diario y estado del operador leídos del backend. DELAYED: el feed de mercado salvo cinta licenciada conectada. ESTIMATED: DOM/footprint/burbujas desde velas. PROPOSED: ideas del analista esperando prueba. UNVERIFIABLE: patas A7 o afirmaciones que A8 no pudo re-derivar. AI INTERPRETATION: cualquier narrativa — incluida la mía — sobre esa evidencia.", "Regla: nunca mejores una etiqueta en tu cabeza. Si dice ESTIMATED, planifica como estimado."] },
];

const COACH_SECTIONS = {
  charts: { en: "the three charts — 1m ENTRY, 5m, 15m RANGE. Read top to bottom: trigger, agreement, boundary.", es: "los tres gráficos — 1m ENTRADA, 5m, 15m RANGO. Lee de arriba abajo: gatillo, acuerdo, límite." },
  indicators: { en: "the indicator panel — red VWAP (location), white EMA21 (spine), orange last price, ESTIMATED bubbles, RSI off by founder layout.", es: "el panel de indicadores — VWAP rojo (ubicación), EMA21 blanca (columna), último precio naranja, burbujas ESTIMADAS, RSI apagado por diseño del fundador." },
  dom: { en: "the DOM/footprint view — remember ESTIMATED from the delayed tape, not true depth. DISPLAY-ONLY lines are not journal trades.", es: "la vista DOM/footprint — recuerda ESTIMADO desde la cinta retrasada, no profundidad real. Las líneas DISPLAY-ONLY no son operaciones del diario." },
  agents: { en: "Agent Context A1–A9 — the evidence room. Supporting only; no agent grants trade permission; disagreement is shown.", es: "Contexto de Agentes A1–A9 — la sala de evidencia. Solo apoyo; ningún agente otorga permiso; el desacuerdo se muestra." },
  oversight: { en: "Connect Oversight — governance: health, registry, progress, discrepancies, audit. Observe-and-report only.", es: "Connect Oversight — gobernanza: salud, registro, progreso, discrepancias, auditoría. Solo observa e informa." },
  risk: { en: "the risk/execution area — study the labels: 1 MNQ, $369 planned cap, $600 daily, paper only. I coach the reading; THE ENFORCER handles paper command practice.", es: "el área de riesgo/ejecución — estudia las etiquetas: 1 MNQ, límite planificado $369, $600 diario, solo paper. Yo guío la lectura; EL EJECUTOR maneja la práctica de comando paper." },
  journal: { en: "the journal/training area — review decisions, not just P&L. Process notes are the lesson.", es: "el área de diario/entrenamiento — revisa decisiones, no solo P&L. Las notas de proceso son la lección." },
  external: { en: "External AI Integration — independent consultation with an approved, timestamped, secrets-free context package. No external AI can authorize anything.", es: "Integración de IA Externa — consulta independiente con paquete de contexto aprobado, con marca de tiempo y sin secretos. Ninguna IA externa puede autorizar nada." },
};

function coachSectionFor(input) {
  const q = String(input || "").toLowerCase();
  const map = [
    ["indicators", /indicator|vwap|ema|bubble|indicador|burbuja/],
    ["dom", /\bdom\b|footprint|delta|volume profile|depth|profundidad/],
    ["oversight", /oversight|connect|governance|supervisi|gobernanza/],
    ["agents", /agent|agente|director/],
    ["external", /external ai|chatgpt|grok|copilot|ia externa/],
    ["journal", /journal|diario|training|entrenamiento|practice|práctica|practica/],
    ["risk", /risk|riesgo|execution|ejecución|ejecucion|position|posición|posicion/],
    ["charts", /chart|gráfic|grafic|candle|vela/],
  ];
  for (const [section, re] of map) if (re.test(q)) return section;
  return null;
}

/**
 * Expanded SCRIPTED/CONTEXT Teacher answer. payload may carry
 * { agentContext } for a grounded research line; missing stays
 * missing. Never a directional call, never an order.
 */
function buildTeacherFallbackAnswer(role, question, payload, lang) {
  const t = TEACHER_COPY[lang] || TEACHER_COPY.en;
  const r = normalizeTeacherRole(role);
  const head = `[${t.sourceScripted} · TEACHER ${r} · trade_permission=false]`;
  if (isTeacherExecutionRequest(question)) {
    return [head, t.toEnforcerNote, "", t.disclaimer].join("\n");
  }
  const q = String(question || "").toLowerCase();
  let body = null;
  const intent = classifyIntent(question);
  if (intent === "greeting" || intent === "help") {
    body = [t.greeting, ASK_ANYTHING[lang] || ASK_ANYTHING.en, offerLine("help", lang)];
  } else if (intent !== "unknown" && intent !== "generic" && intent !== "details"
      && !CONCEPTS.some((x) => x.re.test(q))
      && !(r === "research" && RESEARCH_TOPICS.some((x) => x.re.test(q)))
      && !(r === "coach" && coachSectionFor(q))) {
    // Known topic outside the curriculum scripts: same grounded
    // answer, Teacher framing. Education-only, never an order.
    body = intentAnswer(intent, question, payload || {}, lang);
  } else if (intent === "unknown" && String(question || "").trim()) {
    const topic = String(question).trim().replace(/\?+$/, "");
    body = lang === "es"
      ? [`Buena pregunta — es abierta, no un botón. Sobre "${topic.slice(0, 90)}": la conecto con lo verificable del currículo y el panel, con etiquetas honestas.`,
         "Lo que no pueda verificar lo declaro UNVERIFIABLE y no lo invento; la narrativa es AI INTERPRETATION.",
         offerLine("unknown", lang)]
      : [`Good question — that is an open question, not a chip. On "${topic.slice(0, 90)}", I connect it to what is verifiable in the curriculum and dashboard, with honest labels.`,
         "Anything I cannot verify I state as UNVERIFIABLE and do not invent; narrative is AI INTERPRETATION.",
         offerLine("unknown", lang)];
  }
  if (body) {
    // any-question body already composed above
  } else if (r === "coach") {
    const section = coachSectionFor(q);
    if (section && COACH_SECTIONS[section]) {
      body = [
        (lang === "es" ? "COACH · " : "COACH · ") + t.coachShowing + ": " + COACH_SECTIONS[section][lang],
        lang === "es"
          ? "Tu turno: dime qué ves ahí — ubicación, etiqueta de evidencia y qué regla aplica. Yo corrijo el proceso, tú presionas los botones."
          : "Your turn: tell me what you see there — location, evidence label, and which rule applies. I correct the process, you press the buttons.",
      ];
    } else {
      body = lang === "es"
        ? ["COACH · Guía de entrenamiento", "Pídeme: muéstrame los gráficos / indicadores / DOM / agentes / Oversight / riesgo / diario — resalto la sección real y te guío paso a paso. Para práctica paper de comando, cruza a EL EJECUTOR; yo nunca opero."]
        : ["COACH · Training guide", "Ask me: show me the charts / indicators / DOM / agents / Oversight / risk / journal — I highlight the real section and coach you step by step. For paper command practice, cross to THE ENFORCER; I never trade."];
    }
  } else if (r === "research") {
    // Conversation focus (Dec 20): answer the exact research topic
    // first, concisely; full evidence walk only on detail request.
    // No agent/gamma/journal dump unless that was the question.
    const topic = RESEARCH_TOPICS.find((x) => x.re.test(q));
    const full = topic ? topic[lang] : RESEARCH_TOPICS[2][lang];
    body = wantsDetails(question)
      ? full.slice()
      : [full[0], full[1], offerLine("search_research", lang)];
    const ctx = payload && payload.agentContext;
    if (wantsDetails(question)) {
      body = body.concat([
        ctx && ctx.generated_at
          ? (lang === "es" ? `Contexto de agentes as_of=${ctx.generated_at} (DELAYED/ESTIMATED según etiqueta).` : `Agent context as_of=${ctx.generated_at} (DELAYED/ESTIMATED per label).`)
          : (lang === "es" ? "Contexto de agentes: NO DISPONIBLE en este ciclo — declarado, no inventado." : "Agent context: UNAVAILABLE this cycle — stated, not invented."),
      ]);
    }
  } else {
    const concept = CONCEPTS.find((x) => x.re.test(q));
    // Direct lesson first: title + concept, then ONE offer. The
    // example + check-yourself walk is detail, on request.
    body = concept
      ? (wantsDetails(question)
          ? concept[lang]
          : [concept[lang][0], concept[lang][1], offerLine("teach_topic", lang)])
      : (lang === "es"
      ? ["LECCIÓN · Currículo Fase I (8 módulos)", "1 Fundamentos de futuros · 2 Velas · 3 EMA · 4 VWAP/RSI · 5 Estructura/rango 15m · 6 Riesgo $369/$600 · 7 Psicología/diario · 8 Simulación. Pide un tema — 'enséñame VWAP' — y te doy concepto → ejemplo → compruébate. Lecciones completas en M&Q University."]
      : ["LESSON · Phase I curriculum (8 modules)", "1 Futures fundamentals · 2 Candlesticks · 3 EMA · 4 VWAP/RSI · 5 Structure/15m range · 6 Risk $369/$600 · 7 Psychology/journal · 8 Simulation. Ask a topic — 'teach me VWAP' — for concept → example → check yourself. Full lessons in M&Q University."]);
  }
  const sources = lang === "es"
    ? "Fuentes: currículo publicado Fase I de M&Q University; etiquetas VERIFIED/ESTIMATED/DELAYED/PROPOSED/UNVERIFIABLE/AI INTERPRETATION. Solo educación — sin herramientas de escritura, sin órdenes."
    : "Sources: published M&Q University Phase I curriculum; labels VERIFIED/ESTIMATED/DELAYED/PROPOSED/UNVERIFIABLE/AI INTERPRETATION. Education-only — no write tools, no orders.";
  return [head, ...body, "", sources, "", t.disclaimer].join("\n");
}

module.exports = {
  TEACHER_ROLES,
  TEACHER_TRADE_PERMISSION,
  TEACHER_AVATAR_SRC,
  TEACHER_AVATAR_ALT,
  TEACHER_COPY,
  normalizeTeacherRole,
  classifyTeacherRole,
  isTeacherExecutionRequest,
  coachSectionFor,
  COACH_SECTIONS,
  buildTeacherFallbackAnswer,
};
