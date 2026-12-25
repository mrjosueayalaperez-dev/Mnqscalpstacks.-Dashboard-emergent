/** Visual Intelligence Chart model (Dec 25, 2026) — pure geometry for
 * the screenshot-style chart box: candles + shaded opening range,
 * support/resistance zones, trendlines, mid-zone break marker,
 * entry/stop/TP box, mean-reversion stretch, CHOPPY regime label.
 * Observe-only / DISPLAY-ONLY. Reuses analyzeOrb + analyzeMeanReversion
 * outputs; this module only shapes them for SVG rendering. No orders. */
"use strict";
const r2 = (n) => Math.round(n * 100) / 100;
const valid = (c) => c && [c.time, c.open, c.high, c.low, c.close]
  .every((v) => Number.isFinite(v)) && c.high >= c.low;

/** Regime from 5m closes: efficiency ratio + midline crossings.
 * CHOPPY = lots of travel, little net progress, repeated mid crosses
 * (the "CHOPPY" screenshot state). Heuristic, unvalidated live. */
function classifyRegime(closes, mid) {
  if (!closes || closes.length < 8) return { regime: "INSUFFICIENT", efficiency: null, mid_crosses: 0 };
  let travel = 0;
  for (let i = 1; i < closes.length; i++) travel += Math.abs(closes[i] - closes[i - 1]);
  const netSigned = closes[closes.length - 1] - closes[0];
  const net = Math.abs(netSigned);
  const efficiency = travel > 0 ? net / travel : 0;
  let crosses = 0, side = null;
  if (Number.isFinite(mid)) for (const c of closes) {
    const s = c > mid ? 1 : c < mid ? -1 : side;
    if (side && s && s !== side) crosses++;
    if (s) side = s;
  }
  const regime = efficiency < 0.25 && crosses >= 3 ? "CHOPPY"
    : efficiency >= 0.45 ? "TRENDING" : "BALANCE";
  return { regime, direction: netSigned > 0 ? "LONG" : netSigned < 0 ? "SHORT" : null,
    efficiency: r2(efficiency), mid_crosses: crosses,
    label_en: regime, label_es: regime === "CHOPPY" ? "LATERAL / PICADO"
      : regime === "TRENDING" ? "TENDENCIA" : regime === "BALANCE" ? "EQUILIBRIO" : "INSUFICIENTE" };
}


/** Conflict gate (Dec 25 screenshot defect): a BALANCE/CHOPPY regime
 * must never display a breakout plan (BALANCE + BREAK_LONG). Conflict
 * = WAIT, plan suppressed. TRENDING against plan direction also WAIT. */
function planConflict(regime, plan) {
  if (!plan || !regime) return null;
  if (regime.regime === "BALANCE" || regime.regime === "CHOPPY")
    return { kind: "REGIME_CONFLICT", regime: regime.regime,
      plan_direction: plan.direction,
      label_en: `WAIT — ${regime.regime} regime conflicts with ${plan.direction} breakout plan (suppressed)`,
      label_es: `ESPERAR — régimen ${regime.label_es} en conflicto con plan de ruptura ${plan.direction === "LONG" ? "LARGO" : "CORTO"} (suprimido)` };
  if (regime.regime === "TRENDING" && regime.direction &&
      regime.direction !== plan.direction)
    return { kind: "REGIME_CONFLICT", regime: regime.regime,
      plan_direction: plan.direction,
      label_en: `WAIT — trend ${regime.direction} conflicts with ${plan.direction} plan (suppressed)`,
      label_es: `ESPERAR — tendencia en conflicto con el plan (suprimido)` };
  return null;
}
/** De-collide right-axis labels: sorted by true y, enforce min gap,
 * clamp inside [top,bottom]; returns items with label_y (leader line
 * from true y to label_y when moved). Pure, testable. */
function layoutLabels(items, top, bottom, minGap = 14) {
  const sorted = [...items].filter((i) => Number.isFinite(i.y))
    .sort((a, b) => a.y - b.y).map((i) => ({ ...i, label_y: i.y }));
  for (let i = 0; i < sorted.length; i++) {
    sorted[i].label_y = Math.max(sorted[i].label_y,
      i === 0 ? top : sorted[i - 1].label_y + minGap);
  }
  for (let i = sorted.length - 1; i >= 0; i--) {
    sorted[i].label_y = Math.min(sorted[i].label_y,
      i === sorted.length - 1 ? bottom : sorted[i + 1].label_y - minGap);
  }
  for (const i of sorted) i.moved = Math.abs(i.label_y - i.y) > 0.5;
  return sorted;
}

