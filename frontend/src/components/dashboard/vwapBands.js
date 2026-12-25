/** VWAP Bands Intelligence (Dec 25, 2026) — pure CommonJS, observe-only.
 * Founder ask: green/yellow bands on the chart like the 15s-scalping
 * screenshot ("test of the Bands"). Session VWAP anchored 9:30 ET,
 * hlc3 typical price, volume-weighted standard-deviation bands 1/2/3:
 * GREEN inner zone (±1σ), YELLOW outer zones (±1–2σ, ±2–3σ lighter).
 * States: TEST_OF_BANDS / RECLAIM / REJECT / FADE_TO_VWAP display-only.
 * TWAP fallback labeled when bars carry no volume. Delayed tape.
 * Cannot place orders; Strategy B and $369/-$600 untouched. */
"use strict";
const r2 = (v) => (v == null || !isFinite(v) ? null : Math.round(v * 100) / 100);
const valid = (c) => c && [c.time, c.open, c.high, c.low, c.close]
  .every((v) => Number.isFinite(v)) && c.high >= c.low;

function etParts(tsSec) {
  const p = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York", year: "numeric", month: "2-digit",
    day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false,
  }).formatToParts(new Date(tsSec * 1000));
  const g = (t) => Number(p.find((x) => x.type === t).value);
  return { date: `${g("year")}-${String(g("month")).padStart(2, "0")}-${String(g("day")).padStart(2, "0")}`,
           minutes: (g("hour") % 24) * 60 + g("minute") };
}

/** Cumulative session VWAP + weighted SD series (hlc3). */
function vwapSeries(bars) {
  let pv = 0, pv2 = 0, vol = 0, twapSum = 0, twap2 = 0;
  return bars.map((c, i) => {
    const tp = (c.high + c.low + c.close) / 3;
    const v = Number.isFinite(c.volume) && c.volume > 0 ? c.volume : 0;
    pv += tp * v; pv2 += tp * tp * v; vol += v;
    twapSum += tp; twap2 += tp * tp;
    const useVwap = vol > 0;
    const mean = useVwap ? pv / vol : twapSum / (i + 1);
    const variance = Math.max(
      (useVwap ? pv2 / vol : twap2 / (i + 1)) - mean * mean, 0);
    const sd = Math.sqrt(variance);
    return { time: c.time, vwap: r2(mean), sd: r2(sd),
      upper1: r2(mean + sd), lower1: r2(mean - sd),
      upper2: r2(mean + 2 * sd), lower2: r2(mean - 2 * sd),
      upper3: r2(mean + 3 * sd), lower3: r2(mean - 3 * sd),
      kind: useVwap ? "VWAP" : "TWAP_FALLBACK" };
  });
}

/** Rolling per-candle display series (Dec 25 founder screenshot):
 * trailing-window VWAP/SD recomputed at EVERY candle, so green/yellow
 * band paths flow/slope with price like the Peachy video instead of
 * the near-flat cumulative-from-9:30 session levels. Display only;
 * session bands/state above remain the intelligence reference. */
function rollingBandSeries(bars, window = 60) {
  return bars.map((c, i) => {
    const win = bars.slice(Math.max(0, i - window + 1), i + 1);
    let pv = 0, pv2 = 0, vol = 0, ts = 0, ts2 = 0;
    for (const b of win) {
      const tp = (b.high + b.low + b.close) / 3;
      const v = Number.isFinite(b.volume) && b.volume > 0 ? b.volume : 0;
      pv += tp * v; pv2 += tp * tp * v; vol += v; ts += tp; ts2 += tp * tp;
    }
    const useVwap = vol > 0, n = win.length;
    const mean = useVwap ? pv / vol : ts / n;
    const sd = Math.sqrt(Math.max((useVwap ? pv2 / vol : ts2 / n) - mean * mean, 0));
    return { time: c.time, vwap: r2(mean), sd: r2(sd),
      upper1: r2(mean + sd), lower1: r2(mean - sd),
      upper2: r2(mean + 2 * sd), lower2: r2(mean - 2 * sd),
      upper3: r2(mean + 3 * sd), lower3: r2(mean - 3 * sd),
      kind: useVwap ? "VWAP" : "TWAP_FALLBACK" };
  });
}

