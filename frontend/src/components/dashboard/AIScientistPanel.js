import React, { useState } from "react";
const { scientistSection } = require("./aiScientist");

/** M&Q AI Scientist v0.1 (Dec 26, 2026) — RESEARCH ONLY panel.
 * Reuses Phase VII Research Lab logic via aiScientist.js. Displays
 * experiments/evidence/failures/founder decisions EN/ES honestly:
 * Zelator FAIL, promotion BLOCKED, sample 30 vs 200 required.
 * tradePermission=false, canPlaceOrders=false, autoApply=false.
 * Strategy B frozen, $369/-$600, delayed/simulated labeled, no orders,
 * no broker/arm, no recurring AI expense (deterministic local logic). */
export default function AIScientistPanel() {
  const [lang, setLang] = useState("en");
  const s = scientistSection(lang);
  const es = lang === "es";
  return (
    <section aria-label="M&Q AI Scientist research only"
      style={{ border: "1px solid #334155", borderRadius: 12, padding: 16 }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
        <h3 style={{ margin: 0 }}>{s.title}</h3>
        <button type="button" onClick={() => setLang(es ? "en" : "es")}>
          {es ? "EN" : "ES"}
        </button>
      </div>
      <p>{s.note} · tradePermission=false · canPlaceOrders=false · autoApply=false</p>
      <ul>
        {s.components.map((c) => (
          <li key={c.id}>{c.name} — {c.status}</li>
        ))}
      </ul>
      <p>
        {es ? "Evidencia" : "Evidence"}: journal {s.evidence.journalEntriesRecovered}
        {" "}· {es ? "muestra" : "sample"} {s.evidence.pairedTradesSample}/{s.evidence.requiredObservations}
        {" "}· {es ? "sesiones requeridas" : "sessions required"} {s.evidence.requiredSessions}
        {" "}· Zelator: {s.evidence.zelatorVerdict}
        {" "}· {es ? "promoción" : "promotion"}: {s.evidence.candidatePromotion}
        {" "}· {s.evidence.dataLabel}
      </p>
      <p><strong>{es ? "Fallos / bloqueos" : "Failures / blockers"}</strong></p>
      <ul>{s.failures.map((f) => <li key={f}>{f}</li>)}</ul>
      <p><strong>{es ? "Decisiones del fundador" : "Founder decisions"}</strong></p>
      <ul>{s.founderDecisions.map((d) => <li key={d}>{d}</li>)}</ul>
    </section>
  );
}
