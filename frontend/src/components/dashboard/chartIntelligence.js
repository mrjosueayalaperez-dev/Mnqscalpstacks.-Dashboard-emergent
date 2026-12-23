/**
 * Complete chart intelligence (founder clarification Dec 23, 2026) — pure logic.
 *
 * Every chart on the dashboard gets a TEACH explanation built ONLY from
 * supplied values. Missing feed = stated missing, never invented.
 * Feed classes are never upgraded: SPX500 CFD proxy and delayed Yahoo
 * are NEVER labeled real-time CME futures. Order-flow concepts
 * (footprint/delta/absorption/DOM/BigTrades) teach only when a real
 * connected source flag is supplied; otherwise they report the missing
 * feed. Entry/stop/TP1/TP2 stay a separate trade-setup visualization.
 * Paper only; nothing here can trade.
 *
 * CommonJS so node --test loads it exactly as the app bundles it.
 */

const FEED_CLASSES = {
  cme_realtime_linkout: {
    en: "CME real-time — inside TradingView only (founder subscription, display-only, never ingested)",
    es: "CME en tiempo real — solo dentro de TradingView (suscripción del fundador, solo visual, nunca ingerido)",
    realtime: true, ingested: false,
  },
  delayed_yahoo: {
    en: "Delayed Yahoo supplied tape — NOT real-time CME futures",
    es: "Cinta Yahoo retrasada — NO es futuros CME en tiempo real",
    realtime: false, ingested: true,
  },
  spx500_proxy: {
    en: "SPX500 CFD proxy embed — NOT ES/MES CME futures, NOT real-time CME",
    es: "Proxy CFD SPX500 — NO es futuros CME ES/MES, NO es CME en tiempo real",
    realtime: false, ingested: false,
  },
  estimated: {
    en: "ESTIMATED from bar volume — not tick/BigTrades order flow",
    es: "ESTIMADO desde volumen de vela — no es flujo tick/BigTrades",
    realtime: false, ingested: false,
  },
  missing: {
    en: "Feed not connected — unavailable, not estimated",
    es: "Fuente no conectada — no disponible, no estimado",
    realtime: false, ingested: false,
  },
};

/** Classify a raw source string; proxy/delayed can never become realtime. */
function classifyFeed(source) {
  const s = String(source || "").toLowerCase();
  if (s.includes("spx500") || s.includes("capitalcom") || s.includes("proxy")) return "spx500_proxy";
  if (s.includes("yahoo") || s.includes("delayed") || s.includes("supplied") || s.includes("stale")) return "delayed_yahoo";
  if (s.includes("estimated") || s.includes("est")) return "estimated";
  if (s === "massive:live") return "cme_realtime_linkout"; // licensed live only, still labeled by source
  if (s.includes("tradingview") || s.includes("cme")) return "cme_realtime_linkout";
  return "missing";
}

