/**
 * Coordinated Intelligence — evidence investigation + memory (Dec 23, 2026).
 *
 * Founder vision: ask the Enforcer "Why did we miss that entry at 9:42?"
 * and get a coordinated, evidence-backed answer — Director scopes it,
 * Market Data verifies the feed, Volume/Candle and Cross-Market contribute
 * only supplied observations, A8 independently validates, A9 checks
 * compliance, MNQ AI Connect oversees, and the Teacher turns the SAME
 * evidence into a lesson. No generic AI answer, no fabricated observations.
 *
 * Hard rules:
 * - Paper/simulation only. Nothing here can place, modify, or authorize an
 *   order. Every agent is read-only (trade_permission=false).
 * - Missing evidence is named, never filled in. Unavailable evidence is
 *   UNVERIFIABLE, never a PASS. Unsigned agent reports cannot validate.
 * - Delayed/proxy/estimated data is labeled as such and can never be
 *   upgraded to real-time CME evidence.
 * - Risk unchanged: 1 contract, $369 max planned risk/trade, -$600 daily.
 * - Memory records only supplied facts and verified simulated outcomes;
 *   win rates are shown only at n>=10 with the sample size.
 */
"use strict";

const LIMITS = { contracts: 1, perTradeRiskCap: 369, dailyLossLimit: -600,
  maxPaperPositions: 1 };

const HIERARCHY = [
  { id: "FOUNDER", name: "Josue Ayala-Perez", role: "Final decision-making authority",
    trade_permission: false },
  { id: "CONNECT", name: "MNQ AI Connect",
    role: "Coordination, verification, oversight, audit", trade_permission: false },
  { id: "ENFORCER", name: "The Enforcer", role: "Teach, Watch, Command — operational intelligence",
    trade_permission: false },
  { id: "TEACHER", name: "The Teacher", role: "Lesson, Coach, Research — educational intelligence",
    trade_permission: false },
];

const AGENTS = [
  { id: "A1", name: "Director", role: "Scope investigation; compare MNQ and ES opportunities" },
  { id: "A2", name: "Market Data", role: "Independently verify both futures feeds and freshness" },
  { id: "A3", name: "DOM & Tape", role: "Liquidity/absorption only when genuine depth is available" },
  { id: "A4", name: "Footprint & Delta", role: "Delta divergence/exhaustion only with real bid/ask data" },
  { id: "A5", name: "Volume & Candles", role: "Breakouts, rejection, candle confirmations" },
  { id: "A6", name: "Gamma Intelligence", role: "Instrument-relevant market context" },
  { id: "A7", name: "Cross-Market", role: "Compare MNQ, NQ, ES and MES" },
  { id: "A8", name: "Independent Validator", role: "Independently validate each candidate and finding" },
  { id: "A9", name: "Sentinel", role: "Compliance, anomalies, agent behavior" },
].map((a) => ({ ...a, trade_permission: false, read_only: true }));

const FEED_CLASSES = ["cme_realtime", "delayed", "proxy", "estimated", "missing"];
const FORBIDDEN_KEYS = /strategy|risk|permission|secret|password|api[_-]?key|token|broker|live[_-]?order/i;

function num(v) { return typeof v === "number" && Number.isFinite(v) ? v : null; }
function ts(v) { const t = v ? Date.parse(v) : NaN; return Number.isFinite(t) ? t : null; }
function feedClass(v) { return FEED_CLASSES.includes(v) ? v : "missing"; }

/** Strip anything that must never persist/sync: strategy, risk, permissions, secrets. */
function sanitizeForMemory(value) {
  if (Array.isArray(value)) return value.map(sanitizeForMemory);
  if (value && typeof value === "object") {
    const out = {};
    for (const [k, v] of Object.entries(value)) {
      if (!FORBIDDEN_KEYS.test(k)) out[k] = sanitizeForMemory(v);
    }
    return out;
  }
  return value;
}

/**
 * Roll up supplied A1-A9 reports. A report counts as validation evidence
 * only when signed; unsigned/missing/stale reports are named, not trusted.
 * A8 discrepancies and A9 violations surface explicitly.
 */
