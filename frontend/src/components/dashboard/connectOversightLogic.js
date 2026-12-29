/**
 * MNQ AI Connect — Command Oversight logic (founder Dec 19, 2026).
 *
 * Connect is the oversight/governance layer over the Command Center:
 * observe, verify, report, flag discrepancies, preserve audit trail.
 * Oversight is NOT trading authority — no order/arm/flatten/risk
 * control exists here, by construction. Read-only GET surfaces only:
 * operator/state, agent-context, agent-reports, paper-bridge/journal,
 * paper-bridge/status, e2e-proof. Any source failing renders
 * UNAVAILABLE; the dashboard/paper/simulator never depend on this.
 *
 * Evidence labels (approved): VERIFIED / ESTIMATED / DELAYED /
 * PROPOSED / UNVERIFIABLE / AI INTERPRETATION. No agent certifies
 * its own work: signed/unsigned report counts shown as-is.
 *
 * CommonJS so node --test loads it exactly as bundled.
 */

const EVIDENCE_LABELS = [
  "VERIFIED", "ESTIMATED", "DELAYED", "PROPOSED",
  "UNVERIFIABLE", "AI INTERPRETATION",
];

/** Agent registry: assignments + permissions (all read-only). */
const AGENT_REGISTRY = [
  { id: "A1", role: { en: "Director brief", es: "Resumen del Director" },
    assignment: { en: "Summarize A2–A9 evidence; flag attention items",
                  es: "Resumir evidencia A2–A9; marcar atención" } },
  { id: "A2", role: { en: "Market data / feed truth", es: "Datos de mercado / verdad del feed" },
    assignment: { en: "Report feed source, freshness, staleness",
                  es: "Reportar fuente, frescura y retraso del feed" } },
  { id: "A3", role: { en: "DOM estimated tape", es: "DOM cinta estimada" },
    assignment: { en: "Estimated ladder — never true depth",
                  es: "Escalera estimada — nunca profundidad real" } },
  { id: "A4", role: { en: "Footprint & delta (estimated)", es: "Footprint y delta (estimado)" },
    assignment: { en: "Estimated order-flow classification",
                  es: "Clasificación estimada de flujo de órdenes" } },
  { id: "A5", role: { en: "Volume & candle classification", es: "Clasificación de volumen y velas" },
    assignment: { en: "Volume bubbles / candle confirmation (supporting)",
                  es: "Burbujas de volumen / confirmación de velas (apoyo)" } },
  { id: "A6", role: { en: "Gamma context (delayed)", es: "Contexto gamma (retrasado)" },
    assignment: { en: "Delayed gamma walls/flip, supporting only",
                  es: "Muros/flip gamma retrasados, solo apoyo" } },
  { id: "A7", role: { en: "Cross-market NQ vs MNQ", es: "Entre mercados NQ vs MNQ" },
    assignment: { en: "Cross-market agreement check",
                  es: "Verificación de acuerdo entre mercados" } },
  { id: "A8", role: { en: "Independent validation", es: "Validación independiente" },
    assignment: { en: "Validate records; surface discrepancies",
                  es: "Validar registros; mostrar discrepancias" } },
  { id: "A9", role: { en: "Sentinel — 8 watch/report roles", es: "Centinela — 8 roles de vigilancia/reporte" },
    assignment: { en: "Risk · position · compliance · market · feed · safety · incidents · escalation (watch/report only)",
                  es: "Riesgo · posición · cumplimiento · mercado · feed · seguridad · incidentes · escalación (solo vigilancia/reporte)" } },
];

const PERMISSIONS = {
  trade_permission: false,
  can_place_orders: false,
  can_arm_or_flatten: false,
  can_change_risk: false,
  can_override_founder: false,
  mode: "READ_ONLY_OVERSIGHT",
};

/** Map an agent status to its honest evidence label. */
function evidenceLabel(status) {
  const s = String(status || "").toUpperCase();
  if (s === "OK" || s === "COMPLIANT") return "VERIFIED";
  if (s.includes("ESTIMATED")) return "ESTIMATED";
  if (s.includes("DELAYED") || s === "STALE") return "DELAYED";
  if (s.includes("PROPOSED")) return "PROPOSED";
  return "UNVERIFIABLE"; // ATTENTION / DISCREPANCY / NO_DATA / unknown
}