const CHART_CATALOG = [
  { id: "main-es", feed: "spx500_proxy", instrument: "ES (via SPX500 CFD proxy)",
    title: { en: "Main ES chart (above)", es: "Gráfico principal ES (arriba)" },
    what: { en: "The big structure chart. Candles show ES-proxy price path; EMA8 blue is fast direction, EMA21 white is the spine, VWAP red is session fair value.", es: "El gráfico grande de estructura. Velas del proxy ES; EMA8 azul dirección rápida, EMA21 blanca columna, VWAP rojo valor justo de sesión." },
    why: { en: "Sets location: above VWAP+EMA21 favors longs, below favors shorts; it never authorizes a trade alone.", es: "Define ubicación: sobre VWAP+EMA21 favorece largos, debajo cortos; nunca autoriza solo." } },
  { id: "es-card", feed: "spx500_proxy", instrument: "ES (via SPX500 CFD proxy)",
    title: { en: "ES card", es: "Tarjeta ES" },
    what: { en: "1m ES-proxy card for trigger timing; live CME ES opens in TradingView.", es: "Tarjeta ES proxy 1m para el gatillo; ES CME en vivo abre en TradingView." },
    why: { en: "ES is the steadier index; an ES trigger can confirm or warn against the MNQ setup (divergence = warning, not auto-reject).", es: "ES es el índice más estable; su gatillo confirma o advierte contra MNQ (divergencia = aviso)." } },
  { id: "mes-card", feed: "spx500_proxy", instrument: "MES (via SPX500 CFD proxy)",
    title: { en: "MES card", es: "Tarjeta MES" },
    what: { en: "Micro ES card, same SPX500 proxy embed; MES live CME is link-out only.", es: "Tarjeta Micro ES, mismo proxy SPX500; MES CME en vivo solo enlace." },
    why: { en: "Same ES structure at micro size — education/sizing reference; paper execution stays 1 MNQ.", es: "Misma estructura ES en micro — referencia educativa; paper sigue 1 MNQ." } },
  { id: "signal-1m", feed: "delayed_yahoo", instrument: "MNQ paper tape",
    title: { en: "Native 1m · ENTRY", es: "Nativo 1m · ENTRADA" },
    what: { en: "1-minute MNQ candles from the delayed supplied tape with EMA8/EMA21/VWAP, volume and EST bubbles. This is the trigger timeframe.", es: "Velas MNQ 1m de la cinta retrasada con EMA8/EMA21/VWAP, volumen y burbujas EST. Es el gatillo." },
    why: { en: "Strategy B entry needs the 1m engulfing/trigger at a boundary — mid-range 1m moves are WAIT.", es: "La entrada B necesita gatillo 1m en un límite — en medio del rango es ESPERAR." } },
  { id: "signal-5m", feed: "delayed_yahoo", instrument: "MNQ paper tape",
    title: { en: "Native 5m · BIAS", es: "Nativo 5m · SESGO" },
    what: { en: "5-minute MNQ candles: directional bias between the 15m range and the 1m trigger.", es: "Velas MNQ 5m: sesgo direccional entre el rango 15m y el gatillo 1m." },
    why: { en: "15m/5m/1m must agree or the answer is WAIT.", es: "15m/5m/1m deben coincidir o es ESPERAR." } },
  { id: "signal-15m", feed: "delayed_yahoo", instrument: "MNQ paper tape",
    title: { en: "Native 15m · RANGE", es: "Nativo 15m · RANGO" },
    what: { en: "15-minute MNQ candles: inner completed-15m close range and outer previous-day swing boundaries (TOP_LINE/BOTTOM_LINE).", es: "Velas MNQ 15m: rango interno de cierres 15m y límites externos swing del día anterior." },
    why: { en: "Boundaries define the setup: reversal target is the opposite boundary; stale range halts (R9).", es: "Los límites definen el setup: objetivo es el límite opuesto; rango obsoleto detiene (R9)." } },
  { id: "orderflow", feed: "estimated", instrument: "MNQ (estimated)",
    title: { en: "Order-flow view", es: "Vista de flujo" },
    what: { en: "Estimated buy/sell split from bar volume only. No tick, footprint, delta or absorption feed is connected.", es: "División compra/venta estimada solo de volumen. Sin feed tick, footprint, delta ni absorción." },
    why: { en: "Supporting context only — estimated flow can never confirm a Strategy B entry.", es: "Solo contexto — el flujo estimado nunca confirma una entrada B." } },
  { id: "dom", feed: "missing", instrument: "MNQ DOM",
    title: { en: "DOM ladder", es: "Escalera DOM" },
    what: { en: "Depth-of-market ladder. True DOM needs a licensed depth feed, which is not connected; displayed levels are estimated.", es: "Escalera de profundidad. DOM real necesita feed licenciado, no conectado; niveles estimados." },
    why: { en: "A3 DOM is ESTIMATED — it cannot validate liquidity or absorption until a real feed connects.", es: "A3 DOM es ESTIMADO — no valida liquidez ni absorción sin feed real." } },
  { id: "trade-setup", feed: "delayed_yahoo", instrument: "MNQ paper",
    title: { en: "Trade setup (entry/stop/TP1/TP2)", es: "Setup (entrada/stop/TP1/TP2)" },
    what: { en: "Separate setup visualization: entry, structural stop, official target, TP1/TP2 analytical levels. Display punch lines are DISPLAY-ONLY, not journal executions.", es: "Visualización separada: entrada, stop estructural, objetivo oficial, TP1/TP2 analíticos. Líneas DISPLAY, no ejecuciones." },
    why: { en: "One MNQ, $369 max planned risk, stop never widened; TP1/TP2 are not two executed exits.", es: "Un MNQ, riesgo máx $369, stop nunca se amplía; TP1/TP2 no son dos salidas ejecutadas." } },
];

