/**
 * THE ENFORCER paper/training command parser (founder Dec 19, 2026).
 *
 * Future vision: when the trader tells THE ENFORCER to press buy/sell,
 * it prepares the command, runs visible risk checks, and waits for an
 * explicit confirmation. TODAY that confirmation can only submit to
 * the isolated student-training ledger (/api/training/order): 1 MNQ,
 * simulated/paper, server price, no broker routing, no Apex, no
 * operator arm/flatten/kill, no live-money authority.
 *
 * This module is pure logic (CommonJS for node --test, same convention
 * as traderIntelligenceCopy.js). It never executes anything itself.
 */

const TRAINING_QTY = 1;
const TICK_USD = 0.5; // MNQ: 0.25 pt tick x $2/pt
const MAX_RISK_USD = 369;
const MAX_DAILY_LOSS_USD = 600;
const MAX_SL_TICKS = Math.floor(MAX_RISK_USD / TICK_USD); // 738
const DEFAULT_SL_TICKS = 40;
const DEFAULT_TP_TICKS = 120;
const MAX_TP_TICKS = 6000;

function numAfter(text, patterns) {
  for (const re of patterns) {
    const m = text.match(re);
    if (m) return parseInt(m[1], 10);
  }
  return null;
}

/**
 * Parse a typed/spoken command. Returns null for ordinary questions
 * (including "should I buy?" — advice-seeking is a question, not a
 * command), or { action, qty, slTicks, tpTicks, raw, warnings }.
 * Qty is always forced to the training 1 MNQ; a larger spoken qty is
 * reported as a warning and never honored.
 */
function parseEnforcerCommand(input) {
  const raw = String(input || "").trim();
  const q = raw.toLowerCase();
  if (!q) return null;
  if (/^(should|would|could|can|what|why|how|when|is|are|do|does|deber[ií]a|puedo|qu[eé]|por qu[eé]|c[oó]mo|cu[aá]ndo)\b/.test(q)) {
    return null;
  }
  let action = null;
  if (/\b(close|exit|flatten my training|close (the |my )?(training )?position|cierra|cerrar|salir de la posici[oó]n)\b/.test(q) &&
      !/\b(buy|sell|compra|vende)\b/.test(q)) {
    action = "CLOSE";
  } else if (/\b(buy|long|compra|comprar|largo)\b/.test(q)) {
    action = "BUY";
  } else if (/\b(sell|short|vende|vender|corto)\b/.test(q)) {
    action = "SELL";
  }
  if (!action) return null;
  // Require command intent: an imperative verb near MNQ/trade/order/
  // position, or a bare "buy"/"sell" style instruction. This keeps
  // discussion ("buyers are strong") out of the command path.
  const imperative =
    /\b(buy|sell|close|compra|comprar|vende|vender|cierra|cerrar)\b[^.?!]{0,60}\b(mnq|contract|contrato|trade|operaci[oó]n|order|orden|position|posici[oó]n|paper|training|entrenamiento|now|ahora|market|mercado)\b/.test(q) ||
    /^(enforcer[, ]+)?(please\s+)?(buy|sell|close|compra|vende|cierra)\b/.test(q) ||
    /\b(go|enter|open|abre|abrir|entra|entrar)\s+(long|short|largo|corto)\b/.test(q) ||
    /\b(press|hit|tap|pulsa|presiona)\s+(buy|sell|compra|vende)\b/.test(q);
  if (!imperative) return null;

  const warnings = [];
  const spokenQty = numAfter(q, [
    /\b(?:buy|sell|compra|vende)\s+(\d+)\b/,
    /\b(\d+)\s*(?:mnq|contracts?|contratos?)\b/,
  ]);
  if (spokenQty && spokenQty !== TRAINING_QTY) {
    warnings.push("qty_forced_1");
  }
  const slTicks =
    numAfter(q, [
      /\b(?:stop|sl|stop loss|p[eé]rdida)\D{0,16}?(\d+)\s*(?:ticks?|tics?)?\b/,
    ]) || DEFAULT_SL_TICKS;
  const tpTicks =
    numAfter(q, [
      /\b(?:target|tp|take profit|objetivo|meta)\D{0,16}?(\d+)\s*(?:ticks?|tics?)?\b/,
    ]) || DEFAULT_TP_TICKS;
  return {
    action,
    qty: TRAINING_QTY,
    slTicks: action === "CLOSE" ? null : slTicks,
    tpTicks: action === "CLOSE" ? null : tpTicks,
    raw,
    warnings,
    mode: "STUDENT_TRAINING",
    paperOnly: true,
    brokerRouted: false,
  };
}

