/** M&Q Market Structure Intelligence with memory (Dec 25, 2026) —
 * pure CommonJS, observe-only, beside Strategy B (never inside it).
 * Swing highs/lows (confirmed pivots only, causal), support/resistance
 * zones, developing range, real vs false breakout vs liquidity sweep,
 * retests of VWAP / EMA21 / broken levels / zones, room inside the
 * outer VWAP bands, mid-range breaks, continuation pullbacks, next
 * zone + space check.
 * Zone lifecycle memory (created/tested/rejected/broken/reclaimed
 * with timestamps) is FRONTEND LOCAL DERIVATION ONLY: recomputed each
 * poll from the delayed candle window. No backend persistence is
 * claimed; events outside the window are not remembered.
 * Execution only after founder approval + evidence — this module
 * grants neither: canPlaceOrders=false, execution=NONE,
 * trade_permission=false, Strategy B $369/-$600 untouched. */
"use strict";

const r2 = (v) => (v == null || !isFinite(v) ? null
  : Math.round(v * 100) / 100);
const valid = (c) => c && [c.time, c.open, c.high, c.low, c.close]
  .every((v) => typeof v === "number" && isFinite(v)) && c.high >= c.low;
const POINT_VALUE = { MNQ: 2, ES: 50 };

function aggregate(bars, tfSec) {
  const out = []; let cur = null;
  for (const c of bars) {
    const slot = Math.floor(c.time / tfSec) * tfSec;
    if (!cur || cur.time !== slot) {
      cur = { time: slot, open: c.open, high: c.high, low: c.low,
        close: c.close, volume: c.volume || 0 };
      out.push(cur);
    } else {
      cur.high = Math.max(cur.high, c.high);
      cur.low = Math.min(cur.low, c.low);
      cur.close = c.close; cur.volume += c.volume || 0;
    }
  }
  return out;
}
function ema(values, len) {
  if (!values.length) return null;
  const k = 2 / (len + 1); let e = values[0];
  for (const v of values.slice(1)) e = v * k + e * (1 - k);
  return e;
}
/** Confirmed pivots only (n bars each side — no look-ahead). */
function swings(bars, n = 2) {
  const out = [];
  for (let i = n; i < bars.length - n; i++) {
    const b = bars[i];
    const side = bars.slice(i - n, i).concat(bars.slice(i + 1, i + 1 + n));
    if (side.every((x) => b.high > x.high))
      out.push({ kind: "HIGH", time: b.time, price: r2(b.high) });
    if (side.every((x) => b.low < x.low))
      out.push({ kind: "LOW", time: b.time, price: r2(b.low) });
  }
  return out;
}

/** Zone lifecycle from the candle window: causal scan, timestamps. */
function zoneLifecycle(zone, bars, tol) {
  const events = [{ state: "CREATED", time: zone.created_time,
    price: zone.center }];
  let broken = false, tested = false;
  for (const c of bars) {
    if (c.time <= zone.created_time) continue;
    const touches = c.low <= zone.high + tol && c.high >= zone.low - tol;
    const closeAbove = c.close > zone.high + tol;
    const closeBelow = c.close < zone.low - tol;
    if (touches && !tested) {
      tested = true;
      events.push({ state: "TESTED", time: c.time, price: r2(c.close) });
    }
    if (touches && zone.kind === "RESISTANCE" && c.high >= zone.low
        && c.close < zone.low - tol && !broken)
      events.push({ state: "REJECTED", time: c.time, price: r2(c.close) });
    if (touches && zone.kind === "SUPPORT" && c.low <= zone.high
        && c.close > zone.high + tol && !broken)
      events.push({ state: "REJECTED", time: c.time, price: r2(c.close) });
    if (!broken && ((zone.kind === "RESISTANCE" && closeAbove)
        || (zone.kind === "SUPPORT" && closeBelow))) {
      broken = true;
      events.push({ state: "BROKEN", time: c.time, price: r2(c.close) });
    } else if (broken && ((zone.kind === "RESISTANCE" && closeBelow)
        || (zone.kind === "SUPPORT" && closeAbove))) {
      broken = false;
      events.push({ state: "RECLAIMED", time: c.time, price: r2(c.close) });
    }
  }
  // Collapse consecutive duplicates, keep first of each run.
  const clean = events.filter((e, i) => i === 0
    || e.state !== events[i - 1].state);
  return { events: clean.slice(-8),
    current_state: clean.length ? clean[clean.length - 1].state : "CREATED",
    memory_source: "FRONTEND_LOCAL_DERIVATION_ONLY",
    persistence_claim: "NONE — recomputed from delayed candle window each poll; no backend persistence" };
}

