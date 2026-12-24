import React, { useEffect, useRef, useState } from "react";
import axios from "axios";
const { pnlSessionSummary, PNL_COPY } = require("./pnlSessions");
const { syncLabel, ROLE_GUIDANCE, LIMITS } = require("./dualAvatarMimic");

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const money = (v) => (typeof v === "number"
  ? `${v < 0 ? "-" : "+"}$${Math.abs(v).toFixed(2)}` : "—");

/**
 * Dual Avatar + P&L counters (founder directive Dec 23, 2026).
 * Counters come from GET /paper-bridge/pnl-sessions (journal-derived
 * on the backend); if that source is unreachable the panel derives
 * the same counters from the journal entries already loaded and
 * labels the source — it never invents a number. Avatar section
 * states the honest lip-sync source and each character's role.
 * Paper only, no order authority.
 */
export default function DualAvatarPnlPanel({ lang, journalEntries }) {
  const es = lang === "es";
  const t = PNL_COPY[es ? "es" : "en"];
  const [backend, setBackend] = useState(null);
  const latest = useRef(0);

  useEffect(() => {
    const id = ++latest.current;
    axios.get(`${API}/paper-bridge/pnl-sessions`,
      { withCredentials: true, timeout: 15000 })
      .then((r) => { if (id === latest.current) setBackend(r.data); })
      .catch(() => { if (id === latest.current) setBackend(null); });
  }, []);

  const local = pnlSessionSummary(journalEntries || []);
  const s = backend && backend.day_session ? {
    dateEt: backend.date_et,
    daySession: { ...backend.day_session },
    overnightSession: { ...backend.overnight_session },
    overnightStarting: { ...backend.overnight_starting },
    calendarDay: { ...backend.calendar_day },
    bridge: backend.bridge_risk_counter || null,
  } : local;
  const source = backend && backend.day_session
    ? (es ? "fuente: diario del backend" : "source: backend journal")
    : (es ? "fuente: diario cargado (backend no respondió)"
          : "source: loaded journal (backend did not answer)");

  const row = (label, b, testId) => (
    <div className="flex justify-between gap-3" data-testid={testId}>
      <span className="text-white/70">{label}</span>
      <span>
        <b className={b.pnl < 0 ? "text-red-300" : "text-emerald-300"}>
          {money(b.pnl)}
        </b>
        <span className="text-white/50">
          {` · ${b.trades} ${t.trades} · ${b.wins}W/${b.losses}L` + ((b.win_rate ?? b.winRate) != null ? ` · ${Math.round((b.win_rate ?? b.winRate) * 100)}% ${t.winRate}` : "")}
        </span>
      </span>
    </div>
  );

  return (
    <section data-testid="dual-avatar-pnl-panel"
      className="rounded-lg border border-cyan-500/30 p-3 bg-[#101820] text-xs text-white">
      <h3 className="text-sm font-bold text-cyan-200">{t.title}</h3>
      <p className="text-white/50 mt-0.5">{s.dateEt} ET · {source}</p>
      <div className="mt-2 space-y-1">
        {row(t.day, s.daySession, "pnl-day-session")}
        {row(t.overnight, s.overnightSession, "pnl-overnight-session")}
        {row(t.overnightStarting, s.overnightStarting, "pnl-overnight-starting")}
        {row(t.calendar, s.calendarDay, "pnl-calendar-day")}
        {s.bridge && typeof s.bridge.value === "number" && (
          <div className="flex justify-between gap-3" data-testid="pnl-bridge-counter">
            <span className="text-amber-200/80">{t.bridge}</span>
            <b className="text-amber-200">{money(s.bridge.value)}</b>
          </div>
        )}
      </div>
      <p className="text-white/50 mt-2">{t.note}</p>
      <div className="mt-3 border-t border-white/10 pt-2 space-y-1">
        <p className="text-white/70">{ROLE_GUIDANCE[es ? "es" : "en"].teacher}</p>
        <p className="text-white/70">{ROLE_GUIDANCE[es ? "es" : "en"].enforcer}</p>
        <p className="text-amber-200" data-testid="avatar-sync-honesty">
          {syncLabel("ESTIMATED_TEXT_TIMELINE", lang)}
          {es ? " — sube a anclada a palabras cuando el navegador emite eventos de palabra; nunca se afirma sincronía de fonemas sin tiempo medido."
              : " — upgrades to word-anchored when the browser emits word-boundary events; phoneme sync is never claimed without measured timing."}
        </p>
        <p className="text-white/40">
          {`canPlaceOrders=${LIMITS.canPlaceOrders} · paperOnly=${LIMITS.paperOnly}`}
        </p>
      </div>
    </section>
  );
}
