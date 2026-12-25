/** M&Q Market Regime Intelligence (Dec 25, 2026) — pure CommonJS,
 * observe-only extension of the Regime Director (#166).
 * A1 classifies TREND / RANGE / BREAKOUT / REVERSAL, with CHOPPY and
 * CONFLICT forcing WAIT, and coordinates all six panels (ORB/Best
 * NASDAQ, mean-reversion, hyperscalp, intelligence chart, VWAP bands,
 * regime director) as PRIORITY / SUPPORTING / SUPPRESSED with EN/ES
 * reasons. A8 validates (fresh 9:30 OR, stale/delayed tape, $369
 * display-risk). A9 compliance watch: trade_permission=false.
 * Current observation is compared with the Strategy B paper journal
 * (agreement/conflict counts over a bounded window) — a snapshot
 * comparison, NOT a backtest and NOT a rule change.
 * DISPLAY-ONLY: canPlaceOrders=false, execution=NONE, Strategy B and
 * $369/-$600 untouched. Delayed tape labeled. No profit promises. */
"use strict";

const MAX_RISK_USD = 369; // display flag only; the gate itself untouched
const dirOf = (s) => !s ? null
  : /LONG|BULLISH|BUY/.test(s) ? "LONG"
  : /SHORT|BEARISH|SELL/.test(s) ? "SHORT" : null;
const num = (v) => (typeof v === "number" && isFinite(v) ? v : null);

/** Normalize any panel plan to entry/stop/target display levels. */
function normPlan(plan, source) {
  if (!plan) return null;
  const entry = num(plan.entry_display ?? plan.entry);
  const stop = num(plan.stop_display ?? plan.stop);
  const target = num(plan.tp1_display ?? plan.tp1_partial_50pct_then_breakeven
    ?? plan.target ?? plan.tp2_shelf);
  if (entry === null || stop === null) return null;
  const risk = num(plan.risk_usd_per_contract
    ?? plan.risk_usd_1_contract);
  return { source, direction: plan.direction || null,
    entry_display: entry, stop_display: stop, target_display: target,
    risk_usd_per_contract: risk,
    over_369: !!(plan.over_369 || (risk !== null && risk > MAX_RISK_USD)),
    display_only: true,
    note_en: "DISPLAY-ONLY entry/stop/target — observe, never execute from this panel",
    note_es: "Entrada/stop/objetivo SOLO VISUAL — observar, nunca ejecutar desde este panel" };
}

/** Snapshot-vs-journal comparison. entries: paper-bridge journal rows
 * ({kind, ts, entry:{action, symbol,...}}), newest first, bounded.
 * Agreement/conflict are counted against the CURRENT regime direction
 * only; this proves nothing about past regimes and changes no rule. */
function compareJournal(entries, regime, direction, symbol) {
  const rows = Array.isArray(entries) ? entries : [];
  const kinds = {};
  let executions = 0, agreements = 0, conflicts = 0, rejections = 0;
  let waitWithExecution = 0, otherSymbol = 0;
  for (const r of rows) {
    const kind = (r && r.kind) || "UNKNOWN";
    kinds[kind] = (kinds[kind] || 0) + 1;
    if (kind === "REJECTION") rejections++;
    if (kind !== "EXECUTION") continue;
    const e = (r && r.entry) || {};
    const sym = e.symbol || "MNQ"; // bridge executions are MNQ
    if (sym !== symbol) { otherSymbol++; continue; }
    executions++;
    const jdir = dirOf(e.action || e.direction || e.side);
    if (!direction) { waitWithExecution++; continue; }
    if (jdir === direction) agreements++;
    else if (jdir) conflicts++;
  }
  return { source: "GET /api/paper-bridge/journal (bounded window)",
    window_rows: rows.length, kinds, executions_same_symbol: executions,
    executions_other_symbol: otherSymbol, rejections,
    agreement_count: agreements, conflict_count: conflicts,
    wait_regime_with_past_executions: waitWithExecution,
    current_regime: regime, current_direction: direction,
    rule_change: "NONE — observation only, Strategy B unchanged",
    label_en: "Snapshot vs Strategy B paper journal (delayed tape) — counts only, not a backtest, no rule change",
    label_es: "Foto actual vs diario paper de la Estrategia B (datos retrasados) — solo conteos, no es backtest, sin cambio de reglas" };
}

/** inputs: {symbol, director, orb, meanReversion, hyperscalp,
 * vwapBands, chart, journalEntries, nowSec} — all panel outputs. */
