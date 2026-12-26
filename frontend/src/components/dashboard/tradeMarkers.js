/**
 * Chart-to-journal trade markers — frontend mirror of
 * backend/trade_markers.py (founder directive Dec 24, 2026).
 * Every marker traces to a journal EXECUTION/EXIT row by
 * signal_id + seq. TP2 only when explicitly recorded; otherwise
 * null, analytical/display-only, never invented. Incomplete or
 * unmatched records are flagged. Paper only, canPlaceOrders=false.
 * CommonJS for node --test.
 */
const LIMITS = { paperOnly: true, canPlaceOrders: false, contracts: 1,
  maxPlannedRiskPerTrade: 369, dailyMaxLoss: -600 };
const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
const signalOf = (row, e) => row.signal_id
  || (e.bridge && e.bridge.signal_id)
  || (e.source_alert && e.source_alert.signal_id)
  || e.signal_id || null;

function buildTradeMarkers(rows, limit = 50) {
  const executions = new Map(); const exits = new Map();
  let duplicateOrUnidentified = 0;
  const orphanExecutions = []; // dup/unidentified EXECUTIONs: flagged, never dropped
  for (const row of rows || []) {
    if (!row || typeof row !== "object") continue;
    const e = row.entry && typeof row.entry === "object" ? row.entry : row;
    const kind = String(row.kind || "").toUpperCase();
    const sig = signalOf(row, e);
    const rec = { seq: row.seq ?? null, ts: e.ts || row.ts || null, entry: e };
    if (kind === "EXECUTION" && sig) {
      if (!executions.has(sig)) executions.set(sig, rec);
      else orphanExecutions.push({ ...rec, sig, flag: "DUPLICATE_EXECUTION" });
    } else if (kind === "EXECUTION") {
      orphanExecutions.push({ ...rec, sig: null, flag: "EXECUTION_NO_SIGNAL_ID" });
    } else if (kind === "EXIT") {
      if (sig && !exits.has(sig)) exits.set(sig, rec);
      else duplicateOrUnidentified += 1;
    }
  }
  const markers = [];
  for (const [sig, ex] of executions) {
    const e = ex.entry;
    const action = String(e.action || "").toUpperCase();
    const direction = ["BUY", "LONG"].includes(action) ? "LONG"
      : ["SELL", "SHORT"].includes(action) ? "SHORT" : null;
    const tp2 = num(e.tp2_price ?? e.tp2);
    const flags = [];
    if (!direction) flags.push("DIRECTION_UNAVAILABLE");
    if (num(e.fill_price) == null) flags.push("ENTRY_PRICE_UNAVAILABLE");
    if (num(e.sl_price) == null) flags.push("STOP_UNAVAILABLE");
    if (num(e.tp_price) == null) flags.push("TP1_UNAVAILABLE");
    if (tp2 == null) flags.push("TP2_NOT_RECORDED_ANALYTICAL_ONLY");
    if (!e.symbol) flags.push("SYMBOL_UNAVAILABLE");
    const m = { markerId: `journal:${sig}:${ex.seq}`, signalId: sig,
      executionSeq: ex.seq, symbol: e.symbol || null, direction,
      entryPrice: num(e.fill_price), entryTime: ex.ts,
      stopLoss: num(e.sl_price), tp1: num(e.tp_price), tp2,
      tp2Source: tp2 != null ? "journal_recorded"
        : "not_recorded_analytical_display_only",
      exitPrice: null, exitTime: null, exitReason: null,
      realizedPnl: null, exitSeq: null, flags, complete: false };
    const xr = exits.get(sig);
    if (!xr) flags.push("UNMATCHED_NO_EXIT");
    else {
      exits.delete(sig);
      m.exitPrice = num(xr.entry.fill_price);
      m.exitTime = xr.ts;
      m.exitReason = xr.entry.exit_reason || xr.entry.order_type || null;
      m.realizedPnl = num(xr.entry.exit_pnl ?? xr.entry.realized_pnl);
      m.exitSeq = xr.seq;
      if (m.exitPrice == null) flags.push("EXIT_PRICE_UNAVAILABLE");
      if (m.realizedPnl == null) flags.push("RESULT_UNAVAILABLE");
    }
    m.complete = !flags.some(
      (f) => f !== "TP2_NOT_RECORDED_ANALYTICAL_ONLY");
    markers.push(m);
  }
  for (const [sig, xr] of exits) {
    const x = xr.entry;
    markers.push({ markerId: `journal:${sig}:${xr.seq}`, signalId: sig,
      executionSeq: null, symbol: x.symbol || null,
      direction: String(x.action || "").toUpperCase().includes("LONG")
        ? "LONG" : String(x.action || "").toUpperCase().includes("SHORT")
          ? "SHORT" : null,
      entryPrice: null, entryTime: null, stopLoss: null, tp1: null,
      tp2: null, tp2Source: "not_recorded_analytical_display_only",
      exitPrice: num(x.fill_price), exitTime: xr.ts,
      exitReason: x.exit_reason || x.order_type || null,
      realizedPnl: num(x.exit_pnl ?? x.realized_pnl),
      exitSeq: xr.seq,
      flags: ["UNMATCHED_NO_EXECUTION",
        "TP2_NOT_RECORDED_ANALYTICAL_ONLY"], complete: false });
  }
  for (const rec of orphanExecutions) {
    markers.push({ markerId: `journal:${rec.sig}:${rec.seq}`,
      signalId: rec.sig, executionSeq: rec.seq,
      symbol: rec.entry.symbol || null, direction: null,
      entryPrice: num(rec.entry.fill_price), entryTime: rec.ts,
      stopLoss: num(rec.entry.sl_price), tp1: num(rec.entry.tp_price),
      tp2: null, tp2Source: "not_recorded_analytical_display_only",
      exitPrice: null, exitTime: null, exitReason: null,
      realizedPnl: null, exitSeq: null,
      flags: [rec.flag, "TP2_NOT_RECORDED_ANALYTICAL_ONLY"],
      complete: false });
  }
  markers.sort((a, b) => String(a.entryTime || a.exitTime || "")
    .localeCompare(String(b.entryTime || b.exitTime || "")));
  return { surface: "trade_markers", environment: "PAPER",
    source: "execution_journal_execution_exit_rows",
    markers: markers.slice(-Math.max(1, limit)),
    markersTotal: markers.length,
    complete: markers.filter((m) => m.complete).length,
    incompleteOrUnmatched: markers.filter((m) => !m.complete).length,
    duplicateOrUnidentifiedExits: duplicateOrUnidentified,
    duplicateOrUnidentifiedExecutions: orphanExecutions.length,
    ...LIMITS };
}

const MARKER_COPY = {
  en: { title: "Paper trade markers — journal-traced",
    note: "Entry/stop/TP1/exit from journal rows (signal + seq). TP2 only when recorded — otherwise analytical/display-only, never invented. Incomplete/unmatched flagged. Paper only." },
  es: { title: "Marcadores paper — trazados al diario",
    note: "Entrada/stop/TP1/salida desde filas del diario (señal + seq). TP2 solo cuando está registrado — si no, analítico/solo visual, nunca inventado. Incompletos/sin pareja marcados. Solo paper." },
};
module.exports = { LIMITS, MARKER_COPY, buildTradeMarkers };
