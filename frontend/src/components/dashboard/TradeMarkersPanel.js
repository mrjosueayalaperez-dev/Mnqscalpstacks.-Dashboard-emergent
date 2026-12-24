import React, { useEffect, useRef, useState } from "react";
import axios from "axios";
const { buildTradeMarkers, MARKER_COPY } = require("./tradeMarkers");

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const px = (v) => (typeof v === "number" ? v.toFixed(2) : "—");
const money = (v) => (typeof v === "number"
  ? `${v < 0 ? "-" : "+"}$${Math.abs(v).toFixed(2)}` : "—");

/**
 * Historical paper-trade markers traced to journal rows
 * (founder directive Dec 24, 2026). Backend
 * GET /paper-bridge/trade-markers first; loaded-journal derivation
 * labeled as fallback. TP2 only when recorded. Paper only.
 */
export default function TradeMarkersPanel({ lang, journalEntries }) {
  const es = lang === "es";
  const t = MARKER_COPY[es ? "es" : "en"];
  const [backend, setBackend] = useState(null);
  const latest = useRef(0);
  useEffect(() => {
    const id = ++latest.current;
    axios.get(`${API}/paper-bridge/trade-markers?limit=12`,
      { withCredentials: true, timeout: 15000 })
      .then((r) => { if (id === latest.current) setBackend(r.data); })
      .catch(() => { if (id === latest.current) setBackend(null); });
  }, []);
  const local = buildTradeMarkers(journalEntries || [], 12);
  const markers = backend && Array.isArray(backend.markers)
    ? backend.markers.map((m) => ({
      markerId: m.marker_id, direction: m.direction,
      entryPrice: m.entry_price, stopLoss: m.stop_loss, tp1: m.tp1,
      tp2: m.tp2, exitPrice: m.exit_price, exitTime: m.exit_time,
      realizedPnl: m.realized_pnl, flags: m.flags || [],
      complete: m.complete }))
    : local.markers;
  const source = backend && Array.isArray(backend.markers)
    ? (es ? "fuente: diario del backend" : "source: backend journal")
    : (es ? "fuente: diario cargado" : "source: loaded journal");
  return (
    <section data-testid="trade-markers-panel"
      className="rounded-lg border border-cyan-500/30 p-3 bg-[#101820] text-xs text-white">
      <h3 className="text-sm font-bold text-cyan-200">{t.title}</h3>
      <p className="text-white/50 mt-0.5">{source}</p>
      <div className="mt-2 space-y-1">
        {markers.length === 0 && (
          <p className="text-white/50" data-testid="trade-markers-empty">
            {es ? "Sin marcadores en el diario cargado."
              : "No markers in the loaded journal."}
          </p>)}
        {markers.map((m) => (
          <div key={m.markerId} data-testid="trade-marker-row"
            className="flex flex-wrap justify-between gap-2">
            <span className="text-white/70">
              {`${m.direction || "?"} ${px(m.entryPrice)} → ${px(m.exitPrice)}`}
              <span className="text-white/40">
                {` · SL ${px(m.stopLoss)} · TP1 ${px(m.tp1)} · TP2 ${px(m.tp2)}`}
              </span>
            </span>
            <span>
              <b className={m.realizedPnl < 0
                ? "text-red-300" : "text-emerald-300"}>
                {money(m.realizedPnl)}
              </b>
              {!m.complete && (
                <span className="text-amber-200">
                  {` · ${m.flags.join(",")}`}
                </span>)}
            </span>
          </div>))}
      </div>
      <p className="text-white/50 mt-2">{t.note}</p>
    </section>
  );
}
