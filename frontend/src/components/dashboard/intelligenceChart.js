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
  const net = Math.abs(closes[closes.length - 1] - closes[0]);
  const efficiency = travel > 0 ? net / travel : 0;
  let crosses = 0, side = null;
  if (Number.isFinite(mid)) for (const c of closes) {
    const s = c > mid ? 1 : c < mid ? -1 : side;
    if (side && s && s !== side) crosses++;
    if (s) side = s;
  }
  const regime = efficiency < 0.25 && crosses >= 3 ? "CHOPPY"
    : efficiency >= 0.45 ? "TRENDING" : "BALANCE";
  return { regime, efficiency: r2(efficiency), mid_crosses: crosses,
    label_en: regime, label_es: regime === "CHOPPY" ? "LATERAL / PICADO"
      : regime === "TRENDING" ? "TENDENCIA" : regime === "BALANCE" ? "EQUILIBRIO" : "INSUFICIENTE" };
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

  // Price domain: candles + OR + plan + MR balance/zone, padded.
  const prices = [];
  for (const b of bars) prices.push(b.high, b.low);
  if (or) prices.push(or.high, or.low);
  if (plan) prices.push(plan.entry_display, plan.stop_display,
    plan.tp1_display, plan.tp2_display);
  if (mr && mr.balance_mid) prices.push(mr.balance_mid);
  if (mr && mr.zone) prices.push(mr.zone.high, mr.zone.low);
  if (opts.vwapBands) prices.push(opts.vwapBands.upper2, opts.vwapBands.lower2);
  let hi = Math.max(...prices), lo = Math.min(...prices);
  const pad = Math.max((hi - lo) * 0.08, 0.5); hi += pad; lo -= pad;

  const zones = ((orb && orb.zones) || []).slice(0, 8).map((z) => ({
    low: z.low, high: Math.max(z.high, z.low), center: z.center,
    kind: z.kind, state: z.state, sources: z.sources,
    label: `${z.kind === "RESISTANCE" ? "R" : z.kind === "SUPPORT" ? "S" : "•"} ${z.center} ${z.state}` }));
  const trendlines = ((orb && orb.trendlines) || []).map((t) => ({
    kind: t.kind, broken: t.broken, level_now: t.level_now,
    points: t.points })); // {time,price} endpoints; panel extends to last bar
  const markers = [];
  if (mz) markers.push({ kind: "MID_ZONE_BREAK_ENTRY", time: mz.break_time,
    price: mz.price, direction: mz.direction,
    retest_confirmed: mz.retest_confirmed,
    label_en: "MID-ZONE BREAK", label_es: "RUPTURA EN EL MEDIO" });
  for (const e of ((orb && orb.events) || [])) {
    if (["ORB_BREAK_UP", "ORB_BREAK_DOWN", "RETEST",
      "TRENDLINE_BREAK_UP", "TRENDLINE_BREAK_DOWN"].includes(e.kind))
      markers.push({ kind: e.kind, time: e.time, price: e.price,
        label_en: e.kind.replace(/_/g, " "), label_es: e.kind.replace(/_/g, " ") });
  }
  const plan_box = plan ? { direction: plan.direction,
    entry: plan.entry_display, stop: plan.stop_display,
    tp1: plan.tp1_display, tp2: plan.tp2_display,
    risk_usd_1_contract: plan.risk_usd_1_contract,
    within_369_display: plan.within_369_display,
    label_en: "ENTRY / STOP / TP — DISPLAY-ONLY",
    label_es: "ENTRADA / STOP / TP — SOLO VISUAL" } : null;
  // 5m closes for regime (aggregate inline, no new dependency).
  const closes5 = [];
  let bucket = null;
  for (const b of barsAll) {
    const k = Math.floor(b.time / 300);
    if (k !== bucket) { closes5.push(b.close); bucket = k; }
    else closes5[closes5.length - 1] = b.close;
  }
  const regime = classifyRegime(closes5.slice(-36), or ? or.mid : null);
  const stretch = mr && mr.state !== "NO_DATA" ? {
    state: mr.state, stretch_atr: mr.stretch_atr, balance_mid: mr.balance_mid,
    vwap: mr.vwap, vwap_kind: mr.vwap_kind, zone: mr.zone,
    label_en: `Stretch ${mr.stretch_atr} ATR · balance ${mr.balance_mid}`,
    label_es: `Estiramiento ${mr.stretch_atr} ATR · equilibrio ${mr.balance_mid}` } : null;
  return { ...base, state: orb ? orb.state : "NO_ORB", bars,
    t0: bars[0].time, t1: bars[bars.length - 1].time,
    price_hi: r2(hi), price_lo: r2(lo),
    opening_range: or, zones, trendlines, markers: markers.slice(-8),
    plan_box, regime, stretch,
    last_close: bars[bars.length - 1].close };
}
module.exports = { buildChartModel, classifyRegime };