function coordinateAgents(reports, nowIso) {
  const byId = {};
  for (const r of reports || []) if (r && r.id) byId[r.id] = r;
  const now = ts(nowIso);
  const agents = AGENTS.map((a) => {
    const r = byId[a.id] || null;
    const ageMs = r && now !== null && ts(r.timestamp) !== null
      ? now - ts(r.timestamp) : null;
    return {
      ...a,
      status: r ? (r.status || "REPORTED") : "NO_REPORT",
      timestamp: r ? (r.timestamp || null) : null,
      signed: !!(r && r.signed),
      observation: r ? (r.observation || null) : null, // supplied only
      ageMs,
      usableAsValidation: !!(r && r.signed && r.timestamp),
    };
  });
  const missing = agents.filter((a) => a.status === "NO_REPORT").map((a) => a.id);
  const unsigned = agents.filter((a) => a.status !== "NO_REPORT" && !a.signed)
    .map((a) => a.id);
  const a8 = agents.find((a) => a.id === "A8");
  const a9 = agents.find((a) => a.id === "A9");
  return {
    agents, missing, unsigned,
    a8Discrepancy: /DISCREPANCY|UNVERIFIABLE/i.test(a8.status),
    a9Violation: /VIOLATION/i.test(a9.status),
    signedCount: agents.filter((a) => a.signed).length,
    // Oversight can only verify what signed, timestamped reports support.
    connectCanVerify: agents.every((a) => a.usableAsValidation),
    trade_permission: false,
  };
}

/**
 * Investigate one moment (e.g. a possibly missed entry) from supplied
 * journal events + agent reports + feed state. Pure: caller supplies all
 * evidence; anything absent is reported missing. Classification:
 * EXECUTED | MISSED_QUALIFIED_BLOCKED | CORRECTLY_SKIPPED |
 * LATE_OR_UNMATCHED | UNVERIFIABLE | NO_EVIDENCE
 */
function investigate(input) {
  const q = input || {};
  const instrument = q.instrument === "ES" ? "ES" : "MNQ";
  const at = ts(q.at);
  const windowMs = num(q.windowMs) || 15 * 60 * 1000;
  const events = (q.journalEvents || []).filter((e) => e && ts(e.timestamp) !== null
    && (at === null || Math.abs(ts(e.timestamp) - at) <= windowMs)
    && (!e.instrument || e.instrument === instrument))
    .sort((a, b) => ts(a.timestamp) - ts(b.timestamp));
  const executions = events.filter((e) => e.kind === "EXECUTION");
  const rejections = events.filter((e) => e.kind === "REJECTION");
  const qualifiedBlocked = rejections.filter((e) => e.qualified === true);
  const feed = feedClass(q.feed && q.feed.feedClass);
  const coordination = coordinateAgents(q.agentReports, q.at);
  const dailyPnl = num(q.dailyPnl);

  const missingEvidence = [];
  if (!q.at) missingEvidence.push("QUESTION_TIMESTAMP");
  if (events.length === 0) missingEvidence.push("JOURNAL_EVENTS_IN_WINDOW");
  if (feed === "missing") missingEvidence.push("FEED_STATE");
  if (coordination.missing.length) missingEvidence.push(
    `AGENT_REPORTS:${coordination.missing.join(",")}`);
  if (coordination.unsigned.length) missingEvidence.push(
    `SIGNED_REPORTS:${coordination.unsigned.join(",")}`);
  if (!q.connect || q.connect.paperEngineVerified !== true)
    missingEvidence.push("CONNECT_PAPER_ENGINE_VERIFICATION");
  if (!q.connect || q.connect.persistenceVerified !== true)
    missingEvidence.push("CONNECT_PERSISTENCE_VERIFICATION");

  let classification;
  if (executions.length > 0) classification = "EXECUTED";
  else if (qualifiedBlocked.length > 0) classification = "MISSED_QUALIFIED_BLOCKED";
  else if (rejections.length > 0) classification = "CORRECTLY_SKIPPED";
  else if (events.length > 0) classification = "LATE_OR_UNMATCHED";
  else classification = "NO_EVIDENCE";
  // A8 cannot independently validate without a signed, timestamped report;
  // discrepancy/unverifiable status also blocks a validated verdict.
  const a8 = coordination.agents.find((a) => a.id === "A8");
  const independentlyValidated = a8.usableAsValidation
    && !coordination.a8Discrepancy && classification !== "NO_EVIDENCE";
  if (!independentlyValidated && classification !== "NO_EVIDENCE")
    classification = classification; // keep finding, flag validation separately

  const steps = [
    { agent: "A1", action: "scope", detail: `${instrument} at ${q.at || "unspecified time"}` },
    { agent: "A2", action: "verify_feed",
      detail: feed === "cme_realtime" ? "CME real-time (as supplied)"
        : `${feed} feed — not real-time CME evidence`,
      timestamp: (q.feed && q.feed.timestamp) || null },
    { agent: "A5", action: "volume_candle",
      detail: (q.volumeCandle && q.volumeCandle.observation) || "no supplied observation",
      source: (q.volumeCandle && q.volumeCandle.source) || "missing" },
    { agent: "A7", action: "cross_market",
      detail: (q.crossMarket && q.crossMarket.observation) || "no supplied observation" },
    { agent: "A8", action: "independent_validation",
      detail: independentlyValidated ? "signed report supports finding"
        : "UNVERIFIABLE — signed A8 evidence unavailable or discrepancy open" },
    { agent: "A9", action: "compliance",
      detail: coordination.a9Violation || (dailyPnl !== null && dailyPnl <= LIMITS.dailyLossLimit)
        ? "VIOLATION / daily loss limit reached — no new paper entries"
        : "no violation in supplied evidence" },
    { agent: "CONNECT", action: "oversight",
      detail: coordination.connectCanVerify
        ? "all agent reports signed and timestamped"
        : "cannot fully verify — unsigned/missing reports named in missingEvidence" },
  ];

  return {
    instrument, at: q.at || null, classification,
    independentlyValidated,
    validationVerdict: independentlyValidated ? "VALIDATED" : "UNVERIFIABLE",
    executions: executions.map((e) => ({ timestamp: e.timestamp, side: e.side || null,
      price: num(e.price), journalRef: e.journalRef || null })),
    qualifiedBlocked: qualifiedBlocked.map((e) => ({ timestamp: e.timestamp,
      reason: e.reason || null, journalRef: e.journalRef || null })),
    rejectionReasons: rejections.map((e) => e.reason || "UNSPECIFIED"),
    feedClass: feed, feedIsRealTimeCme: feed === "cme_realtime",
    dailyPnl, limits: LIMITS, coordination, steps, missingEvidence,
    paperOnly: true, canPlaceOrders: false, trade_permission: false,
  };
}

