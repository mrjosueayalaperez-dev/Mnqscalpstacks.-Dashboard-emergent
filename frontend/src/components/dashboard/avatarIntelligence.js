/**
 * Avatar intelligence layer (founder directive Dec 24, 2026).
 * Shared Teacher/Enforcer evidence packet + direct-first answer
 * composer over EXISTING gateway/agent-context/journal surfaces.
 * Read-only: canPlaceOrders=false, no strategy/risk change, no
 * autonomous learning — proposals only, founder-validated.
 * Never fabricates: missing/stale/contradictory stays labeled.
 * CommonJS for node --test.
 */

function label(value, lang) {
  const es = lang === "es";
  if (value === null || value === undefined || value === "") return es ? "NO DISPONIBLE" : "UNAVAILABLE";
  return String(value);
}

/** Normalize supplied context into an evidence packet. */
function evidencePacket(ctx) {
  const c = ctx || {};
  return {
    feed: c.feed || { status: "UNAVAILABLE", live: false },
    agents: Array.isArray(c.agents) ? c.agents : [],
    position: c.position || null,
    pnl: c.pnl || null, // {day, overnight, calendar, bridge} from accuracy logic
    journal: Array.isArray(c.journal) ? c.journal : [],
    structure: c.structure || null,
    generatedAt: c.generatedAt || null,
    canPlaceOrders: false,
    tradePermission: false,
  };
}

function freshness(packet, nowMs, maxAgeMs) {
  if (!packet.generatedAt) return "UNAVAILABLE";
  const age = (nowMs || Date.now()) - Date.parse(packet.generatedAt);
  if (!Number.isFinite(age)) return "UNAVAILABLE";
  return age <= (maxAgeMs || 180000) ? "FRESH" : "STALE";
}

function disagreements(packet) {
  const byStatus = {};
  for (const a of packet.agents) {
    if (!a || !a.agent_id) continue;
    (byStatus[a.status || "UNKNOWN"] = byStatus[a.status || "UNKNOWN"] || []).push(a.agent_id);
  }
  const attention = packet.agents
    .filter((a) => a && !["OK", "READY", "COMPLIANT"].includes(a.status))
    .map((a) => `${a.agent_id}=${a.status || "UNKNOWN"}`);
  return { byStatus, attention };
}

/** Dashboard-vs-journal conflict check: never silently pick one. */
function conflicts(packet) {
  const out = [];
  const exits = packet.journal.filter((j) => j && j.type === "EXIT");
  if (packet.pnl && Number.isFinite(packet.pnl.calendar) && exits.length) {
    const sum = Math.round(exits.reduce((s, j) => s + (Number(j.pnl) || 0), 0) * 100) / 100;
    if (Math.abs(sum - packet.pnl.calendar) > 0.01) {
      out.push(`CONTRADICTORY: journal exits sum ${sum} vs calendar counter ${packet.pnl.calendar}`);
    }
  }
  if (packet.position && packet.position.qty && packet.feed && packet.feed.live === false) {
    out.push("DELAYED: position shown on delayed tape, not live CME");
  }
  return out;
}

/**
 * Direct-first answer for acceptance-style questions from the
 * packet only. Unknown topic -> honest unavailable + offer.
 */
