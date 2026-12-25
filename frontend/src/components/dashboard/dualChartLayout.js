"use strict";
/** Dual intelligence chart layout (Dec 25, 2026): founder asked MNQ
 * chart with ES right below it, both showing balance/regime at once
 * instead of an MNQ/ES toggle. Observe-only: no order path. */
const DUAL_CHART_SYMBOLS = ["MNQ", "ES"]; // render order: MNQ top, ES below
const DUAL_CHART_LAYOUT = {
  symbols: DUAL_CHART_SYMBOLS,
  simultaneous: true,
  toggle: false,
  each_own_bands_regime_zones: true,
  can_place_orders: false,
  execution: "NONE",
  delayed_labeled: true,
};
module.exports = { DUAL_CHART_SYMBOLS, DUAL_CHART_LAYOUT };