function agentRows(agentContext, lang) {
  const live = {};
  ((agentContext && agentContext.agents) || []).forEach((a) => {
    if (a && a.agent_id) live[a.agent_id] = a;
  });
  return AGENT_REGISTRY.map((reg) => {
    const a = live[reg.id] || null;
    return {
      id: reg.id,
      role: reg.role[lang] || reg.role.en,
      assignment: reg.assignment[lang] || reg.assignment.en,
      status: a ? a.status : "UNAVAILABLE",
      records: a ? a.record_count : null,
      label: a ? evidenceLabel(a.status) : "UNVERIFIABLE",
      permissions: "READ_ONLY · trade_permission=false",
      sentinel: reg.id === "A9" && a ? (a.sentinel || null) : null,
    };
  });
}

/** Items needing founder attention, derived only from real payloads. */
function discrepancies(payload, lang) {
  const out = [];
  const es = lang === "es";
  const ctx = payload && payload.agentContext;
  // Mirror A1 Director attention statuses (backend director.py) plus
  // A8 DISCREPANCY / A9 UNSAFE-STATE / VIOLATION: previously only
  // ATTENTION/DISCREPANCY surfaced, so live A8 UNVERIFIABLE and
  // A9 UNSAFE-STATE (stale tape) were missing from this list even
  // while A1 reported ATTENTION for them. Observe-only: listing a
  // status grants/blocks nothing.
  const ATTENTION = ["ATTENTION", "DISCREPANCY", "UNVERIFIABLE",
    "UNSAFE-STATE", "VIOLATION", "ERROR", "DEGRADED", "NO_DATA",
    "NOT_BUILT", "FORMAT_ONLY", "INSUFFICIENT"];
  ((ctx && ctx.agents) || []).forEach((a) => {
    if (ATTENTION.includes(String(a.status).toUpperCase())) {
      out.push(`${a.agent_id}: ${a.status} (${a.record_count} ${es ? "registros" : "records"}) [UNVERIFIABLE]`);
    }
  });
  const a9 = ((ctx && ctx.agents) || []).find((a) => a.agent_id === "A9");
  const esc = a9 && a9.sentinel && a9.sentinel.escalation;
  if (esc && esc.level && esc.level !== "NONE") {
    out.push(es
      ? `A9 Centinela escalación ${esc.level}: ${(esc.reasons || []).join("; ")} [VERIFIED]`
      : `A9 Sentinel escalation ${esc.level}: ${(esc.reasons || []).join("; ")} [VERIFIED]`);
  }
  const rep = payload && payload.agentReports;
  if (rep && typeof rep.signed_count === "number") {
    if (rep.signed_count === 0) {
      out.push(es
        ? `Reportes firmados: 0/${rep.unsigned_count} sin firmar — ninguno certificado de forma independiente [UNVERIFIABLE]`
        : `Signed reports: 0 signed / ${rep.unsigned_count} unsigned — none independently certified [UNVERIFIABLE]`);
    }
  }
  const e2e = payload && payload.e2e;
  if (e2e && e2e.verdict) {
    out.push(`E2E proof: ${e2e.proven}/${e2e.total} — ${e2e.verdict} [${e2e.proven === e2e.total ? "VERIFIED" : "UNVERIFIABLE"}]`);
  }
  const op = payload && payload.operator;
  if (op && op.risk_approval_status && op.risk_approval_status !== "APPROVED") {
    out.push(es
      ? `Aprobación de riesgo: ${op.risk_approval_status} [VERIFIED]`
      : `Risk approval: ${op.risk_approval_status} [VERIFIED]`);
  }
  if (!ctx) out.push(es ? "agent-context NO DISPONIBLE [UNVERIFIABLE]" : "agent-context UNAVAILABLE [UNVERIFIABLE]");
  if (!op) out.push(es ? "operator/state NO DISPONIBLE [UNVERIFIABLE]" : "operator/state UNAVAILABLE [UNVERIFIABLE]");
  return out;
}

