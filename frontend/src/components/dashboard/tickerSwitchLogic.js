// Phase XIX repair (Dec 23, 2026): renamed from tickerSwitch.js — its
// capitalization conflicted with TickerSwitch.js (component) and broke
// the Vercel production build on case-insensitive resolution.
// ES ticker switch (founder Dec 23, 2026): MNQ display at top of dashboard
// (below FREE banner) gets an ES ticker right next to the blue
// Delta/Volume chart-mode button, switchable MNQ <-> ES.
// Honest feeds: MNQ price = delayed supplied tape; no ES tape is connected
// (backend candles ignore symbol=ES, verified Dec 23) and ES charts below
// are SPX500 CFD proxy — so ES display shows AWAITING FEED, never MNQ
// numbers relabeled, never real-time CME. Paper execution stays MNQ only.
export const TICKERS = ["MNQ", "ES"];
export const TICKER_STORAGE_KEY = "mq_ticker_v1";
export function normalizeTicker(v) { return v === "ES" ? "ES" : "MNQ"; }
export function toggleTicker(v) { return normalizeTicker(v) === "MNQ" ? "ES" : "MNQ"; }
export function tickerDisplay(ticker, tick) {
  const t = normalizeTicker(ticker);
  if (t === "ES") return {
    ticker: "ES", price: null, change: null, changePercent: null,
    dayHigh: null, dayLow: null, status: "AWAITING FEED",
    feed: "ES · no ES tape connected · SPX500 CFD proxy chart below · not ES futures",
    feedEs: "ES · sin cinta ES conectada · gráfico proxy SPX500 abajo · no futuros ES",
    executionSymbol: "MNQ", displayOnly: true,
  };
  const num = (x) => (typeof x === "number" ? x : null);
  return {
    ticker: "MNQ", price: num(tick?.price), change: num(tick?.change),
    changePercent: num(tick?.change_percent), dayHigh: num(tick?.day_high),
    dayLow: num(tick?.day_low), status: tick?.price ? "DELAYED TAPE" : "AWAITING DATA",
    feed: "MNQ · delayed supplied tape · not live CME",
    feedEs: "MNQ · cinta retrasada · no CME en vivo",
    executionSymbol: "MNQ", displayOnly: false,
  };
}
