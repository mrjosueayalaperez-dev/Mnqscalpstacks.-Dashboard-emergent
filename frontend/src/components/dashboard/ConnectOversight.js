import React, { useCallback, useEffect, useState } from "react";
import axios from "axios";
import {
  COPY, EVIDENCE_LABELS, agentRows, discrepancies,
  healthRows, progressSummary,
} from "./connectOversightLogic";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/**
 * MNQ AI Connect — Command Oversight section (founder Dec 19, 2026).
 * Read-only governance over the Command Center: health, agent
 * registry/assignments/activity/permissions, progress/trades/journal,
 * discrepancies, audit trail. Failure isolation: every source is
 * fetched independently and a failure renders UNAVAILABLE — this
 * section never blocks dashboard, paper engine, or simulator.
 * No order/arm/flatten/risk control exists here, by construction.
 */
export default function ConnectOversight() {
  const [lang, setLang] = useState(
    () => localStorage.getItem("connect_oversight_lang") || "en"
  );
  const [payload, setPayload] = useState(null);
  const [loading, setLoading] = useState(false);
  const t = COPY[lang];

  const load = useCallback(async () => {
    setLoading(true);
    const get = (path) =>
      axios.get(`${API}${path}`, { withCredentials: true, timeout: 20000 })
        .then((r) => r.data)
        .catch(() => null);
    const [operator, agentContext, agentReports, journal, bridge, e2e] =
      await Promise.all([
        get("/operator/state"),
        get("/agent-context"),
        get("/agent-reports"),
        get("/paper-bridge/journal?limit=50"),
        get("/paper-bridge/status"),
        get("/e2e-proof"),
      ]);
    setPayload({ operator, agentContext, agentReports, journal, bridge, e2e });
    setLoading(false);
  }, []);

  useEffect(() => { load(); }, [load]);

  const pickLang = (code) => {
    setLang(code);
    localStorage.setItem("connect_oversight_lang", code);
  };

  const agents = payload ? agentRows(payload.agentContext, lang) : [];
  const health = payload ? healthRows(payload, lang) : [];
  const flags = payload ? discrepancies(payload, lang) : [];
  const prog = payload ? progressSummary(payload, lang) : null;
  const chip = (label) => (
    <span className="text-[10px] px-1.5 py-0.5 rounded border border-white/20 text-white/70">
      {label}
    </span>
  );

  return (
    <section
      data-testid="connect-oversight"
      className="rounded-xl border border-amber-500/30 bg-[#111111] p-4 text-white"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-base font-bold tracking-wide">{t.title}</h2>
          <p className="text-xs text-white/60">{t.subtitle}</p>
          <p className="text-[11px] text-amber-300 mt-1">{t.boundary}</p>
        </div>
        <div className="flex gap-1">
          {["en", "es"].map((c) => (
            <button key={c} onClick={() => pickLang(c)}
              className={`px-2 py-1 rounded text-xs border ${lang === c ? "bg-amber-500 text-black" : "border-white/20 text-white/70"}`}>
              {c.toUpperCase()}
            </button>
          ))}
          <button onClick={load} disabled={loading}
            className="px-2 py-1 rounded text-xs border border-white/20 text-white/80">
            {t.refresh}
          </button>
        </div>
      </div>

      <p className="text-[11px] text-white/50 mt-2">
        {t.labels}: {EVIDENCE_LABELS.join(" · ")}
        {payload?.agentContext?.generated_at &&
          ` · agent-context as_of=${payload.agentContext.generated_at}`}
      </p>

      {loading && !payload && <p className="text-sm text-white/60 mt-3">{t.loading}</p>}
      {payload && !payload.agentContext && !payload.operator && (
        <p className="text-sm text-red-300 mt-3">{t.unavailable}</p>
      )}

      {payload && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mt-3">
          <div>
            <h3 className="text-sm font-semibold text-amber-200">{t.health}</h3>
            <ul className="mt-1 space-y-1 text-xs">
              {health.map((h) => (
                <li key={h.name} className="flex justify-between gap-2">
                  <span className="text-white/60">{h.name}</span>
                  <span className="text-right">{h.value} {chip(h.label)}</span>
                </li>
              ))}
            </ul>

            <h3 className="text-sm font-semibold text-amber-200 mt-4">{t.progress}</h3>
            <p className="text-xs mt-1">
              daily_pnl=${prog.dailyPnl ?? "—"} · daily_trades={prog.dailyTrades ?? "—"}
              {" "}· max_daily_loss=${prog.maxDailyLoss ?? "—"} {chip(prog.dailyPnl === null ? "UNVERIFIABLE" : "VERIFIED")}
            </p>
            <p className="text-xs text-white/60">
              {Object.entries(prog.journalKinds).map(([k, v]) => `${k}×${v}`).join(" · ") || "—"}
            </p>
            <p className="text-[11px] text-white/50 mt-1">{prog.note}</p>

            <h3 className="text-sm font-semibold text-amber-200 mt-4">{t.audit}</h3>
            <ul className="text-xs mt-1 space-y-0.5">
              {prog.auditTail.map((e, i) => (
                <li key={i}>{e.kind}{e.at ? ` · ${e.at}` : ""}</li>
              ))}
              {!prog.auditTail.length && <li className="text-white/50">—</li>}
            </ul>
          </div>

          <div>
            <h3 className="text-sm font-semibold text-amber-200">{t.registry}</h3>
            <ul className="mt-1 space-y-1.5 text-xs">
              {agents.map((a) => (
                <li key={a.id} className="border-b border-white/5 pb-1">
                  <span className="font-semibold">{a.id} — {a.role}</span>{" "}
                  {chip(a.label)}
                  <div className="text-white/60">
                    {a.assignment} · status={a.status} · records={a.records ?? "—"}
                  </div>
                  <div className="text-white/40">{a.permissions}</div>
                  {a.sentinel && (
                    <div className="text-white/60 mt-0.5" data-testid="a9-sentinel-roles">
                      {Object.values(a.sentinel.roles || {}).map((r) => (
                        <span key={r.label_en} className="inline-block mr-1 mb-0.5">
                          {chip(`${lang === "es" ? r.label_es : r.label_en}: ${r.status}`)}
                        </span>
                      ))}
                      {a.sentinel.escalation && a.sentinel.escalation.level !== "NONE" && (
                        <div className="text-amber-300">
                          {lang === "es" ? a.sentinel.escalation.action_es : a.sentinel.escalation.action}
                        </div>
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ul>

            <h3 className="text-sm font-semibold text-amber-200 mt-4">{t.attention}</h3>
            <ul className="text-xs mt-1 space-y-1">
              {flags.map((f, i) => <li key={i}>• {f}</li>)}
              {!flags.length && <li className="text-white/50">—</li>}
            </ul>
          </div>
        </div>
      )}
    </section>
  );
}
