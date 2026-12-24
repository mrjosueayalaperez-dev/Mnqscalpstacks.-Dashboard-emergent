/** Paper signal alert feed logic (Dec 24, 2026). Pure CommonJS.
 * Executions/exits/blocked-qualified surface visibly; routine
 * NOT_QUALIFIED rejections never alert. Paper only, delayed tape. */
function alertTitle(a, lang) {
  const label = lang === "es" ? a.label_es : a.label_en;
  return `${label} · ${a.symbol || "MNQ"}${a.action ? " " + a.action : ""}`;
}
function alertBody(a, lang) {
  const bits = [];
  if (typeof a.fill_price === "number") bits.push(`@ ${a.fill_price.toFixed(2)}`);
  if (typeof a.sl_price === "number") bits.push(`SL ${a.sl_price.toFixed(2)}`);
  if (typeof a.tp_price === "number") bits.push(`TP ${a.tp_price.toFixed(2)}`);
  if (a.reason) bits.push(a.reason);
  if (typeof a.daily_pnl === "number")
    bits.push(`${lang === "es" ? "contador" : "counter"} $${a.daily_pnl.toFixed(2)}`);
  bits.push(lang === "es" ? "PAPER · datos retrasados" : "PAPER · delayed tape");
  return bits.join(" · ");
}
/** New alerts since last seen seq, oldest first for notification order. */
function newAlerts(alerts, lastSeenSeq) {
  return (alerts || []).filter((a) => (a.seq || 0) > (lastSeenSeq || 0))
    .sort((x, y) => (x.seq || 0) - (y.seq || 0));
}
module.exports = { alertTitle, alertBody, newAlerts };