/** Build render model. candles: 1m delayed bars; orb/mr: analyzer outputs. */
function buildChartModel(candles, orb, mr, opts = {}) {
  const maxBars = opts.maxBars || 180;
  const barsAll = (candles || []).filter(valid).sort((a, b) => a.time - b.time);
  const base = { observe_only: true, display_only: true, can_place_orders: false,
    canPlaceOrders: false, execution: "NONE",
    data_label: "DELAYED tape — not live CME",
    data_label_es: "Datos RETRASADOS — no es CME en vivo",
    symbol: (orb && orb.symbol) || opts.symbol || "MNQ" };
  if (!barsAll.length) return { ...base, state: "NO_DATA", bars: [], zones: [],
    trendlines: [], markers: [], plan_box: null, regime: classifyRegime([], null) };
  const bars = barsAll.slice(-maxBars);
  const or = orb && orb.opening_range ? orb.opening_range : null;
  const plan = orb && orb.plan_display_only ? orb.plan_display_only : null;
  const mz = orb && orb.best_nasdaq ? orb.best_nasdaq.mid_zone_break_entry : null;
  const closes5 = [];
  let bucket = null;
  for (const b of barsAll) {
    const k = Math.floor(b.time / 300);
    if (k !== bucket) { closes5.push(b.close); bucket = k; }
    else closes5[closes5.length - 1] = b.close;
  }
  const regime = classifyRegime(closes5.slice(-36), or ? or.mid : null);
  const conflict = planConflict(regime, plan);
  const shownPlan = conflict ? null : plan;

  // Price domain (Dec 25 defect): candles + OR define the core; plan /
  // bands may expand it at most 35% of core range per side, so a far
  // TP2 cannot compress the candles. Levels beyond are off-chart.
  const core = [];
  for (const b of bars) core.push(b.high, b.low);
  if (or) core.push(or.high, or.low);
  let hi = Math.max(...core), lo = Math.min(...core);
  const coreRange = Math.max(hi - lo, 0.5), cap = coreRange * 0.35;
  const extra = [];
  if (shownPlan) extra.push(shownPlan.entry_display, shownPlan.stop_display,
    shownPlan.tp1_display, shownPlan.tp2_display);
  if (mr && mr.balance_mid) extra.push(mr.balance_mid);
  if (opts.vwapBands) extra.push(opts.vwapBands.upper2, opts.vwapBands.lower2);
  const hiCap = hi + cap, loCap = lo - cap;
  for (const v of extra) if (Number.isFinite(v)) {
    hi = Math.max(hi, Math.min(v, hiCap));
    lo = Math.min(lo, Math.max(v, loCap));
  }
  const pad = Math.max((hi - lo) * 0.06, 0.5); hi += pad; lo -= pad;
  const offChart = (v) => !Number.isFinite(v) ? null
    : v > hi ? "ABOVE" : v < lo ? "BELOW" : null;

  const zones = ((orb && orb.zones) || []).slice(0, 8).map((z) => ({
    low: z.low, high: Math.max(z.high, z.low), center: z.center,
    kind: z.kind, state: z.state, sources: z.sources,
    label: `${z.kind === "RESISTANCE" ? "R" : z.kind === "SUPPORT" ? "S" : "•"} ${z.center} ${z.state}` }));
  const trendlines = ((orb && orb.trendlines) || []).map((t) => ({
    kind: t.kind, broken: t.broken, level_now: t.level_now,
    points: t.points })); // {time,price} endpoints; panel extends to last bar
  const markers = [];
  if (mz && !conflict) markers.push({ kind: "MID_ZONE_BREAK_ENTRY", time: mz.break_time,
    price: mz.price, direction: mz.direction,
    retest_confirmed: mz.retest_confirmed,
    label_en: "MID-ZONE BREAK", label_es: "RUPTURA EN EL MEDIO" });
  for (const e of ((orb && orb.events) || [])) {
    if (["ORB_BREAK_UP", "ORB_BREAK_DOWN", "RETEST",
      "TRENDLINE_BREAK_UP", "TRENDLINE_BREAK_DOWN"].includes(e.kind))
      markers.push({ kind: e.kind, time: e.time, price: e.price,
        label_en: e.kind.replace(/_/g, " "), label_es: e.kind.replace(/_/g, " ") });
  }
  const plan_box = shownPlan ? { direction: shownPlan.direction,
    entry: shownPlan.entry_display, stop: shownPlan.stop_display,
    tp1: shownPlan.tp1_display, tp2: shownPlan.tp2_display,
    off_chart: { entry: offChart(shownPlan.entry_display),
      stop: offChart(shownPlan.stop_display),
      tp1: offChart(shownPlan.tp1_display),
      tp2: offChart(shownPlan.tp2_display) },
    risk_usd_1_contract: shownPlan.risk_usd_1_contract,
    within_369_display: shownPlan.within_369_display,
    label_en: "ENTRY / STOP / TP — DISPLAY-ONLY",
    label_es: "ENTRADA / STOP / TP — SOLO VISUAL" } : null;
  const stretch = mr && mr.state !== "NO_DATA" ? {
    state: mr.state, stretch_atr: mr.stretch_atr, balance_mid: mr.balance_mid,
    vwap: mr.vwap, vwap_kind: mr.vwap_kind, zone: mr.zone,
    label_en: `Stretch ${mr.stretch_atr} ATR · balance ${mr.balance_mid}`,
    label_es: `Estiramiento ${mr.stretch_atr} ATR · equilibrio ${mr.balance_mid}` } : null;
  return { ...base, state: orb ? orb.state : "NO_ORB", bars,
    t0: bars[0].time, t1: bars[bars.length - 1].time,
    price_hi: r2(hi), price_lo: r2(lo),
    opening_range: or, zones, trendlines, markers: markers.slice(-8),
    plan_box, regime, stretch, conflict,
    decision: conflict ? "WAIT" : shownPlan ? "PLAN_DISPLAY_ONLY" : "WAIT",
    decision_label_en: conflict ? conflict.label_en
      : shownPlan ? "Plan display-only — observe" : "WAIT — no plan",
    decision_label_es: conflict ? conflict.label_es
      : shownPlan ? "Plan solo visual — observar" : "ESPERAR — sin plan",
    last_close: bars[bars.length - 1].close };
}
module.exports = { buildChartModel, classifyRegime, planConflict, layoutLabels };