const VERDICTS = {
  EXECUTED: ["A paper execution is in the journal for that window.",
    "Hay una ejecución paper en el diario para esa ventana."],
  MISSED_QUALIFIED_BLOCKED: ["A qualified setup was blocked — a genuine missed entry.",
    "Un setup calificado fue bloqueado — una entrada perdida real."],
  CORRECTLY_SKIPPED: ["No qualified setup: correctly skipped. Protect capital first.",
    "Sin setup calificado: omitido correctamente. Proteger capital primero."],
  LATE_OR_UNMATCHED: ["Journal activity exists but does not match a qualified entry.",
    "Hay actividad en el diario pero no coincide con una entrada calificada."],
  NO_EVIDENCE: ["No journal evidence in that window — I will not invent an answer.",
    "Sin evidencia del diario en esa ventana — no inventaré una respuesta."],
};

/** Enforcer answer: verdict -> evidence -> risk -> next verification. */
function enforcerAnswer(inv, lang) {
  const es = lang === "es";
  const [en, esText] = VERDICTS[inv.classification] || VERDICTS.NO_EVIDENCE;
  const lines = [es ? esText : en];
  if (inv.qualifiedBlocked.length) lines.push((es ? "Bloqueado: " : "Blocked: ")
    + inv.qualifiedBlocked.map((b) => `${b.timestamp} ${b.reason || ""}`.trim()).join("; "));
  if (inv.rejectionReasons.length && !inv.qualifiedBlocked.length)
    lines.push((es ? "Razones: " : "Reasons: ") + [...new Set(inv.rejectionReasons)].join(", "));
  lines.push(es
    ? `Feed: ${inv.feedClass} (no es CME en tiempo real salvo que se indique). Validación A8: ${inv.validationVerdict}.`
    : `Feed: ${inv.feedClass} (not real-time CME unless stated). A8 validation: ${inv.validationVerdict}.`);
  if (inv.missingEvidence.length) lines.push((es ? "Falta: " : "Missing: ")
    + inv.missingEvidence.join(", "));
  lines.push(es
    ? "Paper solamente: 1 contrato, riesgo ≤ $369, límite diario -$600. Siguiente verificación: reportes firmados A1-A9 y diario persistente."
    : "Paper only: 1 contract, risk ≤ $369, daily limit -$600. Next verification: signed A1-A9 reports and persistent journal.");
  return lines.join(" ");
}