/** Explicit confirmation phrases (typed or spoken) for a prepared card. */
function parseConfirmation(input) {
  const q = String(input || "").trim().toLowerCase().replace(/[.!¡!¿?]+$/g, "");
  if (/^(confirm|confirm paper|confirm training|confirm buy|confirm sell|confirm close|yes confirm|confirmo|confirmar|confirmo paper|confirmo entrenamiento|s[ií] confirmo)$/.test(q)) {
    return "confirm";
  }
  if (/^(cancel|cancel it|never mind|nevermind|stop|no|abort|cancela|cancelar|olv[ií]dalo|detener)$/.test(q)) {
    return "cancel";
  }
  return null;
}

/**
 * Visible pre-confirmation risk checks. account = /training/me payload
 * (may be null when unavailable — then confirmation is blocked, never
 * assumed safe). Returns { ok, checks: [{id, ok, detail}], plannedRiskUsd }.
 */
function evaluateCommandRisk(command, account, lang) {
  const es = lang === "es";
  const checks = [];
  const add = (id, ok, en, esText) =>
    checks.push({ id, ok: !!ok, detail: es ? esText : en });
  if (!command) return { ok: false, checks, plannedRiskUsd: null };

  add("paper_only", true,
    "Paper/training only — simulated ledger, no broker, no Apex, no live money.",
    "Solo paper/entrenamiento — libro simulado, sin bróker, sin Apex, sin dinero real.");
  add("qty_1", command.qty === TRAINING_QTY,
    "Quantity locked to 1 MNQ.",
    "Cantidad bloqueada en 1 MNQ.");
  if (command.warnings && command.warnings.includes("qty_forced_1")) {
    add("qty_warning", false,
      "You asked for more than 1 — training never honors that; confirm only as 1 MNQ or cancel.",
      "Pediste más de 1 — el entrenamiento nunca lo acepta; confirma solo como 1 MNQ o cancela.");
  }

  let plannedRiskUsd = null;
  if (command.action !== "CLOSE") {
    plannedRiskUsd = Math.round(command.slTicks * TICK_USD * 100) / 100;
    add("stop_cap", command.slTicks > 0 && command.slTicks <= MAX_SL_TICKS,
      `Planned risk $${plannedRiskUsd} (stop ${command.slTicks} ticks) within the $369 cap; stop never widened.`,
      `Riesgo planificado $${plannedRiskUsd} (stop ${command.slTicks} ticks) dentro del límite de $369; el stop nunca se amplía.`);
    add("target_range", command.tpTicks > 0 && command.tpTicks <= MAX_TP_TICKS,
      `Target ${command.tpTicks} ticks set before entry.`,
      `Objetivo de ${command.tpTicks} ticks definido antes de entrar.`);
  }

  if (!account) {
    add("account", false,
      "Training account status unavailable — confirmation blocked until it loads. Nothing was sent.",
      "Estado de la cuenta de entrenamiento no disponible — confirmación bloqueada hasta que cargue. No se envió nada.");
  } else {
    const pos = account.position || {};
    const daily = Number(account.daily_pnl || 0);
    add("server_price", Number(account.mark_price) > 0,
      `Server mark price available (${account.mark_price}); fills never use a client price.`,
      `Precio del servidor disponible (${account.mark_price}); las ejecuciones nunca usan un precio del cliente.`);
    if (command.action === "CLOSE") {
      add("position_open", !!pos.side,
        pos.side ? `Open training position: ${pos.side} ${pos.qty || 1} MNQ.` : "No open training position to close.",
        pos.side ? `Posición de entrenamiento abierta: ${pos.side} ${pos.qty || 1} MNQ.` : "No hay posición de entrenamiento abierta para cerrar.");
    } else {
      add("flat", !pos.side,
        pos.side ? `Training position already open (${pos.side}) — close it before a new entry; no stacking.` : "Training account is flat — no stacking.",
        pos.side ? `Ya hay una posición de entrenamiento abierta (${pos.side}) — ciérrala antes de una nueva entrada; sin apilar.` : "La cuenta de entrenamiento está plana — sin apilar.");
      add("daily_loss", daily > -MAX_DAILY_LOSS_USD && !account.locked_out,
        `Session P&L $${daily} — inside the $600 daily max loss.`,
        `P&L de la sesión $${daily} — dentro de la pérdida diaria máxima de $600.`);
    }
  }
  // qty_warning is advisory-blocking: user must cancel/re-issue as 1,
  // so a forced-qty card can never be confirmed by reflex.
  return { ok: checks.every((c) => c.ok), checks, plannedRiskUsd };
}

module.exports = {
  TRAINING_QTY,
  TICK_USD,
  MAX_RISK_USD,
  MAX_DAILY_LOSS_USD,
  MAX_SL_TICKS,
  DEFAULT_SL_TICKS,
  DEFAULT_TP_TICKS,
  parseEnforcerCommand,
  parseConfirmation,
  evaluateCommandRisk,
};
