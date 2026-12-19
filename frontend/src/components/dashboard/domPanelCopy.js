/**
 * DOM side-panel copy + position-marker logic — pure, no React, no IO.
 *
 * HONESTY CONTRACT (same as domLadder.js): the feed is delayed 1m OHLCV
 * with NO bid/ask and NO resting-order depth. The panel is an ESTIMATED
 * tape ladder, never true depth / Level 2, supporting-only, and it
 * grants no trade permission. Copy in both languages must say so.
 *
 * CommonJS so it is unit-testable with plain `node --test`
 * (frontend/tests/domPanel.test.js), mirroring domLadder.js.
 */

const DOM_PANEL_COPY = {
  en: {
    title: "DOM · ESTIMATED TAPE — NOT TRUE DEPTH",
    supporting:
      "Supporting context only — no trade permission. Traded volume at price from the delayed tape; buy/sell split estimated. No resting order book or Level 2 depth in this feed.",
    flat: "No open paper position — entry / TP / SL markers appear here when a position is open.",
    loading: "Loading delayed candles…",
    entry: "ENTRY",
    takeProfit: "TP",
    stopLoss: "SL",
    expand: "Expand DOM panel",
    collapse: "Collapse DOM panel",
  },
  es: {
    title: "DOM · CINTA ESTIMADA — NO PROFUNDIDAD REAL",
    supporting:
      "Solo contexto de apoyo — sin permiso para operar. Volumen negociado por precio de la cinta retrasada; compra/venta estimada. Sin libro de órdenes ni profundidad Nivel 2 en esta fuente.",
    flat: "Sin posición paper abierta — los marcadores de entrada / TP / SL aparecen aquí cuando hay una posición abierta.",
    loading: "Cargando velas retrasadas…",
    entry: "ENTRADA",
    takeProfit: "TP",
    stopLoss: "SL",
    expand: "Expandir panel DOM",
    collapse: "Contraer panel DOM",
  },
};

/**
 * Entry / TP / SL marker chips from the paper-bridge position
 * (GET /api/paper-bridge/status -> paper.position). Flat or missing
 * position -> no markers, honestly. A marker is only emitted when its
 * price is a real positive number — never invented.
 */
function positionMarkers(position) {
  if (!position || !position.side || !position.qty) return [];
  const markers = [];
  const push = (key, price) => {
    if (typeof price === "number" && price > 0) markers.push({ key, price });
  };
  push("entry", position.avg_entry);
  push("takeProfit", position.tp_price);
  push("stopLoss", position.sl_price);
  return markers;
}

module.exports = { DOM_PANEL_COPY, positionMarkers };