function analyzeVwapBands(candles, symbol = "MNQ") {
  const sym = symbol === "ES" ? "ES" : "MNQ";
  const bars = (candles || []).filter(valid).sort((a, b) => a.time - b.time);
  const base = { symbol: sym, observe_only: true, display_only: true,
    can_place_orders: false, canPlaceOrders: false, execution: "NONE",
    data_label: "DELAYED tape — not live CME",
    data_label_es: "Datos RETRASADOS — no es CME en vivo",
    anchor: "SESSION_0930_ET_HLC3",
    colors: { inner: "GREEN_1SD", outer: "YELLOW_2SD_3SD" } };
  if (bars.length < 5)
    return { ...base, state: "NO_DATA", series: [], bands: null };

  // Latest ET date with RTH bars; session = that date from 9:30 ET.
  const tagged = bars.map((c) => ({ c, ...etParts(c.time) }));
  const dates = [...new Set(tagged.filter((t) => t.minutes >= 570)
    .map((t) => t.date))].sort();
  const session = dates.length
    ? tagged.filter((t) => t.date === dates[dates.length - 1] &&
        t.minutes >= 570).map((t) => t.c)
    : bars;
  const series = vwapSeries(session);
  const lastBar = session[session.length - 1];
  const prevBar = session[session.length - 2] || lastBar;
  const cur = series[series.length - 1];
  const prev = series[series.length - 2] || cur;
  const sd = cur.sd || 0;
  const z = sd > 0 ? (lastBar.close - cur.vwap) / sd : 0;
  const zone = Math.abs(z) <= 1 ? "GREEN_INNER"
    : Math.abs(z) <= 2 ? "YELLOW_OUTER"
    : Math.abs(z) <= 3 ? "YELLOW_EXTREME" : "BEYOND_3SD";

  // Test / reclaim / reject vs nearest band edge touched by last bar.
  const edges = [cur.upper1, cur.upper2, cur.upper3,
                 cur.lower1, cur.lower2, cur.lower3];
  const tol = Math.max(sd * 0.15, 0.25);
  const touched = edges.filter((e) =>
    lastBar.low - tol <= e && e <= lastBar.high + tol);
  const prevZ = prev.sd > 0 ? (prevBar.close - prev.vwap) / prev.sd : 0;
  let state = "INSIDE_BANDS", action = "WAIT";
  if (Math.abs(z) >= 2) { state = "STRETCHED_BEYOND_2SD"; action = "FADE_TO_VWAP_DISPLAY"; }
  if (touched.length && Math.abs(z) < 2) { state = "TEST_OF_BANDS"; action = "WATCH_RECLAIM_OR_REJECT"; }
  if (Math.abs(prevZ) >= 1 && Math.abs(z) < Math.abs(prevZ) &&
      Math.sign(z || prevZ) === Math.sign(prevZ) && Math.abs(z) <= 1) {
    state = "RECLAIM_TOWARD_VWAP"; action = "FADE_TO_VWAP_DISPLAY";
  }
  if (touched.length &&
      ((lastBar.high > cur.upper1 && lastBar.close < cur.upper1) ||
       (lastBar.low < cur.lower1 && lastBar.close > cur.lower1))) {
    state = "REJECT_AT_BAND"; action = "FADE_TO_VWAP_DISPLAY";
  }
  const labels = {
    TEST_OF_BANDS: ["TEST OF THE BANDS", "PRUEBA DE LAS BANDAS"],
    RECLAIM_TOWARD_VWAP: ["RECLAIM TOWARD VWAP", "RECUPERA HACIA VWAP"],
    REJECT_AT_BAND: ["REJECT AT BAND", "RECHAZO EN LA BANDA"],
    STRETCHED_BEYOND_2SD: ["STRETCHED >2σ — FADE DISPLAY", "ESTIRADO >2σ — FADE VISUAL"],
    INSIDE_BANDS: ["INSIDE BANDS", "DENTRO DE LAS BANDAS"],
  };
  return { ...base, state, action_display_only: action,
    label_en: labels[state][0], label_es: labels[state][1],
    zone, z_score: r2(z), session_date: dates[dates.length - 1] || null,
    session_bars: session.length, kind: cur.kind,
    bands: { vwap: cur.vwap, sd: cur.sd,
      upper1: cur.upper1, lower1: cur.lower1,
      upper2: cur.upper2, lower2: cur.lower2,
      upper3: cur.upper3, lower3: cur.lower3 },
    fade_target_display: cur.vwap,
    series: series.slice(-240),
    display_series: rollingBandSeries(session, 60).slice(-240),
    display_window_bars: 60,
    display_kind: "ROLLING_60_PER_CANDLE_FLOW" };
}

module.exports = { analyzeVwapBands, vwapSeries, rollingBandSeries };