function answerFromEvidence(question, packet, lang, nowMs) {
  const es = lang === "es";
  const q = String(question || "").toLowerCase();
  const fresh = freshness(packet, nowMs);
  const src = es
    ? `Evidencia: ${fresh}, generado ${label(packet.generatedAt, lang)}, solo lectura.`
    : `Evidence: ${fresh}, generated ${label(packet.generatedAt, lang)}, read-only.`;
  const done = (body) => `${body} ${src}`;
  if (/p&l|pnl|profit|ganancia|perdida|pérdida/.test(q)) {
    if (!packet.pnl) return done(es ? "P&L NO DISPONIBLE en este ciclo; no invento cifras." : "P&L UNAVAILABLE this cycle; I invent no numbers.");
    const p = packet.pnl;
    return done(es
      ? `Día ${label(p.day, lang)}, overnight ${label(p.overnight, lang)}, calendario ${label(p.calendar, lang)}; contador puente ${label(p.bridge, lang)} etiquetado aparte, no es ganancia de sesión.`
      : `Day ${label(p.day, lang)}, overnight ${label(p.overnight, lang)}, calendar ${label(p.calendar, lang)}; bridge counter ${label(p.bridge, lang)} labeled separately, not session profit.`);
  }
  if (/agent|agente|attention|atención|atencion/.test(q)) {
    const d = disagreements(packet);
    if (!packet.agents.length) return done(es ? "Agentes NO DISPONIBLES en este ciclo." : "Agents UNAVAILABLE this cycle.");
    return done(d.attention.length
      ? (es ? `Necesitan atención: ${d.attention.join(", ")}.` : `Needing attention: ${d.attention.join(", ")}.`)
      : (es ? "Ningún agente necesita atención en este ciclo." : "No agent needs attention this cycle."));
  }
  if (/position|posición|posicion|entry|stop|target|tp1|tp2/.test(q)) {
    const pos = packet.position;
    if (!pos || !pos.qty) return done(es ? "Sin posición paper abierta según la evidencia." : "No open paper position per the evidence.");
    return done(es
      ? `Posición paper ${pos.qty} MNQ, entrada ${label(pos.entry, lang)}, stop ${label(pos.stop, lang)}, TP1 ${label(pos.tp1, lang)}, TP2 ${pos.tp2 == null ? "no registrado (analítico)" : pos.tp2}.`
      : `Paper position ${pos.qty} MNQ, entry ${label(pos.entry, lang)}, stop ${label(pos.stop, lang)}, TP1 ${label(pos.tp1, lang)}, TP2 ${pos.tp2 == null ? "not recorded (analytical)" : pos.tp2}.`);
  }
  if (/why|por qué|por que|reject|rechaz|missed|perd/.test(q)) {
    const rej = packet.journal.filter((j) => j && j.type === "REJECTION").slice(-1)[0];
    if (!rej) return done(es ? "Sin rechazo registrado en la evidencia; no invento una razón." : "No rejection in the evidence; I invent no reason.");
    return done(es
      ? `Último rechazo registrado: ${label(rej.reason, lang)} a las ${label(rej.time, lang)}.`
      : `Last recorded rejection: ${label(rej.reason, lang)} at ${label(rej.time, lang)}.`);
  }
  if (/buy|sell|compr|vend|execute|ejecut/.test(q)) {
    return done(es
      ? "No puedo ejecutar: solo lectura, paper, sin bróker. Puedo preparar una tarjeta paper para tu confirmación."
      : "I cannot execute: read-only, paper, no broker. I can prepare a paper card for your confirmation.");
  }
  const c = conflicts(packet);
  if (c.length) return done(c.join("; ") + ".");
  return done(es
    ? "No tengo evidencia verificada para eso en este ciclo; pregúntame por P&L, agentes, posición o rechazos."
    : "I have no verified evidence for that this cycle; ask me about P&L, agents, position, or rejections.");
}

/** Controlled learning: proposal only, never auto-applied. */
function learningProposal(observation) {
  return {
    proposal: String(observation || ""),
    autoApply: false,
    requires: ["verified_evidence", "independent_validation", "founder_approval"],
    canModifyStrategy: false,
    canModifyRisk: false,
  };
}

/** Follow-up memory: keep last N turns, role-scoped, no secrets. */
function rememberTurn(history, turn, max) {
  const list = Array.isArray(history) ? history.slice() : [];
  if (turn && turn.q) list.push({ q: String(turn.q).slice(0, 500), a: String(turn.a || "").slice(0, 1000), who: turn.who || "enforcer" });
  return list.slice(-(max || 6));
}

module.exports = { evidencePacket, freshness, disagreements, conflicts, answerFromEvidence, learningProposal, rememberTurn };
