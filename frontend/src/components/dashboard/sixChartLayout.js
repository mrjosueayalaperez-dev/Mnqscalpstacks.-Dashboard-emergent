// Six-chart vision (founder Dec 23-24, 2026): THREE top / THREE bottom,
// always side-by-side, six total. Default MNQ top x3 / ES bottom x3
// (founder laptop Dec 24: bottom showed only two — the duplicate
// ES+MES proxy panel below the grid; removed in LiveTerminalChart).
// MNQ 1m trigger draws live paper journal/signal levels; ES 1m trigger
// is monitor-only, levels never copied from MNQ, ES paper not approved.
// Honest feeds: both delayed, neither is live CME.
export const SIX_TIMEFRAMES = [
  { tf: "1m", tv: "1", label: "1m · ENTRY" },
  { tf: "5m", tv: "5", label: "5m · BIAS" },
  { tf: "15m", tv: "15", label: "15m · RANGE" },
];
export function sixChartLayout(top = "MNQ") {
  const topInst = top === "ES" ? "ES" : "MNQ";
  const bottomInst = topInst === "MNQ" ? "ES" : "MNQ";
  const row = (instrument, role) => SIX_TIMEFRAMES.map((t) => ({
    instrument, ...t,
    // Both 1m charts are TRIGGER charts (entry/stop/TP1/TP2 row logic);
    // 5m/15m keep indicators (top) / entry context (bottom).
    role: t.tf === "1m" ? "trigger" : role,
    feed: instrument === "MNQ"
      ? "MNQ · delayed Yahoo NQ=F tape (NQ-priced) · not live CME"
      : "ES · delayed Yahoo ES=F · not live CME",
    native: true,
    operational: true,
    showLevels: role === "entry" || t.tf === "1m",
  }));
  const topCells = row(topInst, "indicators");
  const bottomCells = row(bottomInst, "entry");
  return { top: topInst, bottom: bottomInst, topCells, bottomCells, cells: [...topCells, ...bottomCells] };
}
export function entryLevelsFor(instrument, signals = {}, nowMs) {
  const s = signals[instrument];
  if (!s) return { instrument, status: "AWAITING SIGNAL", levels: [], actionable: false };
  const levels = [["ENTRY", s.entry_price ?? s.entry], ["STOP", s.stop_loss ?? s.stop],
    ["TP1", s.tp1], ["TP2", s.tp2]]
    .filter(([, p]) => typeof p === "number" && Number.isFinite(p))
    .map(([label, price]) => ({ label, price }));
  // Delayed tape is never "LIVE", and a stale/missing-time/conflicting
  // or non-active signal is never actionable (900s Gate 2A bound).
  const t = Date.parse(s.created_at || s.ts || "");
  const ageSec = Number.isFinite(t)
    ? ((nowMs || Date.now()) - t) / 1000 : null;
  const stale = ageSec === null || ageSec > 900 || ageSec < -120;
  const actionable = Boolean(levels.length && !stale
    && s.actionable !== false && !s.conflicting
    && (!s.status || s.status === "active"));
  return { instrument, actionable, stale,
    status: !levels.length ? "AWAITING SIGNAL"
      : actionable ? "PAPER LEVELS · DELAYED TAPE"
      : "STALE/CONFLICTING — NOT ACTIONABLE",
    side: s.side || null, levels };
}
