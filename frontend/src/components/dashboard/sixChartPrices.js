/**
 * Six-chart price display logic (founder device test Dec 24, 2026).
 * Pure CommonJS so node --test loads it exactly as bundled.
 * Honest feeds: ES = delayed Yahoo ES=F (native, not SPX500 proxy),
 * MNQ = delayed supplied tape. Neither is live CME. ES is
 * monitor/teach-only without ES risk approval; no signal/levels
 * are ever invented here.
 */
function formatPrice(value) {
  return typeof value === "number" && Number.isFinite(value)
    ? value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : "—";
}
function feedSourceLabel(symbol, payload) {
  const source = (payload && payload.source) || "";
  // Instrument identity is never smoothed over: MNQ bars are the
  // NQ=F front-month tape (not native MNQ), ES bars are ES=F, and
  // a source that contradicts the chart symbol is a mismatch.
  if (/SPX500|CAPITALCOM/i.test(source))
    return `${symbol} · IDENTITY MISMATCH — SPX500 CFD proxy source, not ${symbol} futures`;
  if (symbol === "ES" || symbol === "MES") {
    if (source.includes("NQ=F"))
      return `${symbol} · IDENTITY MISMATCH — backend source NQ=F`;
    return source.includes("ES=F")
      ? `${symbol} · Yahoo ES=F delayed (ES-priced)` : `${symbol} · delayed`;
  }
  if (symbol === "MNQ") {
    if (source.includes("ES=F"))
      return "MNQ · IDENTITY MISMATCH — backend source ES=F";
    return source.includes("NQ=F")
      ? "MNQ · Yahoo NQ=F delayed (NQ-priced, not native MNQ)"
      : "MNQ · supplied tape delayed";
  }
  return `${symbol || "?"} · delayed`;
}
function delayLabel(payload) {
  const d = payload && payload.delay_seconds;
  if (typeof d !== "number" || !Number.isFinite(d)) return "delay unknown";
  if (d < 120) return `~${Math.max(1, Math.round(d / 60))}m delay`;
  if (d < 7200) return `~${Math.round(d / 60)}m delay`;
  return `~${(d / 3600).toFixed(1)}h delay`;
}
function lastBarEt(payload) {
  const t = payload && (payload.last_bar_time ||
    (payload.candles && payload.candles.length && payload.candles[payload.candles.length - 1].time));
  if (!t) return "no bar time";
  return new Date(t * 1000).toLocaleString("en-US", {
    timeZone: "America/New_York", month: "short", day: "numeric",
    hour: "numeric", minute: "2-digit", hour12: true,
  }) + " ET";
}
function freshnessLabel(symbol, payload) {
  if (!payload || !payload.candles || !payload.candles.length) return `${symbol} · NO DATA`;
  const state = payload.stale ? "STALE" : "DELAYED";
  return `${feedSourceLabel(symbol, payload)} · ${state} · ${delayLabel(payload)} · last bar ${lastBarEt(payload)} · not live CME`;
}
/** Small header badge only — never a full-chart overlay. */
function awaitingBadge(symbol, role, hasLevels) {
  if (role !== "trigger" || hasLevels) return null;
  return symbol === "MNQ" ? "AWAITING SIGNAL" : "ES AWAITING · MONITOR ONLY";
}
module.exports = { formatPrice, feedSourceLabel, delayLabel, lastBarEt, freshnessLabel, awaitingBadge };
