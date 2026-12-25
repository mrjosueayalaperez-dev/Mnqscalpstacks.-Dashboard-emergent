/** M&Q Regime Director (Dec 25, 2026) — pure CommonJS, observe-only.
 * Zelator architectural review, founder-tapped build: one intelligence
 * coordinates the panels. A1 = regime director (TREND/BALANCE/CHOPPY,
 * CONFLICT = WAIT), A8 = independent validator (fresh 9:30 OR only —
 * never reuse a prior day's range, e.g. Sunday evening; stale/delayed;
 * $369 risk flag), A9 = watch-only sentinel warnings.
 * Trend -> prioritize ORB breakout; balance -> rejection/mean-reversion;
 * hyperscalp observation only (estimated delta/profile are not order
 * flow); VWAP bands are context, never a standalone entry.
 * DISPLAY-ONLY: can_place_orders=false, execution=NONE, Strategy B and
 * $369/-$600 untouched. Delayed tape labeled. No profit promises. */
"use strict";

function etParts(tsSec) {
  const p = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York", year: "numeric", month: "2-digit",
    day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false,
    weekday: "short",
  }).formatToParts(new Date(tsSec * 1000));
  const g = (t) => p.find((x) => x.type === t).value;
  return { date: `${g("year")}-${g("month")}-${g("day")}`,
    minutes: (Number(g("hour")) % 24) * 60 + Number(g("minute")),
    weekday: g("weekday") };
}

const dirOf = (s) => !s ? null
  : /LONG|BULLISH/.test(s) ? "LONG" : /SHORT|BEARISH/.test(s) ? "SHORT" : null;

