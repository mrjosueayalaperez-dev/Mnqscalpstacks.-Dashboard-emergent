import React from "react";

const { phase12Section } = require("./phase12Optimization");

/**
 * Phase XII — Intelligence Optimization panel (Dec 23, 2026).
 * Renders benchmarking / continuous-learning / market-adaptation /
 * execution-reconciliation / collective-intelligence / performance
 * statuses from supplied evidence only. Datasets that are not fed yet
 * render their honest NO_*_SUPPLIED / INSUFFICIENT_DATA / UNVERIFIABLE
 * states — nothing is fabricated, delayed/proxy data is never labeled
 * real-time CME, and every output is a proposal: no orders, no risk or
 * strategy changes, no self-modification. Paper only: 1 MNQ, $369/-$600.
 */
export default function Phase12OptimizationPanel(props) {
  const { lang, feed, agentReports, benchmarkRecords, mistakes,
    regimeObservations, chartMarkers, ninjaTraderRecords, findings,
    timings, timingScope } = props || {};
  const es = lang === "es";
  // Collective participation from live agent reports when explicit
  // findings are not supplied: presence only, no invented conclusions.
  const derivedFindings = findings || (agentReports || []).map((r) => ({
    participant: r.agent, time: r.timestamp || null,
    source: "agent-reports", verified: false,
  }));
  const s = phase12Section({ lang, feed, records: benchmarkRecords,
    mistakes, observations: regimeObservations, chartMarkers,
    ninjaTraderRecords, findings: derivedFindings, timings });
  const requestTimings = timingScope === "CLIENT_GET_ROUND_TRIP";
  const rows = [
    [es ? "Benchmarking" : "Benchmarking", s.statuses.benchmarking],
    [es ? "Aprendizaje continuo" : "Continuous learning", s.statuses.learning],
    [es ? "Adaptación de mercado" : "Market adaptation", s.statuses.adaptation],
    [es ? "Reconciliación NT" : "NT reconciliation", s.statuses.reconciliation],
    [es ? "Inteligencia colectiva" : "Collective intelligence", s.statuses.collective],
    [requestTimings ? (es ? "Latencia GET del cliente" : "Client GET performance")
      : (es ? "Rendimiento" : "Performance"), s.statuses.performance],
  ];
  return (
    <div data-testid="phase12-optimization-panel"
      className="rounded-lg border border-violet-500/30 bg-black/30 p-3">
      <h3 className="text-sm font-semibold text-violet-200">{s.title}</h3>
      <p className="text-[11px] text-white/50">{s.subtitle}</p>
      <p className="text-[11px] text-white/40 mt-0.5">{s.feed}</p>
      <ul className="text-xs mt-2 space-y-1 text-white/70">
        {rows.map(([label, status]) => (
          <li key={label} className="flex justify-between gap-2">
            <span>{label}</span>
            <span className="text-violet-200">{status}</span>
          </li>
        ))}
      </ul>
      {requestTimings && <p className="text-[11px] text-white/50 mt-1">
        {es ? "Solo solicitudes exitosas; fallos en el registro de evidencia."
            : "Successful requests only; failures listed in Evidence Ledger."}
      </p>}
      {s.collective.missing.length > 0 && (
        <p className="text-[11px] text-white/40 mt-2">
          {es ? "Sin evidencia suministrada: " : "No supplied evidence: "}
          {s.collective.missing.join(", ")}
        </p>
      )}
      <p className="text-[11px] text-white/40 mt-2">
        {es ? "Validación Zelator pendiente — no validado."
            : "Zelator validation pending — not validated."}
      </p>
    </div>
  );
}
