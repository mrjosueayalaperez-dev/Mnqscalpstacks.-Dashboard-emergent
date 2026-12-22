import React, { useEffect, useState } from "react";
import axios from "axios";
import { STATUS_COPY } from "@/lib/statusCopy";
import { explainAgent } from "./agentExplain";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/**
 * Agent context panel (Dec 17, 2026): renders GET /api/agent-context —
 * the A1 Director + A2–A9 evidence cycle — with an EN/ES toggle.
 * Read-only and supporting-only: this panel can never arm, approve
 * or place a trade, and it says so in both languages.
 */
export default function AgentContextPanel() {
  const [lang, setLang] = useState("en");
  const [ctx, setCtx] = useState(null);
  const [failed, setFailed] = useState(false);
  const [selected, setSelected] = useState(null);
  const t = STATUS_COPY[lang];

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const res = await axios.get(`${API}/agent-context`);
        if (alive) { setCtx(res.data); setFailed(false); }
      } catch (e) {
        if (alive) setFailed(true);
      }
    };
    load();
    const id = setInterval(load, 60000);
    return () => { alive = false; clearInterval(id); };
  }, []);

  return (
    <section
      data-testid="agent-context-panel"
      className="rounded-md border border-white/10 bg-[#111111] p-3 md:p-4"
      aria-label={t.agentContextTitle}
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-black tracking-wide text-white">
            {t.agentContextTitle}
          </h2>
          <p className="mt-1 text-xs text-zinc-400">{t.agentContextSub}</p>
          <p className="mt-1 text-[0.65rem] font-bold tracking-wider text-amber-400">
            {t.paperOnly} · {t.supportingOnly}
          </p>
        </div>
        <div className="flex shrink-0 overflow-hidden rounded-sm border border-white/15"
             role="group" aria-label="Language / Idioma">
          {["en", "es"].map((code) => (
            <button
              key={code}
              onClick={() => setLang(code)}
              data-testid={`agent-context-lang-${code}`}
              aria-pressed={lang === code}
              className={`px-2.5 py-1 text-[0.65rem] font-black tracking-wider transition-colors ${
                lang === code
                  ? "bg-[#34C759] text-black"
                  : "bg-transparent text-zinc-400 hover:text-white"}`}
            >
              {code.toUpperCase()}
            </button>
          ))}
        </div>
      </div>

      {failed && (
        <p className="mt-3 text-xs text-[#FF3B30]" data-testid="agent-context-error">
          {t.unavailable}
        </p>
      )}
      {!failed && !ctx && (
        <p className="mt-3 text-xs text-zinc-500">{t.loading}</p>
      )}
      {ctx && (
        <>
          <ul className="mt-3 divide-y divide-white/5">
            {(ctx.agents || []).map((agent) => (
              <li key={agent.agent_id}
                  className="flex items-center justify-between gap-3 py-2"
                  data-testid={`agent-row-${agent.agent_id}`}>
                <button type="button" data-testid={`agent-explain-${agent.agent_id}`}
                  aria-expanded={selected === agent.agent_id}
                  onClick={() => setSelected(selected === agent.agent_id ? null : agent.agent_id)}
                  className="min-w-0 truncate text-left text-xs text-zinc-200 underline-offset-2 hover:underline">
                  {(agent.label && agent.label[lang]) || agent.agent_id}
                </button>
                <span className="flex shrink-0 items-center gap-2">
                  <span className="text-[0.65rem] font-mono text-zinc-500">
                    {agent.record_count} {t.records}
                  </span>
                  <span className={`rounded-sm px-1.5 py-0.5 text-[0.6rem] font-black tracking-wider ${
                    agent.status === "ERROR"
                      ? "bg-[#FF3B30]/15 text-[#FF3B30]"
                      : ["NOT_BUILT","FORMAT_ONLY","NO_DATA"].includes(agent.status)
                        ? "bg-zinc-700/40 text-zinc-400"
                        : ["ATTENTION","DEGRADED","ESTIMATED","UNVERIFIABLE"].includes(agent.status)
                          ? "bg-amber-400/15 text-amber-400"
                        : "bg-[#34C759]/15 text-[#34C759]"}`}>
                    {agent.status}
                  </span>
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-[0.65rem] text-zinc-500">
            {ctx.bars_supplied} {t.barsSupplied} · {ctx.generated_at}
          </p>
          {ctx.signed_reports && (
            <p className="mt-1 text-[0.65rem] text-zinc-500"
               data-testid="agent-signed-reports">
              {t.signedReports}: {ctx.signed_reports.signed_count}/9
              {ctx.signed_reports.unsigned_count > 0
                ? ` · ${ctx.signed_reports.unsigned_count} ${t.unsignedReports}`
                : ""}
            </p>
          )}
          {selected && (() => {
            const ex = explainAgent(
              (ctx.agents || []).find((a) => a.agent_id === selected), ctx, lang);
            return (
              <div data-testid="agent-explain-detail"
                className="mt-3 rounded-md border border-[#34C759]/30 bg-black/40 p-3 text-xs leading-relaxed text-zinc-300">
                <p className="font-black text-white">{ex.title} · {ex.status}</p>
                <p>{ex.identity}</p>
                <p className={ex.healthy ? "text-[#34C759]" : "text-amber-400"}>{ex.verdict}</p>
                <p>{lang === "es" ? "Registros" : "Records"}: {ex.record_count}
                  {" · "}{Object.entries(ex.classifications).map(([k, v]) => `${k}×${v}`).join(", ") || "—"}</p>
                {ex.evidence_available ? ex.evidence.map((e, i) => (
                  <p key={i} className="font-mono text-[0.65rem] text-zinc-400">
                    {e.classification} · {e.at || "—"}{e.refs.length ? ` · ${e.refs.join("; ")}` : ""}
                    {e.note ? ` — ${e.note}` : ""}
                  </p>)) : (
                  <p className="text-amber-400">{lang === "es"
                    ? "Evidencia no disponible en este ciclo — no es validación."
                    : "Evidence unavailable this cycle — that is not validation."}</p>)}
                {ex.missing.length > 0 && <p>{lang === "es" ? "Falta" : "Missing"}: {ex.missing.join("; ")}</p>}
                <p>{lang === "es" ? "Depende de" : "Depends on"}: {ex.dependencies.join(", ") || "—"}
                  {ex.discrepancies.length ? ` · ${lang === "es" ? "Discrepancias" : "Discrepancies"}: ${ex.discrepancies.join(", ")}` : ""}</p>
                <p>{ex.consequence}</p>
                <p>{lang === "es" ? "Próxima verificación" : "Next verification"}: {ex.next_verification}</p>
                <p className="text-[0.65rem] text-zinc-500">
                  {ctx.generated_at} · trade_permission=false · supporting-only</p>
              </div>
            );
          })()}
          <p className="mt-2 border-t border-white/5 pt-2 text-[0.65rem] leading-relaxed text-zinc-500">
            {t.riskLine}
          </p>
        </>
      )}
    </section>
  );
}
