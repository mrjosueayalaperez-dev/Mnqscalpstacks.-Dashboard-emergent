/**
 * Agent-level explanation V4 (founder Dec 22, 2026): clicking an
 * A1–A9 agent explains identity, status, evidence + timestamps,
 * missing records, dependencies, discrepancies, operational
 * consequence, and next verification — EN/ES. Unavailable
 * evidence is labeled unavailable, never shown as validation.
 * Pure logic, CommonJS for node --test. Supporting-only agents:
 * trade_permission is always false here.
 */
const AGENT_IDENTITY = {
  A1: { en: "Director brief — rolls up A2–A9 into one attention list", es: "Resumen del Director — reúne A2–A9 en una lista de atención", deps: ["A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9"] },
  A2: { en: "Market data / feed truth — freshness and delay honesty", es: "Datos de mercado / verdad del feed — frescura y retraso honesto", deps: [] },
  A3: { en: "DOM / depth context — ESTIMATED tape, not true depth", es: "Contexto DOM / profundidad — cinta ESTIMADA, no profundidad real", deps: ["A2"] },
  A4: { en: "Structure / levels context supporting Strategy B boundaries", es: "Contexto de estructura / niveles que apoya los límites de la Estrategia B", deps: ["A2"] },
  A5: { en: "Big-trade / footprint watch — thresholds PROPOSED until ratified", es: "Vigilancia de operaciones grandes / footprint — umbrales PROPUESTOS hasta ratificarse", deps: ["A2"] },
  A6: { en: "Gamma context — delayed, supporting only", es: "Contexto gamma — retrasado, solo de apoyo", deps: ["A2"] },
  A7: { en: "Cross-market context (ES/MES vs MNQ) — divergence warning only", es: "Contexto entre mercados (ES/MES vs MNQ) — solo aviso de divergencia", deps: ["A2"] },
  A8: { en: "Independent verification — discrepancies vs the journal/dashboard", es: "Verificación independiente — discrepancias vs el diario/panel", deps: ["A1", "A2"] },
  A9: { en: "Sentinel oversight — WATCH_ONLY, reports, never trades", es: "Supervisión Sentinel — SOLO VIGILA, reporta, nunca opera", deps: ["A1", "A8"] },
};

const HEALTHY = new Set(["OK", "COMPLIANT", "OK_DELAYED", "DELAYED-WITHIN-TOLERANCE"]);

function explainAgent(agent, ctx, lang) {
  const es = lang === "es";
  const a = agent || {};
  const id = String(a.agent_id || "?").toUpperCase();
  const identity = AGENT_IDENTITY[id] || { en: "Supporting agent", es: "Agente de apoyo", deps: [] };
  const records = Array.isArray(a.records) ? a.records : [];
  const status = String(a.status || "NO_DATA");
  const healthy = HEALTHY.has(status);
  const missing = [];
  if (!records.length) missing.push(es ? "sin registros en este ciclo" : "no records this cycle");
  if (a.record_count === 0) missing.push(es ? "conteo de registros = 0 (silencioso)" : "record_count = 0 (silent)");
  const discrepancies = records.filter((r) =>
    /DISCREPANCY|UNVERIFIABLE|ESTIMATED|PROPOSED/i.test(String((r && r.classification) || "")));
  const evidence = records.slice(0, 4).map((r) => ({
    classification: String((r && r.classification) || "—"),
    at: (r && (r.timestamp_et || r.timestamp_utc)) || (ctx && ctx.generated_at) || null,
    note: String((r && (r.note || r.uncertainty)) || "").slice(0, 240),
    refs: Array.isArray(r && r.evidence_refs) ? r.evidence_refs.slice(0, 3) : [],
  }));
  return {
    agent_id: id,
    title: (a.label && (a.label[es ? "es" : "en"] || a.label.en)) || id,
    identity: identity[es ? "es" : "en"],
    status,
    healthy,
    verdict: healthy
      ? (es ? "Saludable en este ciclo — evidencia presente abajo." : "Healthy this cycle — evidence below.")
      : (es ? "Necesita atención — la evidencia faltante NO es validación." : "Needs attention — missing evidence is NOT validation."),
    record_count: Number(a.record_count) || 0,
    classifications: a.classifications || {},
    evidence,
    evidence_available: evidence.length > 0,
    missing,
    dependencies: identity.deps,
    discrepancies: discrepancies.map((r) => String(r.classification)),
    consequence: healthy
      ? (es ? "Paper puede usarlo como contexto de apoyo; nunca autoriza una operación." : "Paper may use it as supporting context; it never authorizes a trade.")
      : (es ? "Trátalo como contexto no confiable hasta verificar; paper sigue con sus puertas $369/-$600." : "Treat as untrusted context until verified; paper keeps its $369/-$600 gates."),
    next_verification: missing.length || discrepancies.length
      ? (es ? "Confirmar registros nuevos con marca de tiempo y resolver la discrepancia/umbral en el próximo ciclo." : "Confirm fresh timestamped records and resolve the discrepancy/threshold next cycle.")
      : (es ? "Revisar frescura en el próximo ciclo (60s)." : "Re-check freshness next cycle (60s)."),
    generated_at: (ctx && ctx.generated_at) || null,
    trade_permission: false,
    supporting_only: true,
  };
}

module.exports = { AGENT_IDENTITY, HEALTHY, explainAgent };
