/**
 * Strategy B Intelligence V5 — Dual-Market Opportunity Engine (Dec 23, 2026).
 * Pure logic, paper only. MNQ + ES evaluated independently; at most ONE
 * paper position across both markets. Agents A1-A9 stay read-only
 * (trade_permission=false). Estimated/proxy/delayed data is labeled and can
 * never be upgraded to real CME evidence. Confidence percentages from the
 * signal engine are NOT treated as calibrated probabilities: comparison uses
 * a transparent evidence score, and the Memory Engine measures verified
 * simulated outcomes by evidence combination (with sample size) instead.
 * ES paper selection requires instrument-specific ES risk approval
 * (founder prerequisite); without it ES is monitor/teach only.
 * Nothing here can place an order.
 */
"use strict";

const AGENTS_V5 = [
  { id: "A1", name: "Director", role: "Compare MNQ and ES opportunities" },
  { id: "A2", name: "Market Data", role: "Independently verify both futures feeds" },
  { id: "A3", name: "DOM", role: "Liquidity/absorption only when genuine depth is available" },
  { id: "A4", name: "Footprint", role: "Delta divergence/exhaustion only with real bid/ask data" },
  { id: "A5", name: "Volume & Candle", role: "Breakouts, rejection, candle confirmations" },
  { id: "A6", name: "Gamma", role: "Instrument-relevant market context" },
  { id: "A7", name: "Cross-Market", role: "Compare MNQ, NQ, ES and MES" },
  { id: "A8", name: "Validator", role: "Independently validate each candidate setup" },
  { id: "A9", name: "Sentinel", role: "Compliance, anomalies, agent behavior" },
].map((a) => ({ ...a, trade_permission: false, read_only: true }));

const LIMITS = { maxPaperPositions: 1, contracts: 1, perTradeRiskCap: 369, dailyLossLimit: -600 };

function num(v) { return typeof v === "number" && Number.isFinite(v) ? v : null; }

/** Normalize one market candidate; missing/invalid data stays explicit. */
function evaluateMarket(raw) {
  const c = raw || {};
  const instrument = c.instrument === "ES" ? "ES" : "MNQ";
  const feedClass = ["cme_realtime", "delayed", "proxy", "estimated", "missing"].includes(c.feedClass)
    ? c.feedClass : "missing";
  const reasons = [];
  if (!c || feedClass === "missing" || num(c.price) === null) reasons.push("AWAITING_DATA");
  if (c.stale) reasons.push("STALE_DATA");
  if (c.dataValid === false) reasons.push("INVALID_DATA");
  const entry = num(c.entry), stop = num(c.stop);
  const plannedRisk = num(c.plannedRisk);
  if (c.qualified) {
    if (entry === null || stop === null) reasons.push("MISSING_ENTRY_STOP");
    if (plannedRisk === null || plannedRisk > LIMITS.perTradeRiskCap) reasons.push("RISK_CAP_EXCEEDED");
    if (c.volumeSource === "estimated" && c.volumeConfirmed) reasons.push("VOLUME_ESTIMATED_ONLY");
    if (feedClass === "proxy") reasons.push("PROXY_FEED_NOT_CME");
  }
  const blocked = reasons.length > 0;
  // Transparent evidence score (NOT a probability): boundary tier, MTF
  // agreement, real volume confirmation, validator pass. Estimated volume
  // scores 0. Raw engine confidence is carried for display only.
  let score = 0;
  if (c.tier === "OUTER") score += 3; else if (c.tier === "INNER") score += 2;
  if (c.mtfAgree) score += 3;
  if (c.volumeConfirmed && c.volumeSource === "real") score += 2;
  if (c.validatorPass) score += 2;
  if (c.falseBreakoutRisk) score -= 3;
  return {
    instrument, feedClass, price: num(c.price), timestamp: c.timestamp || null,
    bias: c.bias || null, tier: c.tier || null,
    inner: c.inner || null, outer: c.outer || null,
    volumeConfirmed: !!c.volumeConfirmed, volumeSource: c.volumeSource || "missing",
    entry, stop, tp1: num(c.tp1), tp2: num(c.tp2),
    direction: c.direction || null, plannedRisk,
    qualified: !!c.qualified && !blocked,
    status: blocked ? (reasons.includes("AWAITING_DATA") ? "AWAITING_DATA" : "BLOCKED")
      : c.qualified ? "QUALIFIED" : "WAIT",
    reasons, evidenceScore: score,
    engineConfidenceDisplayOnly: num(c.engineConfidence),
    confidenceIsCalibratedProbability: false,
  };
}

/**
 * Decision table (founder brief):
 * qualified/waiting -> evaluate qualified; both qualified -> compare;
 * both waiting -> no trade; position open -> monitor only;
 * invalid data -> block execution. Daily loss limit blocks new paper.
 */
