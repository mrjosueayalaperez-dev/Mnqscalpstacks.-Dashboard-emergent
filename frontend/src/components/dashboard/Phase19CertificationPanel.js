import React from "react";
const { buildRepairs, certification, phasePackages, auditGaps, sim101State } =
  require("./phase19Certification");

/** Phase XIX — Operational Integration & Certification (Dec 23, 2026).
 *  Build repairs + component certification on evidence only; no PASS
 *  without verified evidence and independent validation. Paper only. */
export default function Phase19CertificationPanel({ evidence, packages, gaps, sim101, lang }) {
  const es = lang === "es";
  const cert = certification(evidence);
  const pkgs = phasePackages(packages);
  const audit = auditGaps(gaps);
  const sim = sim101State(sim101);
  return (
    <div data-testid="phase19-certification" className="rounded-lg border border-white/10 p-3">
      <h3 className="text-sm font-semibold text-cyan-200">
        {es ? "Fase XIX — Integración Operacional y Certificación"
            : "Phase XIX — Operational Integration & Certification"}
      </h3>
      <p className="text-[11px] text-white/60">
        {es ? "Reparar el build, integrar, certificar con evidencia · solo paper · $369/-$600"
            : "Repair the build, integrate, certify on evidence · paper only · $369/-$600"}
      </p>
      <ul className="text-[11px] mt-2 space-y-0.5 text-white/70">
        {buildRepairs().map((r) => (
          <li key={r.id}>🔧 {r.file} — {r.fix} · {r.status}</li>
        ))}
        <li data-testid="phase19-verdict">
          {es ? "Certificación" : "Certification"}: {cert.verdict} ({cert.passCount}/{cert.total})
        </li>
        {cert.rows.map((r) => <li key={r.id}>• {r.label} — {r.status}</li>)}
        <li>{es ? "Paquetes" : "Packages"} XIII–XVIII:{" "}
          {pkgs.map((p) => `${p.phase}:${p.status}`).join(" · ")}</li>
        <li>{es ? "Brechas de auditoría" : "Audit gaps"}: {audit.status}
          {audit.total ? ` (${audit.closed}/${audit.total} closed)` : ""}</li>
        <li>Sim101: {sim.status} · {es ? "órdenes" : "order submission"}: OFF</li>
      </ul>
      <p className="text-[11px] text-white/40 mt-2">
        {es ? "Sin PASS independiente de Zelator todavía — no validado."
            : "No independent Zelator PASS yet — not validated."}
      </p>
    </div>
  );
}