/** inputs: {symbol, orb, meanReversion, hyperscalp, vwapBands, nowSec} */
function analyzeRegimeDirector(input = {}) {
  const { orb = {}, meanReversion: mr = {}, hyperscalp: hs = {},
    vwapBands: vb = {} } = input;
  const symbol = input.symbol || orb.symbol || hs.symbol || "MNQ";
  const nowSec = input.nowSec || Math.floor(Date.now() / 1000);
  const now = etParts(nowSec);
  const base = { symbol, observe_only: true, display_only: true,
    can_place_orders: false, canPlaceOrders: false, execution: "NONE",
    data_label: "DELAYED tape — not live CME",
    data_label_es: "Datos RETRASADOS — no es CME en vivo",
    agents: { A1: "REGIME_DIRECTOR", A8: "VALIDATOR",
      A9: "WATCH_ONLY_SENTINEL" } };

  // ---- A8 validator: fresh opening range, staleness, risk ----
  const orDate = orb.session_date_et || null;
  const orComplete = !!(orb.opening_range && orb.opening_range.complete);
  // Fresh only if today's 9:30-9:45 ET window has begun AND the OR is
  // dated today. Sunday/evening/pre-9:30: no fresh OR — never reuse
  // Friday's (or any prior day's) range.
  const freshOr = !!orDate && orDate === now.date && now.minutes >= 570;
  const lastBar = orb.last_bar_time || null;
  const barAgeSec = lastBar ? Math.max(0, nowSec - lastBar) : null;
  const stale = barAgeSec !== null && barAgeSec > 900;
  const plans = [orb.plan_display_only, mr.plan, hs.plan].filter(Boolean);
  const over369 = plans.some((p) => p.over_369 ||
    (p.risk_usd_per_contract || 0) > 369);
  const a8Checks = [
    { id: "fresh_opening_range", ok: freshOr && orComplete,
      en: freshOr ? "Fresh 9:30-9:45 ET opening range today"
        : "NO fresh 9:30 opening range — prior-day range NOT reused (e.g. Sunday evening)",
      es: freshOr ? "Rango de apertura fresco hoy 9:30-9:45 ET"
        : "SIN rango fresco de las 9:30 — NO se reutiliza el de otro día (ej. domingo en la noche)" },
    { id: "delayed_tape", ok: true,
      en: "Delayed tape labeled — not live CME",
      es: "Datos retrasados etiquetados — no es CME en vivo" },
    { id: "bar_freshness", ok: !stale,
      en: stale ? `STALE last bar (${Math.round(barAgeSec / 60)}m old)`
        : "Last bar within delayed-tape tolerance",
      es: stale ? `Última vela VIEJA (${Math.round(barAgeSec / 60)}m)`
        : "Última vela dentro de tolerancia de retraso" },
    { id: "risk_369", ok: !over369,
      en: over369 ? "Display plan OVER $369/contract — flagged, not sized"
        : "Display risk within $369/contract (or no plan)",
      es: over369 ? "Plan visual SOBRE $369/contrato — marcado, no dimensionado"
        : "Riesgo visual dentro de $369/contrato (o sin plan)" },
    { id: "observe_only", ok: true,
      en: "Observe-only — Strategy B / $369 / -$600 unchanged, no execution",
      es: "Solo observar — Estrategia B / $369 / -$600 sin cambios, sin ejecución" },
  ];
  const a8 = { verdict: a8Checks.every((c) => c.ok) ? "PASS" : "HOLD",
    checks: a8Checks, fresh_opening_range: freshOr && orComplete,
    or_session_date_et: orDate, now_et: now, bar_age_sec: barAgeSec,
    stale, over_369: over369 };

  // ---- A1 regime director ----
  const hsRegime = hs.regime || "NO_DATA";
  const orbDir = freshOr && /^BREAK_/.test(orb.state || "")
    ? dirOf(orb.state) : null;
  const mrDir = dirOf(mr.state && mr.state.startsWith("EXHAUSTION")
    ? mr.state : null);
  const conflicts = [];
  if (orbDir && mrDir && orbDir !== mrDir)
    conflicts.push("ORB_BREAKOUT_VS_MEAN_REVERSION_FADE");
  if (hsRegime === "TREND" && mrDir && hs.trend_dir &&
      ((hs.trend_dir === "UP" && mrDir === "SHORT") ||
       (hs.trend_dir === "DOWN" && mrDir === "LONG")))
    conflicts.push("TREND_VS_FADE_AGAINST_TREND");
  if (hsRegime === "BALANCE" && orbDir && mrDir === orbDir)
    conflicts.push("BALANCE_BREAKOUT_UNCONFIRMED");
  if (hsRegime === "CHOPPY" && (orbDir || mrDir || hs.plan))
    conflicts.push("CHOPPY_WITH_DIRECTIONAL_PLAN");
  if (!freshOr && orbDir) conflicts.push("STALE_OR_DIRECTION_IGNORED");

  let regime, priority, directive;
  if (hsRegime === "NO_DATA" && !freshOr) {
    regime = "CONFLICT"; directive = "WAIT";
    priority = ["WAIT_NO_FRESH_RANGE_OR_DATA"];
  } else if (conflicts.length) {
    regime = "CONFLICT"; directive = "WAIT";
    priority = ["WAIT_RESOLVE_CONFLICT"];
  } else if (hsRegime === "TREND") {
    regime = "TREND"; directive = orbDir ? "PRIORITIZE_ORB_BREAKOUT" : "WAIT";
    priority = ["ORB_BREAKOUT_RETEST", "VWAP_BANDS_CONTEXT_ONLY",
      "HYPERSCALP_OBSERVE_ONLY", "MEAN_REVERSION_DEPRIORITIZED_IN_TREND"];
  } else if (hsRegime === "BALANCE") {
    regime = "BALANCE";
    directive = mrDir ? "PRIORITIZE_REJECTION_MEAN_REVERSION" : "WAIT";
    priority = ["REJECTION_MEAN_REVERSION", "VWAP_BANDS_CONTEXT_ONLY",
      "HYPERSCALP_OBSERVE_ONLY", "ORB_BREAKOUT_DEPRIORITIZED_IN_BALANCE"];
  } else if (hsRegime === "CHOPPY") {
    regime = "CHOPPY"; directive = "WAIT";
    priority = ["WAIT_CHOPPY", "HYPERSCALP_OBSERVE_ONLY",
      "VWAP_BANDS_CONTEXT_ONLY"];
  } else {
    regime = "CONFLICT"; directive = "WAIT"; priority = ["WAIT"];
  }
  if (a8.verdict === "HOLD" && directive !== "WAIT" && (stale || over369)) {
    directive = "WAIT"; regime = regime === "CONFLICT" ? regime : regime;
    conflicts.push("A8_HOLD_STALE_OR_RISK");
  }
  const a1 = { regime, directive, priority, conflicts,
    hyperscalp_regime: hsRegime, trend_dir: hs.trend_dir || null,
    orb_direction: orbDir, mean_reversion_direction: mrDir,
    vwap_bands_state: vb.state || null,
    vwap_bands_role: "CONTEXT_NOT_ENTRY",
    hyperscalp_role: "OBSERVATION_ONLY_ESTIMATED_NOT_ORDER_FLOW" };

  // ---- A9 watch-only sentinel ----
  const warnings = [];
  if (!freshOr) warnings.push({ code: "NO_FRESH_OPENING_RANGE",
    en: "A9: No fresh 9:30 OR — do not reuse a prior day's range",
    es: "A9: Sin rango fresco 9:30 — no reutilizar el de otro día" });
  if (stale) warnings.push({ code: "STALE_TAPE",
    en: "A9: Tape stale beyond delayed tolerance — WAIT",
    es: "A9: Datos viejos más allá del retraso — ESPERAR" });
  if (over369) warnings.push({ code: "OVER_369",
    en: "A9: Display risk over $369 — never widen stop, never size up",
    es: "A9: Riesgo visual sobre $369 — nunca ampliar stop ni tamaño" });
  if (regime === "CONFLICT") warnings.push({ code: "CONFLICT_WAIT",
    en: "A9: Panels conflict — WAIT is the decision",
    es: "A9: Paneles en conflicto — ESPERAR es la decisión" });
  if (hsRegime === "CHOPPY") warnings.push({ code: "CHOPPY",
    en: "A9: Choppy regime — directional plans deprioritized",
    es: "A9: Régimen lateral/ruidoso — planes direccionales en pausa" });
  warnings.push({ code: "OBSERVE_ONLY",
    en: "A9 WATCH_ONLY: no execution authority; forward paper proof by regime required first",
    es: "A9 SOLO VIGILA: sin autoridad de ejecución; primero prueba en papel por régimen" });
  const a9 = { mode: "WATCH_ONLY", trade_permission: false, warnings };

  const labels = {
    TREND: ["TREND — prioritize ORB breakout", "TENDENCIA — priorizar ruptura ORB"],
    BALANCE: ["BALANCE — prioritize rejection / mean reversion",
      "BALANCE — priorizar rechazo / reversión a la media"],
    CHOPPY: ["CHOPPY — WAIT", "LATERAL/RUIDOSO — ESPERAR"],
    CONFLICT: ["CONFLICT — WAIT", "CONFLICTO — ESPERAR"],
  };
  return { ...base, regime, directive,
    label_en: labels[regime][0], label_es: labels[regime][1],
    a1_regime_director: a1, a8_validator: a8, a9_sentinel: a9 };
}

function summarizeDirector(a, lang = "en") {
  if (!a) return lang === "es" ? "Sin datos" : "No data";
  return `${a.symbol} ${lang === "es" ? a.label_es : a.label_en} · A8 ${a.a8_validator.verdict} · ${lang === "es" ? "SOLO VISUAL · retrasado" : "DISPLAY-ONLY · delayed"}`;
}

module.exports = { analyzeRegimeDirector, summarizeDirector, etParts };
