import React from "react";

// Evidence only. Uses the Phase XI refresh; no timers, extra polling, or writes.
export default function Phase13ReliabilityPanel({ report, lang }) {
  const es = lang === "es";
  if (!report) return null;
  const { totals, checks, coveragePercent, checkedAt } = report;
  const label = state => es
    ? ({ PASS: "Correcto", FAIL: "Incidencia", UNKNOWN: "Sin verificar" }[state])
    : ({ PASS: "Pass", FAIL: "Issue", UNKNOWN: "Unverified" }[state]);
  const color = state => ({
    PASS: "text-emerald-300", FAIL: "text-rose-300", UNKNOWN: "text-amber-300",
  }[state]);
  const status = totals.fail ? (es ? "Incidencias detectadas" : "Issues found")
    : totals.unknown ? (es ? "Verificación incompleta" : "Partially unverified")
    : (es ? "Correcto según la evidencia" : "Healthy as supplied");
  const renderCheck = c => (
    <li key={c.id} className="border-t border-white/10 py-2 break-words">
      <div className="flex flex-wrap items-baseline gap-2">
        <span className={color(c.state)}>{label(c.state)}</span>
        <b>{c.id}</b><span className="text-cyan-200">{c.owner}</span>
      </div>
      <p className="text-white/80">{c.detail}</p>
      <p className="text-white/50">{c.source}</p>
      {c.state !== "PASS" && <p className="text-white/70">{es ? "Acción propuesta" : "Suggested action"}: {c.next}</p>}
    </li>
  );
  return (
    <section data-testid="phase13-reliability" aria-label={es ? "Diagnóstico de fiabilidad" : "Intelligence reliability"}
      className="rounded-lg border border-cyan-500/30 bg-[#101820] p-3 text-xs text-white">
      <h3 className="text-sm font-bold text-cyan-200">{es ? "Fase XIII — Fiabilidad de inteligencia" : "Phase XIII — Intelligence reliability"}</h3>
      <p role="status" className={totals.fail ? "text-rose-300 mt-1" : "text-amber-200 mt-1"}>{status}</p>
      <p className="mt-1 text-white/60">{es ? "Evaluado" : "Evaluated"}: {checkedAt ?? "—"} · {es ? "Solo lectura · Paper" : "Read-only · Paper"}</p>
      <div className="grid grid-cols-3 gap-2 mt-3">
        {["PASS", "FAIL", "UNKNOWN"].map(s => (
          <div key={s} className="border border-white/10 rounded p-2">
            <div className={color(s)}>{label(s)}</div>
            <b className="text-lg">{totals[s.toLowerCase()]}</b>
          </div>
        ))}
      </div>
      <p className="mt-2 text-white/70">{es ? "Cobertura de evidencia" : "Evidence coverage"}: {coveragePercent}%</p>
      <p className="text-white/50">{es ? "No es probabilidad de éxito ni certificación. Los detalles técnicos están en inglés." : "Not a probability of success or independent certification."}</p>
      <h4 className="mt-3 font-semibold">{es ? "Incidencias y pendientes" : "Issues and outstanding evidence"}</h4>
      <ul className="mt-1 max-h-80 overflow-auto">{checks.filter(c => c.state !== "PASS").map(renderCheck)}</ul>
      <details className="mt-2">
        <summary className="cursor-pointer text-cyan-200">{es ? "Comprobaciones correctas" : "Passing checks"} ({totals.pass})</summary>
        <ul>{checks.filter(c => c.state === "PASS").map(renderCheck)}</ul>
      </details>
      <p className="mt-2 text-white/50">{es ? "Sin reparaciones automáticas, órdenes, cambios de riesgo ni reinicios." : "No automatic repairs, orders, risk changes, or restarts."}</p>
    </section>
  );
}
