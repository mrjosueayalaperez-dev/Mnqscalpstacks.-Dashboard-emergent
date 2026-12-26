import React from "react";

const { phase17Section } = require("./phase17UnifiedOps");

/**
 * Phase XVII — Unified Intelligence Operations panel (Dec 23, 2026).
 * MNQ+ES monitoring, Scout/Analyst/Guardian, A1-A9, Enforcer/Teacher,
 * Connect oversight and continuous learning from supplied evidence only.
 * Unfed datasets render honest NO_*_SUPPLIED / AWAITING_FEED states —
 * nothing fabricated, delayed/proxy never real-time CME, ES
 * monitor/teach-only without ES risk approval. Paper only $369/-$600,
 * no order/risk/strategy authority.
 */
export default function Phase17UnifiedOpsPanel(props) {
  const { lang, feed, agentReports, snapshots, engineFindings,
    sharedEvidence, missions, paperResults } = props || {};
  const es = lang === "es";
  const derivedReports = (Array.isArray(agentReports) ? agentReports : []).filter(Boolean).map((r) => ({
    agent: r.agent, source: "agent-reports",
    timestamp: r.timestamp || null,
  }));
  const s = phase17Section({ lang, feed, snapshots, engineFindings,
    agentReports: derivedReports, sharedEvidence, missions, paperResults });
  const rows = [
    ["MNQ + ES", s.statuses.monitoring],
    ["Scout / Analyst / Guardian", s.statuses.engines],
    ["A1–A9", s.statuses.agents],
    ["Enforcer / Teacher", s.statuses.characters],
    ["MNQ AI Connect", s.statuses.oversight],
    [es ? "Aprendizaje continuo" : "Continuous learning", s.statuses.learning],
  ];
  return (
    <div data-testid="phase17-unified-ops-panel"
      className="rounded-lg border border-emerald-500/30 bg-black/30 p-3">
      <h3 className="text-sm font-semibold text-emerald-200">{s.title}</h3>
      <p className="text-[11px] text-white/50">{s.subtitle}</p>
      <p className="text-[11px] text-white/40 mt-0.5">{s.feed}</p>
      <ul className="text-xs mt-2 space-y-1 text-white/70">
        {rows.map(([label, status]) => (
          <li key={label} className="flex justify-between gap-2">
            <span>{label}</span>
            <span className="text-emerald-200">{status}</span>
          </li>
        ))}
      </ul>
      <p className="text-[11px] text-white/40 mt-2">
        MNQ: {s.monitoring.mnq.status} · ES: {s.monitoring.es.status}
        {" "}({s.monitoring.es.role})
      </p>
      {s.engines.missing.length > 0 && (
        <p className="text-[11px] text-amber-200/80 mt-1" data-testid="phase17-engines-missing">
          {es ? "Scout/Analyst/Guardian sin hallazgos conectados: "
              : "Scout/Analyst/Guardian findings not wired: "}
          {s.engines.missing.join(", ")}
          {es ? " — no disponible, no inventado." : " — unavailable, not invented."}
        </p>
      )}
      {s.agents.missing.length > 0 && (
        <p className="text-[11px] text-white/40 mt-1">
          {es ? "Sin evidencia suministrada: " : "No supplied evidence: "}
          {s.agents.missing.join(", ")}
        </p>
      )}
      <p className="text-[11px] text-white/40 mt-2">
        {es ? "Validación Zelator pendiente — no validado."
            : "Zelator validation pending — not validated."}
      </p>
    </div>
  );
}