const INDICATOR_TEACH = {
  candlesticks: { needs: null, en: "Each candle = open/high/low/close for its timeframe. Body = conviction, wick = rejection. Completed candles only for signals.", es: "Cada vela = apertura/máx/mín/cierre. Cuerpo = convicción, mecha = rechazo. Solo velas completadas." },
  ema8: { needs: null, en: "EMA8 (blue): fast average. Price above + rising = short-term up pressure; EMA8/EMA21 cross = direction signal.", es: "EMA8 (azul): promedio rápido. Precio encima y subiendo = presión alcista; cruce EMA8/EMA21 = dirección." },
  ema21: { needs: null, en: "EMA21 (white): the spine. Bounce/reject at EMA21 is the founder's scalp location; losing it flips bias.", es: "EMA21 (blanca): la columna. Rebote/rechazo ahí es la ubicación scalp; perderla cambia el sesgo." },
  vwap: { needs: null, en: "VWAP (red): session volume-weighted fair value. Above = buyers in control of location, below = sellers.", es: "VWAP (rojo): valor justo ponderado por volumen. Encima mandan compradores, debajo vendedores." },
  volume: { needs: null, en: "Bar volume: participation. Expansion on the trigger candle supports it; thin volume = weak confirmation.", es: "Volumen de vela: participación. Expansión en el gatillo apoya; volumen fino = confirmación débil." },
  structure: { needs: null, en: "Market structure: higher highs/lows = uptrend, lower highs/lows = downtrend, overlapping = range — trade boundaries, not middle.", es: "Estructura: máximos crecientes = alcista, decrecientes = bajista, solapado = rango — límites, no el medio." },
  swing: { needs: null, en: "Swing boundaries: INNER = current-session completed 15m close range; OUTER = previous-day swing high/low. Price trades the tier it tests.", es: "Límites swing: INTERNO = rango de cierres 15m de sesión; EXTERNO = swing del día anterior." },
  trend: { needs: null, en: "Trend = structure + EMA stack + VWAP side agreeing across 15m/5m/1m. Disagreement = WAIT.", es: "Tendencia = estructura + EMAs + lado VWAP coincidiendo en 15m/5m/1m. Desacuerdo = ESPERAR." },
  bubbles: { needs: "estimated", en: "EST bubbles: estimated from bar volume, labeled ESTIMATED — not BigTrades prints.", es: "Burbujas EST: estimadas de volumen, etiquetadas — no BigTrades." },
  candleSize: { needs: null, en: "Candle-size confirmation: an engulfing trigger candle larger than prior bars at a boundary supports entry; small/doji = no confirmation.", es: "Confirmación por tamaño: vela envolvente mayor en un límite apoya; pequeña/doji = sin confirmación." },
  footprint: { needs: "orderflow_feed", en: "Footprint needs tick bid/ask volume per price — feed not connected, unavailable.", es: "Footprint necesita volumen tick bid/ask — feed no conectado." },
  delta: { needs: "orderflow_feed", en: "Delta needs aggressor-classified trades — feed not connected, unavailable.", es: "Delta necesita operaciones clasificadas — feed no conectado." },
  absorption: { needs: "orderflow_feed", en: "Absorption needs DOM + tick flow — feeds not connected, unavailable.", es: "Absorción necesita DOM + tick — feeds no conectados." },
  dom: { needs: "dom_feed", en: "True DOM needs licensed depth — not connected; ladder shown is estimated.", es: "DOM real necesita profundidad licenciada — no conectado; escalera estimada." },
};

function num(v) { return typeof v === "number" && Number.isFinite(v) ? v : null; }
function fmt(v) { const n = num(v); return n === null ? null : n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }

/** Freshness line: instrument + source class + timestamp + age. Never upgrades. */
function freshnessLine(chart, ctx, lang) {
  const c = ctx || {};
  const feed = FEED_CLASSES[chart.feed] || FEED_CLASSES.missing;
  const price = fmt(c.price);
  const ts = c.timestamp ? String(c.timestamp) : (lang === "es" ? "hora no disponible" : "timestamp unavailable");
  const age = num(c.ageSeconds) !== null ? `${Math.round(c.ageSeconds)}s old` : (lang === "es" ? "edad desconocida" : "age unknown");
  return `${chart.instrument} · ${price ? price + " · " : ""}${feed[lang] || feed.en} · ${ts} · ${age}`;
}

/**
 * TEACH answer for one chart. ctx supplies ONLY real values:
 * {price, ema8, ema21, vwap, timestamp, ageSeconds, agents:[{id,status}],
 *  gates:{boundary,engulfing,alignment}, connected:{orderflow_feed,dom_feed}}
 * Anything absent is reported unavailable — never fabricated.
 */
