/** Shared honesty helpers: never render a missing metric as 0%, always label data mode. */
export const DATA_MODE = "PAPER / SIM / TEST";
export const DATA_MODE_NOTE = "Paper/simulated test data — not live trading results and not proof of performance.";
export const fmtPct = (v) => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : `${v}%`);
export const fmtNum = (v, pre = "", post = "") => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : `${pre}${v}${post}`);
/** Feed label: REAL-TIME only for the licensed TradingView tape when TV_DATA_MODE=realtime.
 *  Yahoo (or anything else) is never "live". Prefer the backend's measured
 *  label ("DELAYED ~10m" / "STALE · 1.2d old") over a hard-coded 10m. */
export const feedLabel = (tick) => {
  const src = tick?.source || tick?.data_source;
  if (src === "tradingview:live" && tick?.data_mode === "realtime") return "REAL-TIME";
  if (tick?.data_label && tick.data_label !== "REAL-TIME") return tick.data_label;
  return "DELAYED 10m";
};
export const RISK_DISCLAIMER =
  "Futures trading involves substantial risk of loss and is not suitable for all investors. This is education and structured practice, not financial advice. Past performance is not indicative of future results.";
export const SIGNALS_NOTE = "PAPER signals · display-only · no orders are placed automatically.";
export const SIM = "SIM";
export const PAPER = "PAPER";
export const hasNum = (v) => v !== null && v !== undefined && !Number.isNaN(Number(v));