function selectOpportunity(input) {
  const { mnq, es, openPosition = null, dailyPnl = 0, esRiskApproved = false } = input || {};
  const M = evaluateMarket({ ...(mnq || {}), instrument: "MNQ" });
  const E = evaluateMarket({ ...(es || {}), instrument: "ES" });
  const base = { mnq: M, es: E, agents: AGENTS_V5, limits: LIMITS, paperOnly: true,
    selected: null, action: "NO_TRADE", reasons: [] };
  if (openPosition) return { ...base, action: "MONITOR_ONLY",
    reasons: ["POSITION_ALREADY_OPEN_ONE_MAX"] };
  if (num(dailyPnl) !== null && dailyPnl <= LIMITS.dailyLossLimit)
    return { ...base, action: "BLOCKED", reasons: ["DAILY_LOSS_LIMIT"] };
  const esSelectable = E.qualified && esRiskApproved;
  if (E.qualified && !esRiskApproved) base.reasons.push("ES_RISK_APPROVAL_REQUIRED");
  if (M.qualified && esSelectable) {
    const winner = M.evidenceScore >= E.evidenceScore ? M : E; // tie -> MNQ (approved lane)
    return { ...base, action: "EVALUATE", selected: winner.instrument,
      reasons: [...base.reasons, "BOTH_QUALIFIED_COMPARED_EVIDENCE_SCORE"] };
  }
  if (M.qualified) return { ...base, action: "EVALUATE", selected: "MNQ" };
  if (esSelectable) return { ...base, action: "EVALUATE", selected: "ES" };
  if (M.status === "BLOCKED" || E.status === "BLOCKED")
    return { ...base, action: "BLOCKED", reasons: [...base.reasons, "INVALID_OR_BLOCKED_DATA"] };
  return base; // both waiting / awaiting data -> NO_TRADE
}

/** Intelligence Memory: remember every setup + verified simulated outcome. */
function createMemoryRecord(candidate, decision, nowIso) {
  const m = evaluateMarket(candidate);
  return {
    id: `${m.instrument}-${nowIso || "unspecified"}`,
    recordedAt: nowIso || null, instrument: m.instrument, direction: m.direction,
    tier: m.tier, feedClass: m.feedClass, volumeSource: m.volumeSource,
    evidenceScore: m.evidenceScore, qualified: m.qualified,
    rejectionReasons: m.reasons, selected: decision ? decision.selected : null,
    entry: m.entry, stop: m.stop, tp1: m.tp1, tp2: m.tp2,
    agentObservations: (candidate && candidate.agentObservations) || null, // never invented
    outcome: null, // filled only from verified simulated journal evidence
  };
}

function recordOutcome(record, outcome) {
  if (!outcome || outcome.verifiedSimulated !== true)
    return { ...record, outcome: null, outcomeRejected: "UNVERIFIED_OUTCOME" };
  return { ...record, outcome: { result: outcome.result || null,
    pnl: num(outcome.pnl), exitReason: outcome.exitReason || null,
    journalRef: outcome.journalRef || null } };
}

/** Measure evidence combinations; rate shown only with sample size, min 10. */
function summarizeMemory(records) {
  const groups = {};
  for (const r of records || []) {
    if (!r.outcome) continue;
    const key = `${r.instrument}|${r.tier || "?"}|vol:${r.volumeSource}|score:${r.evidenceScore}`;
    const g = groups[key] || (groups[key] = { key, n: 0, wins: 0, pnl: 0 });
    g.n += 1; if ((r.outcome.pnl || 0) > 0) g.wins += 1; g.pnl += r.outcome.pnl || 0;
  }
  return Object.values(groups).map((g) => ({ ...g,
    winRate: g.n >= 10 ? g.wins / g.n : null,
    note: g.n >= 10 ? "measured simulated outcomes" : "insufficient sample — no rate claimed" }));
}

function explainDecision(decision, lang) {
  const es = lang === "es";
  if (!decision) return es ? "Sin datos — ESPERAR." : "No data — WAIT.";
  const lines = {
    MONITOR_ONLY: es ? "Posición paper abierta: solo monitorear (máx. una entre MNQ y ES)."
      : "Paper position open: monitor only (one max across MNQ and ES).",
    BLOCKED: es ? "Ejecución bloqueada: datos inválidos o límite diario."
      : "Execution blocked: invalid data or daily limit.",
    NO_TRADE: es ? "Ningún setup calificado: no operar. Proteger capital primero."
      : "No qualified setup: no trade. Protect capital first.",
    EVALUATE: es ? `Evaluar ${decision.selected} (paper, 1 contrato, riesgo ≤ $369).`
      : `Evaluate ${decision.selected} (paper, 1 contract, risk ≤ $369).`,
  };
  return lines[decision.action] || lines.NO_TRADE;
}

module.exports = { AGENTS_V5, LIMITS, evaluateMarket, selectOpportunity,
  createMemoryRecord, recordOutcome, summarizeMemory, explainDecision };
