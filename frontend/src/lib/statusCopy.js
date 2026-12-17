/**
 * EN/ES status copy for the dashboard's truth surfaces (Dec 17, 2026).
 *
 * Parity rule: every key exists in BOTH languages with the same
 * meaning — a status that is honest in English must be equally
 * honest in Spanish. Paper/delayed/supporting labels are never
 * softened in either language.
 *
 * CommonJS so node tests load it exactly as the app bundles it
 * (house pattern of freeBannerCopy.js / domLadder.js).
 */

const STATUS_COPY = {
  en: {
    paperOnly: "PAPER ONLY — no live orders",
    delayed: "DELAYED data",
    supportingOnly: "Supporting context only — never trade permission",
    connected: "CONNECTED",
    disconnected: "DISCONNECTED",
    balance: "BALANCE",
    dailyPnl: "DAILY PNL (paper)",
    session: "SESSION",
    flatten: "FLATTEN",
    flattenShort: "FLAT",
    operatorCockpit: "OPERATOR COCKPIT",
    agentContextTitle: "Agent context — A2/A4/A5/A7/A8/A9",
    agentContextSub:
      "Read-only evidence for verifying setups while testing. " +
      "No agent here can arm, approve or place a trade.",
    loading: "Loading agent context…",
    unavailable: "Agent context unavailable — nothing is being hidden; the route did not answer.",
    records: "records",
    barsSupplied: "bars supplied",
    riskLine: "Strategy B paper: 1 MNQ · $369 max planned risk/trade · $300 daily max loss. Education only — futures trading involves substantial risk of loss.",
  },
  es: {
    paperOnly: "SOLO PAPER — sin órdenes reales",
    delayed: "Datos RETRASADOS",
    supportingOnly: "Solo contexto de apoyo — nunca permiso para operar",
    connected: "CONECTADO",
    disconnected: "DESCONECTADO",
    balance: "BALANCE",
    dailyPnl: "PNL DIARIO (paper)",
    session: "SESIÓN",
    flatten: "CERRAR TODO",
    flattenShort: "CERRAR",
    operatorCockpit: "CABINA DEL OPERADOR",
    agentContextTitle: "Contexto de agentes — A2/A4/A5/A7/A8/A9",
    agentContextSub:
      "Evidencia de solo lectura para verificar configuraciones " +
      "durante las pruebas. Ningún agente aquí puede armar, aprobar " +
      "ni ejecutar una operación.",
    loading: "Cargando contexto de agentes…",
    unavailable: "Contexto de agentes no disponible — no se oculta nada; la ruta no respondió.",
    records: "registros",
    barsSupplied: "velas suministradas",
    riskLine: "Estrategia B paper: 1 MNQ · $369 riesgo máximo planificado/operación · $300 pérdida diaria máxima. Solo educación — operar futuros implica un riesgo sustancial de pérdida.",
  },
};

/** Keys present in one language but missing in the other (must be []). */
function parityGaps() {
  const en = Object.keys(STATUS_COPY.en);
  const es = Object.keys(STATUS_COPY.es);
  return en.filter((k) => !es.includes(k))
    .concat(es.filter((k) => !en.includes(k)));
}

module.exports = { STATUS_COPY, parityGaps };