/** inputs: candles (1m delayed), symbol, opts {nowSec, vwapBands, orb} */
function analyzeMarketStructure(candles, symbol = "MNQ", opts = {}) {
  const sym = symbol === "ES" ? "ES" : "MNQ";
  const nowSec = opts.nowSec || Math.floor(Date.now() / 1000);
  const base = { symbol: sym, observe_only: true, display_only: true,
    can_place_orders: false, canPlaceOrders: false, execution: "NONE",
    trade_permission: false,
    strategy_b_relation: "BESIDE_OBSERVATION_ONLY_NOT_INSIDE_STRATEGY_B",
    execution_gate: "FOUNDER_APPROVAL_PLUS_EVIDENCE_REQUIRED",
    data_label: "DELAYED tape — not live CME",
    data_label_es: "Datos RETRASADOS — no es CME en vivo",
    memory_source: "FRONTEND_LOCAL_DERIVATION_ONLY",
    persistence_claim: "NONE — no backend persistence claimed" };
  const bars = (candles || []).filter(valid).sort((a, b) => a.time - b.time);
  if (bars.length < 30)
    return { ...base, state: "NO_DATA", zones: [], swings: [],
      label_en: "Market structure: insufficient delayed data",
      label_es: "Estructura de mercado: datos retrasados insuficientes" };
  const last = bars[bars.length - 1];
  const price = last.close;
  const bars5 = aggregate(bars, 300);
  const sw = swings(bars5);
  const ema21 = ema(bars5.map((c) => c.close), 21);
  const ema8 = ema(bars5.map((c) => c.close), 8);
  const trendDir = ema8 >= ema21 ? "LONG" : "SHORT";
  const bands = (opts.vwapBands && opts.vwapBands.bands) || {};
  const vwap = bands.vwap ?? null;

  // --- developing range (recent window) ---
  const win = bars.slice(-90);
  const rangeHigh = Math.max(...win.map((c) => c.high));
  const rangeLow = Math.min(...win.map((c) => c.low));
  const rangeMid = (rangeHigh + rangeLow) / 2;
  const half = Math.floor(win.length / 2);
  const w1 = Math.max(...win.slice(0, half).map((c) => c.high))
    - Math.min(...win.slice(0, half).map((c) => c.low));
  const w2 = rangeHigh - rangeLow;
  const developing = { high: r2(rangeHigh), low: r2(rangeLow),
    mid: r2(rangeMid), width_pts: r2(w2),
    position: price > rangeMid ? "UPPER_HALF" : "LOWER_HALF",
    state: w2 > w1 * 1.15 ? "EXPANDING"
      : w2 < w1 * 0.85 ? "CONTRACTING" : "DEVELOPING" };

  // --- S/R zones clustered from swings (+ OR boundaries if given) ---
  const tol = Math.max(w2 * 0.04, sym === "ES" ? 0.5 : 2);
  const seeds = sw.map((s) => ({ price: s.price, time: s.time,
    source: s.kind === "HIGH" ? "SWING_HIGH" : "SWING_LOW" }));
  const or = opts.orb && opts.orb.opening_range;
  if (or && or.high) {
    seeds.push({ price: or.high, time: bars[0].time, source: "OR_HIGH" });
    seeds.push({ price: or.low, time: bars[0].time, source: "OR_LOW" });
  }
  const zones = [];
  for (const s of seeds.sort((a, b) => a.price - b.price)) {
    const z = zones.find((x) => Math.abs(x.center - s.price) <= tol);
    if (z) { z.low = Math.min(z.low, s.price);
      z.high = Math.max(z.high, s.price);
      z.center = (z.low + z.high) / 2; z.sources.push(s.source);
      z.created_time = Math.min(z.created_time, s.time); }
    else zones.push({ low: s.price, high: s.price, center: s.price,
      sources: [s.source], created_time: s.time });
  }
  for (const z of zones) {
    z.kind = z.center > price ? "RESISTANCE"
      : z.center < price ? "SUPPORT" : "AT_PRICE";
    z.distance_pts = r2(Math.abs(z.center - price));
    z.low = r2(z.low); z.high = r2(z.high); z.center = r2(z.center);
    z.lifecycle = zoneLifecycle(z, bars, tol * 0.5);
    z.state = z.lifecycle.current_state;
  }
  zones.sort((a, b) => a.distance_pts - b.distance_pts);
  const nextAbove = zones.filter((z) => z.center > price)
    .sort((a, b) => a.center - b.center)[0] || null;
  const nextBelow = zones.filter((z) => z.center < price)
    .sort((a, b) => b.center - a.center)[0] || null;
  const space = (z) => z ? { zone_center: z.center, kind: z.kind,
    space_pts: r2(Math.abs(z.center - price)),
    space_usd_1_contract: r2(Math.abs(z.center - price)
      * POINT_VALUE[sym]),
    // Space check: room to next zone vs a $369-capped display risk is
    // information only — it sizes nothing and permits nothing.
    room_vs_369: Math.abs(z.center - price) * POINT_VALUE[sym] >= 369
      ? "ROOM_AT_LEAST_369_USD" : "ROOM_UNDER_369_USD" } : null;
  const nextZone = { above: space(nextAbove), below: space(nextBelow) };

  // --- real vs false breakout vs liquidity sweep (recent bars) ---
  const recent = bars.slice(-12);
  const priorHigh = Math.max(...bars.slice(-72, -12).map((c) => c.high));
  const priorLow = Math.min(...bars.slice(-72, -12).map((c) => c.low));
  let breakout = { classification: "NONE", direction: null };
  const sweptHigh = recent.some((c) => c.high > priorHigh + tol * 0.25
    && c.close < priorHigh);
  const sweptLow = recent.some((c) => c.low < priorLow - tol * 0.25
    && c.close > priorLow);
  const closedAbove = recent.filter((c) => c.close > priorHigh).length;
  const closedBelow = recent.filter((c) => c.close < priorLow).length;
  if (closedAbove >= 2 && price > priorHigh)
    breakout = { classification: "REAL_BREAKOUT", direction: "LONG",
      level: r2(priorHigh), closes_beyond: closedAbove };
  else if (closedBelow >= 2 && price < priorLow)
    breakout = { classification: "REAL_BREAKOUT", direction: "SHORT",
      level: r2(priorLow), closes_beyond: closedBelow };
  else if (sweptHigh && price < priorHigh - tol)
    breakout = { classification: "LIQUIDITY_SWEEP", direction: "SHORT",
      level: r2(priorHigh) };
  else if (sweptLow && price > priorLow + tol)
    breakout = { classification: "LIQUIDITY_SWEEP", direction: "LONG",
      level: r2(priorLow) };
  else if (sweptHigh || sweptLow)
    breakout = { classification: "FALSE_BREAKOUT",
      direction: sweptHigh ? "SHORT" : "LONG",
      level: r2(sweptHigh ? priorHigh : priorLow) };

  // --- mid-range breaks (developing-range mid crossings, recent) ---
  const midBreaks = [];
  let prevSide = null;
  for (const c of bars.slice(-60)) {
    const side = c.close > rangeMid ? "ABOVE"
      : c.close < rangeMid ? "BELOW" : prevSide;
    if (prevSide && side && side !== prevSide)
      midBreaks.push({ time: c.time, price: r2(c.close),
        direction: side === "ABOVE" ? "LONG" : "SHORT",
        mid: r2(rangeMid) });
    if (side) prevSide = side;
  }

  // --- retests: VWAP / EMA21 / broken level / nearest zones ---
  const retestOf = (name, level) => {
    if (level == null) return null;
    const dist = Math.abs(price - level);
    const touched = recent.some((c) => c.low - tol <= level
      && level <= c.high + tol);
    return { name, level: r2(level), distance_pts: r2(dist),
      state: dist <= tol ? "AT_LEVEL_RETEST"
        : touched ? "RETESTED_RECENTLY" : "NOT_AT_LEVEL",
      side: price >= level ? "ABOVE" : "BELOW" };
  };
  const retests = [retestOf("VWAP", vwap), retestOf("EMA21_5M", ema21),
    breakout.level ? retestOf("BROKEN_LEVEL", breakout.level) : null,
    nextAbove ? retestOf("NEXT_RESISTANCE_ZONE", nextAbove.center) : null,
    nextBelow ? retestOf("NEXT_SUPPORT_ZONE", nextBelow.center) : null,
  ].filter(Boolean);

  // --- room inside outer VWAP bands (±2σ) ---
  const roomBands = bands.upper2 != null && bands.lower2 != null ? {
    upper2: bands.upper2, lower2: bands.lower2,
    room_up_pts: r2(bands.upper2 - price),
    room_down_pts: r2(price - bands.lower2),
    inside_outer_bands: price < bands.upper2 && price > bands.lower2,
    label_en: "Room inside outer VWAP bands (±2σ) — context, not an entry",
    label_es: "Espacio dentro de las bandas VWAP externas (±2σ) — contexto, no entrada",
  } : null;

  // --- continuation pullback ---
  const pullbackLevel = trendDir === "LONG"
    ? Math.max(ema21, vwap ?? ema21) : Math.min(ema21, vwap ?? ema21);
  const pullback = {
    trend_direction: trendDir, ema8_5m: r2(ema8), ema21_5m: r2(ema21),
    pullback_level: r2(pullbackLevel),
    state: Math.abs(price - pullbackLevel) <= tol
      ? "PULLBACK_TO_EMA21_VWAP_WATCH"
      : (trendDir === "LONG" ? price > pullbackLevel
          : price < pullbackLevel)
        ? "TREND_SIDE_NO_PULLBACK" : "PULLBACK_BROKEN_WATCH_REVERSAL",
  };

  // --- A8 validation ---
  const barAgeSec = Math.max(0, nowSec - last.time);
  const stale = barAgeSec > 900;
  const checks = [
    { id: "delayed_tape", ok: true,
      en: "Delayed tape labeled — not live CME",
      es: "Datos retrasados etiquetados — no es CME en vivo" },
    { id: "bar_freshness", ok: !stale,
      en: stale ? `STALE last bar (${Math.round(barAgeSec / 60)}m old)`
        : "Last bar within delayed-tape tolerance",
      es: stale ? `Última vela VIEJA (${Math.round(barAgeSec / 60)}m)`
        : "Última vela dentro de tolerancia de retraso" },
    { id: "causal_swings", ok: true,
      en: "Confirmed pivots only — no look-ahead swings",
      es: "Pivotes confirmados solamente — sin mirar el futuro" },
    { id: "local_memory_only", ok: true,
      en: "Zone lifecycle is frontend local derivation — no backend persistence claimed",
      es: "Ciclo de zonas es derivación local del frontend — sin persistencia backend" },
    { id: "beside_strategy_b", ok: true,
      en: "Beside Strategy B observation only — $369/-$600 untouched",
      es: "Junto a la Estrategia B solo observación — $369/-$600 sin cambios" },
    { id: "execution_gate", ok: true,
      en: "Execution only after founder approval + evidence; none granted here",
      es: "Ejecución solo tras aprobación del fundador + evidencia; ninguna aquí" },
  ];
  const a8 = { verdict: checks.every((c) => c.ok) ? "PASS" : "HOLD",
    checks, stale, bar_age_sec: barAgeSec };

  const labels = {
    REAL_BREAKOUT: ["REAL BREAKOUT (closes beyond, holding)",
      "RUPTURA REAL (cierres fuera, sosteniendo)"],
    FALSE_BREAKOUT: ["FALSE BREAKOUT (wick beyond, back inside)",
      "RUPTURA FALSA (mecha fuera, regreso adentro)"],
    LIQUIDITY_SWEEP: ["LIQUIDITY SWEEP (ran the level, rejected)",
      "BARRIDA DE LIQUIDEZ (pasó el nivel, rechazado)"],
    NONE: ["No breakout/sweep — structure developing",
      "Sin ruptura/barrida — estructura en desarrollo"],
  };
  const lbl = labels[breakout.classification];
  return { ...base, state: breakout.classification,
    label_en: `${sym} structure: ${lbl[0]} · range ${developing.low}–${developing.high} (${developing.state})`,
    label_es: `${sym} estructura: ${lbl[1]} · rango ${developing.low}–${developing.high} (${developing.state})`,
    price: r2(price), last_bar_time: last.time,
    swings: sw.slice(-12), zones: zones.slice(0, 8),
    developing_range: developing, breakout,
    mid_range_breaks: midBreaks.slice(-5), retests,
    room_inside_outer_vwap_bands: roomBands,
    continuation_pullback: pullback, next_zone: nextZone,
    a8_validator: a8 };
}

function summarizeStructure(a, lang = "en") {
  if (!a) return lang === "es" ? "Sin datos" : "No data";
  return `${lang === "es" ? a.label_es : a.label_en} · A8 ` +
    `${a.a8_validator ? a.a8_validator.verdict : "—"} · ` +
    (lang === "es" ? "SOLO VISUAL · retrasado · memoria local"
      : "DISPLAY-ONLY · delayed · local memory");
}

module.exports = { analyzeMarketStructure, summarizeStructure,
  swings, aggregate, zoneLifecycle };
