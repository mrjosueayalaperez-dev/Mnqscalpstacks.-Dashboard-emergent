/**
 * Deterministic TradingView chart URL (direct `widgetembed` iframe).
 *
 * Why not the official embed script (`embed-widget-advanced-chart.js`)?
 * 1. TV blocks CME futures symbols (CME_MINI:MNQ1!) in anonymous embeds —
 *    CAPITALCOM:SPX500 is a real-time S&P 500 CFD that tracks ES 1:1 (founder Dec 22, 2026: main 1m chart = ES, not US100).
 * 2. The script loader nondeterministically ignores `theme: "dark"` in its
 *    fragment config (renders light) and misplaces the iframe below the
 *    container. Query-param `widgetembed` URLs are stable and loader-free.
 */
// CME_MINI:ES1! is the true contract but TV blocks it in anonymous embeds. Main chart
// defaults to the ES proxy (SPX500 CFD) and ALWAYS shows PROXY_LABEL. Paper stays MNQ.
// Override via REACT_APP_TV_SYMBOL once a licensed/authenticated embed is available.
export const TV_SYMBOL = process.env.REACT_APP_TV_SYMBOL || "CAPITALCOM:SPX500"; // ES main chart (Dec 22, 2026)
export const IS_PROXY = TV_SYMBOL !== "CME_MINI:ES1!";
export const PROXY_LABEL = IS_PROXY ? "ES · Proxy: SPX500 CFD (not ES futures)" : "CME_MINI:ES1!";

// Lawful live reference (Dec 20, 2026): TradingView data is display-only
// (Terms §3) and paid plans do not change widget data — widgets stream
// delayed data only, CME futures are not available in anonymous embeds.
// The founder's CME subscription is real-time inside TradingView itself,
// so the dashboard links OUT to his layout / the CME symbol for his eyes.
// Nothing here feeds the dashboard tape, strategy, or paper execution.
export const TV_LAYOUT_URL = "https://www.tradingview.com/chart/TZAT3lzi/";
export const TV_CME_SYMBOL = "CME_MINI:ES1!";
export const TV_CME_URL = "https://www.tradingview.com/chart/?symbol=CME_MINI%3AES1!";
// Three charts (Dec 20, 2026 founder: ES + all three): MNQ / ES / MES.
// Embeds are CFD proxies (CME futures blocked in anonymous embeds);
// live CME links open TradingView where founder subscription is real-time.
// Dec 22, 2026 cash audit: the ONLY cash CFD left is the MNQ card —
// US100 (Nasdaq-100 cash) is the intentional MNQ structure
// proxy, NOT ES and NOT MNQ futures. ES + MES cards and the main chart
// are CAPITALCOM:SPX500 (S&P 500 CFD, ES proxy). No ES chart uses US100.
export const CHART_SYMBOLS = [
  { key: "MNQ", name: "MNQ · Micro Nasdaq", cme: "CME_MINI:MNQ1!", proxy: "CAPITALCOM:US100", proxyLabel: "MNQ proxy: US100 CASH CFD — Nasdaq cash, not MNQ futures, not ES" },
  { key: "ES", name: "ES · E-mini S&P 500", cme: "CME_MINI:ES1!", proxy: "CAPITALCOM:SPX500", proxyLabel: "ES proxy: SPX500 CFD (not ES futures)" },
  { key: "MES", name: "MES · Micro S&P 500", cme: "CME_MINI:MES1!", proxy: "CAPITALCOM:SPX500", proxyLabel: "MES proxy: SPX500 CFD (not MES futures)" },
];
export const tvCmeUrl = (cme) => `https://www.tradingview.com/chart/?symbol=${encodeURIComponent(cme)}`;
export const TV_NQ_URL = tvCmeUrl("CME_MINI:NQ1!");

export function buildTvEmbedUrl({ interval = "1", hideSideToolbar = true, withDateRanges = false, indicators, symbol } = {}) {
  const params = new URLSearchParams({
    symbol: symbol || TV_SYMBOL,
    interval,
    theme: "dark",
    style: "1",
    locale: "en",
    timezone: "America/New_York",
    hidesidetoolbar: hideSideToolbar ? "1" : "0",
    withdateranges: withDateRanges ? "1" : "0",
    allow_symbol_change: "0",
    saveimage: "0",
    hideideas: "1",
  });
  // Frame 5m to the session; leave 1m at default zoom (recent candles, like the TV app)
  if (interval === "5") params.set("range", "1D");
  // Founder TradingView MNQ.SCALP.STACKS indicators, toggleable from the
  // dashboard indicator panel: white EMA21, RED VWAP, volume. No RSI.
  // (EST bubbles + orange price line live on the native SIGNAL chart —
  // the anonymous TV embed cannot draw tick bubbles.)
  const ind = indicators || {};
  const studies = [];
  if (ind.ema8 !== false) studies.push({ id: "MAExp@tv-basicstudies", inputs: { length: 8 } });
  if (ind.ema21 !== false) studies.push({ id: "MAExp@tv-basicstudies", inputs: { length: 21 } });
  if (ind.vwap !== false) studies.push({ id: "VWAP@tv-basicstudies" });
  if (ind.volume !== false) studies.push({ id: "Volume@tv-basicstudies" });
  params.set("studies", JSON.stringify(studies));
  params.set("studies_overrides", JSON.stringify({
    "moving average exponential.length": 21,
    "moving average exponential.plot.color": "#FFFFFF",
    "moving average exponential.plot.linewidth": 2,
    "vwap.vwap.color": "#FF3B30",
    "vwap.vwap.linewidth": 2,
  }));
  return `https://www.tradingview-widget.com/widgetembed/?${params.toString()}`;
}
