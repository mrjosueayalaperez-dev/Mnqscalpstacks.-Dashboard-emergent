/**
 * TradingView chart-match (founder layout, Dec 19, 2026) — pure logic.
 *
 * Founder's own TradingView MNQ layout: red VWAP, white EMA21, orange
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
  price: "#FF9500", // orange — last price
  bubbleBuy: "rgba(52,199,89,0.85)",
  bubbleSell: "rgba(255,59,48,0.85)",
};

const BUBBLE_LABEL = {
  en: "ESTIMATED volume bubbles — bar volume only, not BigTrades tick prints",
  es: "Burbujas de volumen ESTIMADAS — solo volumen de vela, no impresiones BigTrades",
};

const LEGEND = {
  en: [
    { key: "vwap", label: "VWAP", color: CHART_MATCH_COLORS.vwap },
    { key: "ema21", label: "EMA21", color: CHART_MATCH_COLORS.ema21 },
    { key: "price", label: "PRICE", color: CHART_MATCH_COLORS.price },
    { key: "bubbles", label: "EST bubbles", color: CHART_MATCH_COLORS.bubbleBuy },
  ],
  es: [
    { key: "vwap", label: "VWAP", color: CHART_MATCH_COLORS.vwap },
    { key: "ema21", label: "EMA21", color: CHART_MATCH_COLORS.ema21 },
    { key: "price", label: "PRECIO", color: CHART_MATCH_COLORS.price },
    { key: "bubbles", label: "Burbujas EST", color: CHART_MATCH_COLORS.bubbleBuy },
  ],
};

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
      size: ratio >= 4 ? 2.2 : ratio >= 3 ? 1.6 : 1.1,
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
  BUBBLE_LABEL,
  LEGEND,
  median,
  estimatedBubbles,
  chartFeedLabel,
};