function teachChart(chartId, ctx, lang) {
  const L = lang === "es" ? "es" : "en";
  const chart = CHART_CATALOG.find((c) => c.id === chartId);
  if (!chart) return null;
  const c = ctx || {};
  const cur = [];
  if (fmt(c.price)) cur.push(`price ${fmt(c.price)}`);
  if (fmt(c.ema8)) cur.push(`EMA8 ${fmt(c.ema8)}`);
  if (fmt(c.ema21)) cur.push(`EMA21 ${fmt(c.ema21)}`);
  if (fmt(c.vwap)) cur.push(`VWAP ${fmt(c.vwap)}`);
  if (num(c.price) !== null && num(c.ema8) !== null && num(c.ema21) !== null)
    cur.push(c.ema8 > c.ema21 ? "EMA8>EMA21 (up pressure)" : c.ema8 < c.ema21 ? "EMA8<EMA21 (down pressure)" : "EMA8=EMA21");
  if (num(c.price) !== null && num(c.vwap) !== null)
    cur.push(c.price > c.vwap ? "above VWAP" : c.price < c.vwap ? "below VWAP" : "at VWAP");
  const agents = Array.isArray(c.agents) && c.agents.length
    ? c.agents.map((a) => `${a.id || a.agent_id || "?"}:${a.status || "unknown"}`).join(" · ")
    : (L === "es" ? "observaciones de agentes no disponibles en esta vista" : "agent observations unavailable in this view");
  const g = c.gates || {};
  const gateVals = [g.boundary, g.engulfing, g.alignment];
  const verdict = gateVals.every((v) => v === true) ? "CONFIRMS Strategy B gates (paper)"
    : gateVals.some((v) => v === false) ? "REJECTS / WAIT — a Strategy B gate failed"
    : "WITHHOLDS — gate evidence incomplete, WAIT";
  const missing = [];
  if (!(c.connected && c.connected.orderflow_feed)) missing.push("footprint/delta/absorption/BigTrades feed");
  if (!(c.connected && c.connected.dom_feed)) missing.push("licensed DOM depth feed");
  if (chart.feed !== "cme_realtime_linkout") missing.push("real-time CME ingestion (link-out only)");
  return {
    id: chart.id, title: chart.title[L], instrument: chart.instrument,
    feedClass: chart.feed, feedLabel: (FEED_CLASSES[chart.feed] || FEED_CLASSES.missing)[L],
    freshness: freshnessLine(chart, c, L),
    what: chart.what[L],
    current: cur.length ? cur.join(" · ") : (L === "es" ? "datos actuales no disponibles" : "current data unavailable"),
    why: chart.why[L], agents, verdict, missingFeeds: missing,
    paperOnly: true,
  };
}

function teachIndicator(key, ctx, lang) {
  const L = lang === "es" ? "es" : "en";
  const d = INDICATOR_TEACH[key];
  if (!d) return null;
  const connected = (ctx && ctx.connected) || {};
  const available = !d.needs || d.needs === "estimated" || connected[d.needs] === true;
  return { key, available, estimated: d.needs === "estimated",
    text: available ? d[L] : d[L], missingFeed: available ? null : d.needs };
}

const TIMEFRAME_RELATIONSHIP = {
  en: "15m RANGE sets inner/outer boundaries → 5m BIAS must agree with direction → 1m ENTRY trigger (engulfing at boundary). Any disagreement = WAIT. ES trigger confirms/warns; MNQ paper executes.",
  es: "15m RANGO define límites → 5m SESGO debe coincidir → 1m gatillo ENTRADA. Desacuerdo = ESPERAR. ES confirma/advierte; MNQ paper ejecuta.",
};

/** Desktop/Android sync: allowlist only; strategy/risk/permission keys stripped. */
const SYNC_KEYS = ["interval", "indicators", "teachChartId", "lang"];
function serializeChartState(state) {
  const out = {};
  for (const k of SYNC_KEYS) if (state && state[k] !== undefined) out[k] = state[k];
  return out;
}
function mergeChartState(local, remote) {
  return { ...serializeChartState(local), ...serializeChartState(remote) };
}

module.exports = { FEED_CLASSES, CHART_CATALOG, INDICATOR_TEACH, TIMEFRAME_RELATIONSHIP,
  classifyFeed, freshnessLine, teachChart, teachIndicator, serializeChartState, mergeChartState };