function analyzeMarketRegime(input = {}) {
  const d = input.director || {};
  const orb = input.orb || {}, mr = input.meanReversion || {};
  const hs = input.hyperscalp || {}, vb = input.vwapBands || {};
  const chart = input.chart || {};
  const symbol = input.symbol || d.symbol || orb.symbol || "MNQ";
  const a8d = d.a8_validator || {};
  const freshOr = !!a8d.fresh_opening_range;
  const stale = !!a8d.stale;
  const orbDir = freshOr && /^BREAK_/.test(orb.state || "")
    ? dirOf(orb.state) : null;
  const mrDir = dirOf(mr.state && mr.state.startsWith("EXHAUSTION")
    ? mr.state : null);
  const hsRegime = hs.regime || "NO_DATA";
  const trendDir = hs.trend_dir === "UP" ? "LONG"
    : hs.trend_dir === "DOWN" ? "SHORT" : null;
  const emaBias = orb.best_nasdaq ? orb.best_nasdaq.daily_bias : null;
  const vbFade = /REJECT|RECLAIM|STRETCHED/.test(vb.state || "");

  // ---- A1 classification ----
  let regime, direction = null, evidence = [];
  if (d.regime === "CONFLICT" || (orbDir && mrDir && orbDir !== mrDir)) {
    regime = "CONFLICT";
    evidence.push("DIRECTOR_OR_PANEL_CONFLICT");
  } else if (d.regime === "CHOPPY" || hsRegime === "CHOPPY") {
    regime = "CHOPPY";
    evidence.push("HYPERSCALP_CHOPPY_EFFICIENCY");
  } else if (orbDir && (hsRegime === "TREND" || dirOf(emaBias) === orbDir)) {
    regime = "BREAKOUT"; direction = orbDir;
    evidence.push("FRESH_OR_BREAK", hsRegime === "TREND"
      ? "TREND_CONFIRMS" : "EMA_BIAS_CONFIRMS");
  } else if (mrDir && (vbFade || mr.stretched)) {
    regime = "REVERSAL"; direction = mrDir;
    evidence.push("EXHAUSTION_FADE", vbFade ? "VWAP_BAND_REJECT_OR_RECLAIM"
      : "STRETCHED_FROM_BALANCE");
  } else if (hsRegime === "TREND") {
    regime = "TREND"; direction = trendDir;
    evidence.push("HYPERSCALP_TREND_EFFICIENCY");
    if (orbDir === trendDir) evidence.push("OR_BREAK_ALIGNED");
  } else if (hsRegime === "BALANCE" || orb.state === "INSIDE_RANGE"
      || mr.state === "BALANCED") {
    regime = "RANGE"; direction = mrDir;
    evidence.push("BALANCE_INSIDE_RANGE");
  } else {
    regime = "CONFLICT";
    evidence.push("INSUFFICIENT_OR_UNCLEAR_EVIDENCE");
  }
  const wait = regime === "CHOPPY" || regime === "CONFLICT";
  if (wait) direction = null;

  // ---- display plan by regime (never an order) ----
  const plan = wait ? null
    : regime === "BREAKOUT" || regime === "TREND"
      ? normPlan(orb.plan_display_only, "ORB_BEST_NASDAQ")
        || normPlan(hs.plan, "HYPERSCALP_OBSERVE")
      : normPlan(mr.plan, "MEAN_REVERSION")
        || normPlan(orb.plan_display_only, "ORB_BEST_NASDAQ");
  const over369 = !!(a8d.over_369 || (plan && plan.over_369));

  // ---- six-panel coordination ----
  const P = (panel, status, en, es) => ({ panel, status,
    reason_en: en, reason_es: es });
  const panels = [
    P("ORB_BEST_NASDAQ",
      wait ? "SUPPRESSED" : regime === "BREAKOUT" ? "PRIORITY"
        : regime === "TREND" ? "SUPPORTING" : "SUPPRESSED",
      wait ? "Suppressed: WAIT regime — no breakout chase"
        : regime === "BREAKOUT" ? "Priority: fresh OR break with confirmation"
        : regime === "TREND" ? "Supporting: break/retest levels in trend"
        : "Suppressed: range/reversal — breakouts deprioritized",
      wait ? "Suprimido: régimen ESPERAR — no perseguir rupturas"
        : regime === "BREAKOUT" ? "Prioridad: ruptura fresca del OR con confirmación"
        : regime === "TREND" ? "Apoyo: niveles de ruptura/retesteo en tendencia"
        : "Suprimido: rango/reversión — rupturas en pausa"),
    P("MEAN_REVERSION",
      wait ? "SUPPRESSED" : regime === "REVERSAL" ? "PRIORITY"
        : regime === "RANGE" ? "SUPPORTING" : "SUPPRESSED",
      wait ? "Suppressed: WAIT regime"
        : regime === "REVERSAL" ? "Priority: exhaustion fade toward balance"
        : regime === "RANGE" ? "Supporting: fade edges toward balance mid"
        : "Suppressed: do not fade a breakout/trend",
      wait ? "Suprimido: régimen ESPERAR"
        : regime === "REVERSAL" ? "Prioridad: fade por agotamiento hacia el equilibrio"
        : regime === "RANGE" ? "Apoyo: fade de bordes hacia el medio"
        : "Suprimido: no hacer fade contra ruptura/tendencia"),
    P("HYPERSCALP", "OBSERVE_ONLY",
      "Observation only: estimated delta/profile proxy, not order flow",
      "Solo observación: delta/perfil estimado, no es flujo de órdenes"),
    P("INTELLIGENCE_CHART", "SUPPORTING",
      "Supporting visual: zones, OR, plan box on delayed candles",
      "Apoyo visual: zonas, OR y caja del plan en velas retrasadas"),
    P("VWAP_BANDS", "CONTEXT",
      "Context only: band test/reject/reclaim, never a standalone entry",
      "Solo contexto: prueba/rechazo/recuperación de bandas, nunca entrada sola"),
    P("REGIME_DIRECTOR", wait ? "PRIORITY" : "SUPPORTING",
      wait ? "Priority: director says WAIT — that is the decision"
        : "Supporting: director coordinates, panels do not vote to trade",
      wait ? "Prioridad: el director dice ESPERAR — esa es la decisión"
        : "Apoyo: el director coordina, los paneles no votan operar"),
  ];

  // ---- key zones ----
  const or = orb.opening_range || {};
  const bands = vb.bands || {};
  const keyZones = [
    ...(num(or.high) !== null ? [{ kind: "OR_HIGH", price: or.high },
      { kind: "OR_MID", price: or.mid }, { kind: "OR_LOW", price: or.low }] : []),
    ...(mr.zone ? [{ kind: `MR_${mr.zone.kind}`, low: mr.zone.low,
      high: mr.zone.high }] : []),
    ...(num(mr.balance_mid) !== null
      ? [{ kind: "BALANCE_MID", price: mr.balance_mid }] : []),
    ...(hs.profile ? [{ kind: "POC_PROXY", price: hs.profile.poc },
      { kind: "VAH_PROXY", price: hs.profile.vah },
      { kind: "VAL_PROXY", price: hs.profile.val }] : []),
    ...(num(bands.vwap) !== null ? [{ kind: "VWAP", price: bands.vwap },
      { kind: "VWAP_UPPER_1SD", price: bands.upper1 },
      { kind: "VWAP_LOWER_1SD", price: bands.lower1 }] : []),
    ...((orb.zones || []).slice(0, 3).map((z) => ({
      kind: `ZONE_${z.kind}_${z.state}`, low: z.low, high: z.high,
      center: z.center }))),
  ];

  // ---- A8 validator (extends director A8) ----
  const checks = [
    { id: "fresh_opening_range", ok: freshOr,
      en: freshOr ? "Fresh 9:30-9:45 ET opening range today"
        : "NO fresh 9:30 OR — prior-day range NOT reused (e.g. Sunday evening)",
      es: freshOr ? "Rango de apertura fresco hoy 9:30-9:45 ET"
        : "SIN rango fresco 9:30 — NO se reutiliza el de otro día (ej. domingo)" },
    { id: "delayed_tape", ok: true,
      en: "Delayed tape labeled — not live CME",
      es: "Datos retrasados etiquetados — no es CME en vivo" },
    { id: "bar_freshness", ok: !stale,
      en: stale ? "STALE last bar beyond delayed tolerance — WAIT"
        : "Last bar within delayed-tape tolerance",
      es: stale ? "Última vela VIEJA más allá del retraso — ESPERAR"
        : "Última vela dentro de tolerancia de retraso" },
    { id: "risk_369", ok: !over369,
      en: over369 ? "Display plan OVER $369/contract — flagged, not sized"
        : "Display risk within $369/contract (or no plan)",
      es: over369 ? "Plan visual SOBRE $369/contrato — marcado, no dimensionado"
        : "Riesgo visual dentro de $369/contrato (o sin plan)" },
    { id: "wait_enforced", ok: true,
      en: wait ? "CHOPPY/CONFLICT enforced as WAIT, direction cleared"
        : "Directional regime — still observe-only, no permission",
      es: wait ? "LATERAL/CONFLICTO forzado a ESPERAR, dirección anulada"
        : "Régimen direccional — sigue solo observar, sin permiso" },
    { id: "journal_compare_only", ok: true,
      en: "Journal comparison is counts only — no Strategy B rule change",
      es: "Comparación con diario solo conteos — sin cambio a la Estrategia B" },
  ];
  const a8 = { verdict: checks.every((c) => c.ok) ? "PASS" : "HOLD",
    checks, fresh_opening_range: freshOr, stale, over_369: over369,
    max_risk_usd_display: MAX_RISK_USD };

  // A8 HOLD on stale/risk clears any display plan direction claim.
  const directive = wait || stale || over369 ? "WAIT"
    : `OBSERVE_${regime}${direction ? "_" + direction : ""}`;

  // ---- A9 compliance watch ----
  const warnings = [
    { code: "OBSERVE_ONLY",
      en: "A9 WATCH_ONLY: trade_permission=false, execution NONE",
      es: "A9 SOLO VIGILA: trade_permission=false, ejecución NINGUNA" },
    ...(wait ? [{ code: "WAIT_REGIME",
      en: "A9: CHOPPY/CONFLICT — WAIT is the decision",
      es: "A9: LATERAL/CONFLICTO — ESPERAR es la decisión" }] : []),
    ...(!freshOr ? [{ code: "NO_FRESH_OPENING_RANGE",
      en: "A9: No fresh 9:30 OR — never reuse a prior day's range",
      es: "A9: Sin rango fresco 9:30 — nunca reutilizar el de otro día" }] : []),
    ...(stale ? [{ code: "STALE_TAPE",
      en: "A9: Tape stale — WAIT", es: "A9: Datos viejos — ESPERAR" }] : []),
    ...(over369 ? [{ code: "OVER_369",
      en: "A9: Display risk over $369 — never widen stop, never size up",
      es: "A9: Riesgo visual sobre $369 — nunca ampliar stop ni tamaño" }] : []),
    { code: "STRATEGY_B_UNTOUCHED",
      en: "A9: Strategy B $369/-$600 untouched; journal counts change no rule",
      es: "A9: Estrategia B $369/-$600 sin cambios; los conteos no cambian reglas" },
  ];
  const a9 = { mode: "WATCH_ONLY", trade_permission: false,
    can_place_orders: false, canPlaceOrders: false, execution: "NONE",
    warnings };

  const labels = {
    TREND: ["TREND", "TENDENCIA"], RANGE: ["RANGE", "RANGO"],
    BREAKOUT: ["BREAKOUT", "RUPTURA"], REVERSAL: ["REVERSAL", "REVERSIÓN"],
    CHOPPY: ["CHOPPY — WAIT", "LATERAL/RUIDOSO — ESPERAR"],
    CONFLICT: ["CONFLICT — WAIT", "CONFLICTO — ESPERAR"],
  };
  return { symbol, observe_only: true, display_only: true,
    can_place_orders: false, canPlaceOrders: false, execution: "NONE",
    data_label: "DELAYED tape — not live CME",
    data_label_es: "Datos RETRASADOS — no es CME en vivo",
    regime, direction: wait ? null : direction, directive, evidence,
    label_en: labels[regime][0], label_es: labels[regime][1],
    active_regime: { regime, direction: wait ? null : direction,
      directive, evidence },
    key_zones: keyZones,
    plan_display_only: directive === "WAIT" ? null : plan,
    panel_coordination: panels,
    priority_panels: panels.filter((p) => p.status === "PRIORITY")
      .map((p) => p.panel),
    suppressed_panels: panels.filter((p) => p.status === "SUPPRESSED")
      .map((p) => p.panel),
    chart_state: chart.state || null,
    a1_regime: { regime, direction: wait ? null : direction, evidence,
      panels },
    a8_validator: a8, a9_compliance: a9,
    journal_comparison: compareJournal(input.journalEntries, regime,
      wait ? null : direction, symbol) };
}

function summarizeMarketRegime(a, lang = "en") {
  if (!a) return lang === "es" ? "Sin datos" : "No data";
  const j = a.journal_comparison || {};
  return `${a.symbol} ${lang === "es" ? a.label_es : a.label_en}` +
    `${a.direction ? " " + a.direction : ""} · A8 ${a.a8_validator.verdict}` +
    ` · ${lang === "es" ? "diario" : "journal"} ✓${j.agreement_count || 0}` +
    `/✗${j.conflict_count || 0} · ` +
    (lang === "es" ? "SOLO VISUAL · retrasado" : "DISPLAY-ONLY · delayed");
}

module.exports = { analyzeMarketRegime, compareJournal,
  summarizeMarketRegime, normPlan };