/** Teacher lesson built from the SAME evidence — never new facts. */
function teacherLesson(inv, lang) {
  const es = lang === "es";
  const head = es ? "Lección de la evidencia" : "Lesson from the evidence";
  if (inv.classification === "NO_EVIDENCE") return `${head}: ${es
    ? "sin datos no hay lección de mercado; la lección es exigir evidencia con marca de tiempo antes de concluir."
    : "with no data there is no market lesson; the lesson is to demand timestamped evidence before concluding."}`;
  const body = {
    EXECUTED: es ? "compara la hora de la señal con la ejecución y el stop/target registrados."
      : "compare signal time against the recorded execution and its stop/target.",
    MISSED_QUALIFIED_BLOCKED: es ? "un setup calificado bloqueado enseña a revisar temporización y estado de automatización, no a perseguir el precio."
      : "a blocked qualified setup teaches timing and automation-state review, not chasing price.",
    CORRECTLY_SKIPPED: es ? "esperar sin confirmación 15m/5m/1m es disciplina, no una oportunidad perdida."
      : "waiting without 15m/5m/1m confirmation is discipline, not a missed opportunity.",
    LATE_OR_UNMATCHED: es ? "actividad sin setup calificado enseña a distinguir ruido de una señal Strategy B."
      : "activity without a qualified setup teaches separating noise from a Strategy B signal.",
  }[inv.classification];
  return `${head}: ${body} ${es ? "Feed" : "Feed"}: ${inv.feedClass}.`;
}

/** Persistent-memory record for one investigation (sanitized, supplied facts only). */
function createInvestigationMemory(inv, nowIso) {
  return sanitizeForMemory({
    id: `${inv.instrument}-${inv.at || nowIso || "unspecified"}`,
    recordedAt: nowIso || null, instrument: inv.instrument, at: inv.at,
    classification: inv.classification, validationVerdict: inv.validationVerdict,
    feedClass: inv.feedClass, rejectionReasons: inv.rejectionReasons,
    qualifiedBlockedCount: inv.qualifiedBlocked.length,
    executionCount: inv.executions.length,
    missingEvidence: inv.missingEvidence,
    signedAgentReports: inv.coordination.signedCount,
    outcome: null, // verified simulated journal evidence only
  });
}

function recordInvestigationOutcome(record, outcome) {
  if (!outcome || outcome.verifiedSimulated !== true || !outcome.journalRef)
    return { ...record, outcome: null, outcomeRejected: "UNVERIFIED_OUTCOME" };
  return { ...record, outcome: { pnl: num(outcome.pnl),
    exitReason: outcome.exitReason || null, journalRef: outcome.journalRef } };
}

/** Continuous paper-performance summary; rates only at n>=10. */
function summarizeInvestigations(records) {
  const byClass = {}; let verified = 0, wins = 0, pnl = 0;
  for (const r of records || []) {
    byClass[r.classification] = (byClass[r.classification] || 0) + 1;
    if (r.outcome) { verified += 1; pnl += r.outcome.pnl || 0;
      if ((r.outcome.pnl || 0) > 0) wins += 1; }
  }
  return { total: (records || []).length, byClassification: byClass,
    verifiedOutcomes: verified, verifiedPnl: pnl,
    winRate: verified >= 10 ? wins / verified : null,
    note: verified >= 10 ? "measured simulated outcomes"
      : "insufficient verified sample — no rate claimed" };
}

module.exports = { LIMITS, HIERARCHY, AGENTS, sanitizeForMemory,
  coordinateAgents, investigate, enforcerAnswer, teacherLesson,
  createInvestigationMemory, recordInvestigationOutcome, summarizeInvestigations };
