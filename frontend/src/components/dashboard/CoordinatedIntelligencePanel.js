import React from "react";
import { HIERARCHY, investigate, enforcerAnswer, teacherLesson }
  from "./coordinatedIntelligence";

/**
 * Coordinated Intelligence panel — evidence investigation view.
 * Renders only supplied evidence; defaults to NO_EVIDENCE / UNVERIFIABLE.
 * Paper only; no order controls. Wiring to live journal/agent-context is a
 * follow-up: pass journalEvents/agentReports/feed/connect as props.
 */
export default function CoordinatedIntelligencePanel(props) {
  const { lang } = props || {};
  const inv = investigate(props || {});
  const es = lang === "es";
  return (
    <section data-testid="coordinated-intelligence">
      <h2>{es ? "Inteligencia Coordinada" : "Coordinated Intelligence"}</h2>
      <div>{HIERARCHY.map((h) => `${h.name}: ${h.role}`).join(" · ")}</div>
      <div data-testid="ci-classification">
        {inv.instrument} · {inv.at || (es ? "sin hora" : "no time")} · {inv.classification}
        {" · "}{es ? "Validación" : "Validation"}: {inv.validationVerdict}
        {" · "}Feed: {inv.feedClass}
      </div>
      <p data-testid="ci-enforcer"><strong>Enforcer:</strong> {enforcerAnswer(inv, lang)}</p>
      <p data-testid="ci-teacher"><strong>Teacher:</strong> {teacherLesson(inv, lang)}</p>
      <ol>
        {inv.steps.map((s) => (
          <li key={`${s.agent}-${s.action}`}>{s.agent} — {s.action}: {s.detail}</li>
        ))}
      </ol>
      {inv.missingEvidence.length > 0 && (
        <div data-testid="ci-missing">
          {es ? "Evidencia faltante" : "Missing evidence"}: {inv.missingEvidence.join(", ")}
        </div>
      )}
      <div>
        {es
          ? "Paper solamente. Agentes de solo lectura; sin ejecución en vivo."
          : "Paper only. Read-only agents; no live execution."}
      </div>
    </section>
  );
}