function healthRows(payload, lang) {
  const es = lang === "es";
  const op = (payload && payload.operator) || null;
  const bridge = (payload && payload.bridge) || null;
  const pos = (op && op.position) || {};
  const conn = (op && op.connection && op.connection.status) || null;
  const row = (name, value, label) => ({ name, value, label });
  const na = es ? "NO DISPONIBLE" : "UNAVAILABLE";
  return [
    row(es ? "Motor paper" : "Paper engine",
        op ? `${pos.side || "FLAT"} qty=${pos.qty ?? 0} · paused=${Boolean(op.automation_paused)} · kill=${Boolean(op.kill_switch)}` : na,
        op ? "VERIFIED" : "UNVERIFIABLE"),
    row(es ? "Conexión / broker" : "Connection / broker",
        conn || (bridge && bridge.environment) || na,
        conn || bridge ? "VERIFIED" : "UNVERIFIABLE"),
    row(es ? "Feed de mercado" : "Market feed",
        es ? "DELAYED/STALE (Yahoo NQ=F, no CME tiempo real)" : "DELAYED/STALE (Yahoo NQ=F, not CME real-time)",
        "DELAYED"),
    row(es ? "Persistencia / diario" : "Persistence / journal",
        op ? `persistence_ok=${Boolean(op.persistence_ok)} · journal_failures=${op.journal_failures ?? "—"}` : na,
        op ? "VERIFIED" : "UNVERIFIABLE"),
    row("Connect oversight",
        es ? "Solo lectura — si Connect falla, dashboard/paper/simulador siguen" :
             "Read-only — if Connect fails, dashboard/paper/simulator continue",
        "VERIFIED"),
  ];
}

function progressSummary(payload, lang) {
  const es = lang === "es";
  const op = (payload && payload.operator) || null;
  const entries =
    (payload && payload.journal && payload.journal.journal &&
     payload.journal.journal.entries) ||
    (payload && payload.journal && payload.journal.entries) || [];
  const kinds = {};
  entries.forEach((e) => { const k = e.kind || e.event || "?"; kinds[k] = (kinds[k] || 0) + 1; });
  return {
    dailyPnl: op ? op.daily_pnl : null,
    dailyTrades: op ? op.daily_trades : null,
    maxDailyLoss: op ? op.max_daily_loss : null,
    journalKinds: kinds,
    auditTail: entries.slice(-8).map((e) => ({
      kind: e.kind || e.event || "?",
      at: e.ts || e.timestamp || e.created_at || e.at || null,
    })),
    note: es
      ? "Paper solamente. Connect observa y reporta; no coloca órdenes, no arma, no cambia riesgo."
      : "Paper only. Connect observes and reports; it places no orders, arms nothing, changes no risk.",
  };
}

const COPY = {
  en: {
    title: "MNQ AI CONNECT — COMMAND OVERSIGHT",
    subtitle: "Protectors of the Command Center · observe · verify · report · audit",
    boundary: "OVERSIGHT ≠ TRADING AUTHORITY · READ-ONLY · trade_permission=false",
    health: "System health", registry: "Agent registry · assignments · activity · permissions",
    progress: "Progress · trades · journal", attention: "Discrepancies / founder attention",
    audit: "Audit trail (latest journal events)", refresh: "Refresh oversight",
    loading: "Reading oversight surfaces…",
    unavailable: "Oversight source unavailable — stated, never invented. Dashboard continues without Connect.",
    labels: "Evidence labels",
  },
  es: {
    title: "MNQ AI CONNECT — SUPERVISIÓN DEL COMANDO",
    subtitle: "Protectores del Command Center · observar · verificar · reportar · auditar",
    boundary: "SUPERVISIÓN ≠ AUTORIDAD DE OPERAR · SOLO LECTURA · trade_permission=false",
    health: "Salud del sistema", registry: "Registro de agentes · asignaciones · actividad · permisos",
    progress: "Progreso · operaciones · diario", attention: "Discrepancias / atención del fundador",
    audit: "Auditoría (eventos recientes del diario)", refresh: "Actualizar supervisión",
    loading: "Leyendo superficies de supervisión…",
    unavailable: "Fuente de supervisión no disponible — se declara, nunca se inventa. El dashboard sigue sin Connect.",
    labels: "Etiquetas de evidencia",
  },
};

module.exports = {
  EVIDENCE_LABELS, AGENT_REGISTRY, PERMISSIONS, COPY,
  evidenceLabel, agentRows, discrepancies, healthRows, progressSummary,
};
