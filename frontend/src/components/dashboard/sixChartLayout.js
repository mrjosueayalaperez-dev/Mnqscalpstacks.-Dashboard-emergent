// Six-chart vision (founder Dec 23, 2026): MNQ top / ES bottom, switchable.
// Top row = indicators, bottom row = entry/stop/TP1/TP2. Honest feeds:
// MNQ native = delayed supplied tape; ES embed = SPX500 CFD proxy, never
// labeled real-time CME. Entry levels only from a supplied signal for that
// instrument — never invented, never copied across instruments.
export const SIX_TIMEFRAMES = [
  { tf: "1m", tv: "1", label: "1m · ENTRY" },
  { tf: "5m", tv: "5", label: "5m · BIAS" },
  { tf: "15m", tv: "15", label: "15m · RANGE" },
];
export function sixChartLayout(top = "MNQ") {
  const topInst = top === "ES" ? "ES" : "MNQ";
  const bottomInst = topInst === "MNQ" ? "ES" : "MNQ";
  const row = (instrument, role) => SIX_TIMEFRAMES.map((t) => ({
    instrument, role, ...t,
    feed: instrument === "MNQ" ? "MNQ · delayed supplied tape · not live CME" : "ES · SPX500 CFD proxy · not ES futures",
    native: instrument === "MNQ",
  }));
  return { top: topInst, bottom: bottomInst, cells: [...row(topInst, "indicators"), ...row(bottomInst, "entry")] };
}
export function entryLevelsFor(instrument, signals = {}) {
  const s = signals[instrument];
  if (!s) return { instrument, status: "AWAITING SIGNAL", levels: [] };
  const levels = [["ENTRY", s.entry_price ?? s.entry], ["STOP", s.stop_loss ?? s.stop],
    ["TP1", s.tp1], ["TP2", s.tp2]]
    .filter(([, p]) => typeof p === "number")
    .map(([label, price]) => ({ label, price }));
  return { instrument, status: levels.length ? "LIVE LEVELS" : "AWAITING SIGNAL", side: s.side || null, levels };
}
