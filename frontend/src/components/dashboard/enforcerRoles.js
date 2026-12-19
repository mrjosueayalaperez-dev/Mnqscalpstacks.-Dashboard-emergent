/**
 * THE ENFORCER three-in-one role router (founder Dec 19, 2026).
 *
 * Three different agents/roles under one distinct Enforcer avatar:
 *   1. teach   — school/deep lesson applied to dashboard + paper trades.
 *                The TEACHER avatar in M&Q University stays separate.
 *   2. watch   — dashboard/market watch + research-grade answers from
 *                structured agent/gamma/journal/operator evidence.
 *   3. command — search / buy / sell command desk. Search returns
 *                research evidence; buy/sell only PREPARES a paper/
 *                training card for explicit confirmation (see
 *                enforcerCommand.js). No live broker/Apex authority.
 *
 * Pure logic, CommonJS for node --test. Routing never executes.
 */

const ENFORCER_ROLES = ["teach", "watch", "command"];

const ROLE_DEFAULT_MODE = {
  teach: "teach",
  watch: "summary",
  command: "command",
};

function normalizeEnforcerRole(value) {
  const role = String(value || "").trim().toLowerCase();
  return ENFORCER_ROLES.includes(role) ? role : "watch";
}

/**
 * Classify typed/spoken input into an Enforcer role.
 * Returns { role, kind, mode } or null to keep the current role.
 * kind: role_switch | search | command | teach | watch
 */
function classifyEnforcerRole(input) {
  const q = String(input || "").trim().toLowerCase();
  if (!q) return null;

  // Explicit role switches (voice dashboard control).
  if (/^(teach|teacher mode|school|school mode|lesson mode|enseña|escuela|modo escuela|modo enseñanza|modo ensenanza)$/.test(q) ||
      /\b(switch to|open|go to|modo|cambia a|abre)\s+(teach|school|escuela|enseñanza|ensenanza)\b/.test(q)) {
    return { role: "teach", kind: "role_switch", mode: "teach" };
  }
  if (/^(watch|watch mode|dashboard watch|market watch|vigila|modo vigilancia|vigilancia)$/.test(q) ||
      /\b(switch to|open|go to|modo|cambia a|abre)\s+(watch|vigilancia)\b/.test(q)) {
    return { role: "watch", kind: "role_switch", mode: "summary" };
  }
  if (/^(command|command mode|execution|execution mode|comando|modo comando|ejecución|ejecucion)$/.test(q) ||
      /\b(switch to|open|go to|modo|cambia a|abre)\s+(command|comando|execution|ejecución|ejecucion)\b/.test(q)) {
    return { role: "command", kind: "role_switch", mode: "command" };
  }

  // Search desk: research evidence, never an order.
  if (/^(search|find|look for|investigate|busca|buscar|encuentra|investiga)\b/.test(q) ||
      /\b(search|find|busca|buscar)\b[^.?!]{0,40}\b(setup|trade|mnq|market|mercado|configuración|configuracion|operación|operacion)\b/.test(q)) {
    return { role: "command", kind: "search", mode: "research" };
  }

  // Imperative buy/sell/close belongs to Command (parser + risk card
  // in enforcerCommand.js decide whether it is a real command).
  if (/^(enforcer[, ]+|ejecutor[, ]+)?(please\s+|por favor\s+)?(buy|sell|close|compra|comprar|vende|vender|cierra|cerrar|press|pulsa|presiona)\b/.test(q) ||
      /\b(go|enter|open|abre|abrir|entra|entrar)\s+(long|short|largo|corto)\b/.test(q)) {
    return { role: "command", kind: "command", mode: "command" };
  }

  // Teaching / school questions.
  if (/\b(teach|lesson|learn|explain|why|mistake|review (my|the|last)|enséñame|ensenamé|enseña|lección|leccion|aprend|explica|por qué|por que|error|revisa)\b/.test(q)) {
    return { role: "teach", kind: "teach", mode: "teach" };
  }

  // Dashboard / market watch.
  if (/\b(happening|dashboard|market|agents?|gamma|journal|position|risk|feed|dom|oversight|summary|research|tour|pasando|panel|mercado|agentes?|diario|posición|posicion|riesgo|resumen|investigación|investigacion|recorrido)\b/.test(q)) {
    return { role: "watch", kind: "watch", mode: "moment" };
  }
  return null;
}

module.exports = {
  ENFORCER_ROLES,
  ROLE_DEFAULT_MODE,
  normalizeEnforcerRole,
  classifyEnforcerRole,
};
