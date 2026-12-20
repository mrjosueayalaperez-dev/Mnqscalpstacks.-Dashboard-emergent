/**
 * TradingView chart-match (founder layout, Dec 19, 2026) — pure logic.
 *
 * Founder's own TradingView MNQ layout: red VWAP, white EMA21, blue
 * EMA8 (founder Dec 19, 2026 evening), orange
 * last-price line, volume bubbles, NO RSI by default. The dashboard
 * has no tick/BigTrades feed, so bubbles here are ESTIMATED from bar
 * volume only and are labeled ESTIMATED everywhere they appear —
 * never "BigTrades", never aggressor-classified prints.
 *
 * CommonJS so node --test loads it exactly as the app bundles it
 * (same convention as domLadder.js).
 */

const CHART_MATCH_COLORS = {
  vwap: "#FF3B30", // red — location
  ema21: "#FFFFFF", // white — spine
  ema8: "#0091FF", // blue — fast EMA (founder Dec 19, 2026)
  price: "#FF9500", // orange — last price
  bubbleBuy: "rgba(52,199,89,0.85)",
  bubbleSell: "rgba(255,59,48,0.85)",
};

// Founder TradingView MNQ.SCALP.STACKS indicator list (Dec 19, 2026):
// the dashboard panel toggles exactly these. RSI is listed OFF — it is
// not in the founder layout and is never added by default.
const INDICATOR_DEFS = [
  { key: "vwap", label: { en: "VWAP", es: "VWAP" }, color: CHART_MATCH_COLORS.vwap, note: { en: "red · location", es: "rojo · ubicación" } },
  { key: "ema21", label: { en: "EMA21", es: "EMA21" }, color: CHART_MATCH_COLORS.ema21, note: { en: "white · spine", es: "blanca · columna" } },
  { key: "ema8", label: { en: "EMA8", es: "EMA8" }, color: CHART_MATCH_COLORS.ema8, note: { en: "blue · fast EMA · SIGNAL view", es: "azul · EMA rápida · vista SIGNAL" } },
  { key: "price", label: { en: "PRICE", es: "PRECIO" }, color: CHART_MATCH_COLORS.price, note: { en: "orange · last price", es: "naranja · último precio" } },
  { key: "bubbles", label: { en: "EST BUBBLES", es: "BURBUJAS EST" }, color: CHART_MATCH_COLORS.bubbleBuy, note: { en: "estimated · SIGNAL view", es: "estimadas · vista SIGNAL" } },
  { key: "volume", label: { en: "VOLUME", es: "VOLUMEN" }, color: "#8E8E93", note: { en: "bar volume", es: "volumen de vela" } },
  { key: "rsi", label: { en: "RSI", es: "RSI" }, color: "#636366", note: { en: "off · not in layout", es: "off · fuera del layout" }, lockedOff: true },
];

const DEFAULT_INDICATORS = { vwap: true, ema21: true, ema8: true, price: true, bubbles: true, volume: true, rsi: false };

function normalizeIndicators(saved) {
  const out = { ...DEFAULT_INDICATORS };
  if (saved && typeof saved === "object") {
    for (const d of INDICATOR_DEFS) {
      if (d.lockedOff) { out[d.key] = false; continue; }
      if (typeof saved[d.key] === "boolean") out[d.key] = saved[d.key];
    }
  }
  return out;
}

const BUBBLE_LABEL = {
  en: "ESTIMATED volume bubbles — bar volume only, not BigTrades tick prints",
  es: "Burbujas de volumen ESTIMADAS — solo volumen de vela, no impresiones BigTrades",
};

const LEGEND = {
  en: [
    { key: "vwap", label: "VWAP", color: CHART_MATCH_COLORS.vwap },
    { key: "ema21", label: "EMA21", color: CHART_MATCH_COLORS.ema21 },
    { key: "ema8", label: "EMA8", color: CHART_MATCH_COLORS.ema8 },
    { key: "price", label: "PRICE", color: CHART_MATCH_COLORS.price },
    { key: "bubbles", label: "EST bubbles", color: CHART_MATCH_COLORS.bubbleBuy },
    { key: "volume", label: "VOLUME", color: "#8E8E93" },
  ],
  es: [
    { key: "vwap", label: "VWAP", color: CHART_MATCH_COLORS.vwap },
    { key: "ema21", label: "EMA21", color: CHART_MATCH_COLORS.ema21 },
    { key: "ema8", label: "EMA8", color: CHART_MATCH_COLORS.ema8 },
    { key: "price", label: "PRECIO", color: CHART_MATCH_COLORS.price },
    { key: "bubbles", label: "Burbujas EST", color: CHART_MATCH_COLORS.bubbleBuy },
    { key: "volume", label: "VOLUMEN", color: "#8E8E93" },
  ],
};

/**
 * EMA line points from OHLCV candles (SMA-seeded, same convention as
 * backend _series_ema). Frontend fallback so the blue EMA8 draws even
 * before a backend redeploy serves data.ema8.
 */
function emaSeriesPoints(candles, period) {
  const bars = (candles || []).filter(
    (c) => c && typeof c.close === "number" && c.time != null
  );
  if (!period || bars.length < period) return [];
  const k = 2 / (period + 1);
  let seed = bars.slice(0, period).reduce((s, c) => s + c.close, 0) / period;
  const out = [{ time: bars[period - 1].time, value: Math.round(seed * 100) / 100 }];
  for (let i = period; i < bars.length; i += 1) {
    seed = bars[i].close * k + seed * (1 - k);
    out.push({ time: bars[i].time, value: Math.round(seed * 100) / 100 });
  }
  return out;
}

function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  if (!sorted.length) return 0;
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

/**
 * Estimated volume bubbles from OHLCV bars.
 * A bar earns a bubble when its volume is >= multiple x the median
 * bar volume. Direction is the bar's close-vs-open bias (an estimate,
 * stated as such); size tiers grow with the volume ratio.
 * Returns lightweight-charts SeriesMarker-shaped objects.
 */
function estimatedBubbles(candles, options) {
  const multiple = (options && options.multiple) || 2;
  const bars = (candles || []).filter(
    (c) => c && typeof c.volume === "number" && c.volume > 0 && c.time != null
  );
  if (bars.length < 5) return [];
  const med = median(bars.map((c) => c.volume));
  if (!med) return [];
  const markers = [];
  for (const c of bars) {
    const ratio = c.volume / med;
    if (ratio < multiple) continue;
    const buyBias = c.close >= c.open;
    markers.push({
      time: c.time,
      position: buyBias ? "belowBar" : "aboveBar",
      color: buyBias ? CHART_MATCH_COLORS.bubbleBuy : CHART_MATCH_COLORS.bubbleSell,
      shape: "circle",
      size: ratio >= 4 ? 3.2 : ratio >= 3 ? 2.4 : 1.7,
      text: "EST",
      estimated: true,
      volumeRatio: Math.round(ratio * 10) / 10,
    });
  }
  return markers;
}

/** Honest feed label for the native chart, from the candles payload. */
function chartFeedLabel(payload) {
  if (!payload || !payload.candles || !payload.candles.length) {
    return "NO DATA";
  }
  const source = payload.source || "unknown source";
  return payload.stale
    ? `STALE · ${source} · not live`
    : `DELAYED · ${source} · not live`;
}

module.exports = {
  CHART_MATCH_COLORS,
  INDICATOR_DEFS,
  DEFAULT_INDICATORS,
  normalizeIndicators,
  BUBBLE_LABEL,
  LEGEND,
  emaSeriesPoints,
  median,
  estimatedBubbles,
  chartFeedLabel,
};
