import React, { useEffect, useState } from "react";
import { analyzeOrb } from "./orbZone";
import { analyzeMeanReversion } from "./meanReversion";
import { analyzeHyperscalp } from "./hyperscalp";
import { analyzeVwapBands } from "./vwapBands";
import { buildChartModel } from "./intelligenceChart";
import { analyzeRegimeDirector } from "./regimeDirector";
import { analyzeMarketRegime, summarizeMarketRegime } from "./marketRegime";
import { analyzeMarketStructure, summarizeStructure } from "./marketStructure";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/** M&Q Market Regime Intelligence (Dec 25, 2026) — observe-only
 * extension of the Regime Director (#166). A1 classifies TREND /
 * RANGE / BREAKOUT / REVERSAL (CHOPPY/CONFLICT = WAIT) and coordinates
 * the six panels with priority/suppressed reasons EN/ES; A8 validates
 * fresh OR / stale-delayed / $369; A9 compliance watch,
 * trade_permission=false. Snapshot compared with the Strategy B paper
 * journal via GET /api/paper-bridge/journal (counts only, no rule
 * change). Cannot place orders; Strategy B $369/-$600 untouched.
 * Delayed tape labeled. */
export default function MarketRegimePanel() {
  const [rows, setRows] = useState([]);
  const [fetchState, setFetchState] = useState({ status: "loading", at: null });
  const [lang, setLang] = useState("en");
  useEffect(() => {
    let alive = true, inFlight = false;
    const poll = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        let journalEntries = [];
        try {
          const jr = await fetch(`${API}/paper-bridge/journal?limit=200`, { credentials: "include" });
          if (jr.ok) {
            const jd = await jr.json();
            journalEntries = (jd.journal && jd.journal.entries) || [];
          }
        } catch (e) { /* journal optional; counts stay zero-labeled */ }
        const out = [];
        for (const symbol of ["ES", "MNQ"]) {
          const r = await fetch(
            `${API}/operator/candles?timeframe=1m&count=900&symbol=${symbol}`,
            { credentials: "include" });
          if (!r.ok) continue;
          const d = await r.json();
          const candles = d.candles || [];
          const orb = analyzeOrb(candles, symbol);
          const meanReversion = analyzeMeanReversion(candles, symbol);
          const hyperscalp = analyzeHyperscalp(candles, symbol);
          const vwapBands = analyzeVwapBands(candles, symbol);
          const chart = buildChartModel(candles, orb, meanReversion,
            { symbol, vwapBands: vwapBands.bands });
          const director = analyzeRegimeDirector({ symbol, orb,
            meanReversion, hyperscalp, vwapBands });
          const regime = analyzeMarketRegime({ symbol, director, orb,
            meanReversion, hyperscalp, vwapBands, chart,
            journalEntries });
          regime.structure = analyzeMarketStructure(candles, symbol,
            { vwapBands, orb });
          out.push(regime);
        }
        if (alive && out.length) {
          setRows(out);
          setFetchState({ status: "ok", at: new Date().toISOString() });
        } else if (alive) {
          setFetchState((prev) => ({ status: "unavailable", at: prev.at }));
        }
      } catch (e) {
        if (alive) setFetchState((prev) => ({ status: "unavailable", at: prev.at }));
      }
      finally { inFlight = false; }
    };
    poll();
    const id = setInterval(poll, 60000);
    return () => { alive = false; clearInterval(id); };
  }, []);
  const es = lang === "es";
  const t = es
    ? { title: "INTELIGENCIA DE RÉGIMEN DE MERCADO · SOLO OBSERVAR",
        empty: "Esperando velas retrasadas…",
        note: "TENDENCIA/RANGO/RUPTURA/REVERSIÓN · LATERAL o CONFLICTO = ESPERAR · A9 trade_permission=false",
        zones: "Zonas clave", plan: "Plan SOLO VISUAL",
        journal: "Diario paper Estrategia B (conteos, sin cambio de reglas)" }
    : { title: "MARKET REGIME INTELLIGENCE · OBSERVE-ONLY",
        empty: "Waiting for delayed candles…",
        note: "TREND/RANGE/BREAKOUT/REVERSAL · CHOPPY or CONFLICT = WAIT · A9 trade_permission=false",
        zones: "Key zones", plan: "DISPLAY-ONLY plan",
        journal: "Strategy B paper journal (counts only, no rule change)" };
  const zoneText = (z) => z.price !== undefined && z.price !== null
    ? `${z.kind} ${z.price}`
    : `${z.kind} ${z.low}–${z.high}`;
  return (
    <div className="border border-white/10 bg-black/40 p-3 text-white">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-bold tracking-widest">{t.title}</h3>
        <button className="text-xs underline"
          onClick={() => setLang(lang === "en" ? "es" : "en")}>
          {lang === "en" ? "ES" : "EN"}
        </button>
      </div>
      <p className="mt-1 text-[11px] text-amber-300">{t.note}</p>
      {!rows.length && (
        <p className="mt-2 text-xs text-zinc-400" data-testid="regime-fetch-state">
          {fetchState.status === "unavailable"
            ? (es ? "Velas no disponibles — sin datos inventados; reintentando cada 60s."
                  : "Candles unavailable — nothing invented; retrying every 60s.")
            : t.empty}
        </p>)}
      {rows.length > 0 && (
        <p className="mt-1 text-[11px] text-zinc-500" data-testid="regime-fetch-state">
          {es ? "Última lectura" : "Last fetch"}: {fetchState.at || "—"}
          {fetchState.status === "unavailable"
            ? (es ? " · última lectura falló — mostrando la anterior, puede estar vieja"
                  : " · latest fetch failed — showing previous rows, may be stale")
            : ""}
        </p>)}
      <div className="mt-2 grid gap-3 md:grid-cols-2">
        {rows.map((a) => (
          <div key={a.symbol} className="border border-white/10 p-2 text-xs">
            <p className="font-bold">{summarizeMarketRegime(a, lang)}</p>
            <p className="mt-1 text-zinc-300">
              {a.directive} · {a.evidence.join(", ")}
            </p>
            <ul className="mt-1 text-zinc-300">
              {a.panel_coordination.map((p) => (
                <li key={p.panel}>
                  {p.status} · {p.panel} — {es ? p.reason_es : p.reason_en}
                </li>))}
            </ul>
            <p className="mt-1 text-zinc-400">
              {t.zones}: {a.key_zones.map(zoneText).join(" · ") || "—"}
            </p>
            {a.plan_display_only && (
              <p className="mt-1 text-zinc-200">
                {t.plan} ({a.plan_display_only.source}):{" "}
                {a.plan_display_only.direction}{" "}
                {es ? "entrada" : "entry"} {a.plan_display_only.entry_display}
                {" · "}stop {a.plan_display_only.stop_display}
                {" · "}{es ? "objetivo" : "target"}{" "}
                {a.plan_display_only.target_display ?? "—"}
                {a.plan_display_only.risk_usd_per_contract !== null
                  ? ` · $${a.plan_display_only.risk_usd_per_contract}/contract`
                  : ""}
              </p>)}
            <ul className="mt-1 text-zinc-400">
              {a.a8_validator.checks.map((c) => (
                <li key={c.id}>{c.ok ? "✓" : "✗"} A8 {es ? c.es : c.en}</li>))}
            </ul>
            <p className="mt-1 text-zinc-300">
              {t.journal}: {es ? a.journal_comparison.label_es
                : a.journal_comparison.label_en}
              {" · "}{es ? "acuerdos" : "agreements"}{" "}
              {a.journal_comparison.agreement_count}
              {" · "}{es ? "conflictos" : "conflicts"}{" "}
              {a.journal_comparison.conflict_count}
              {" · "}{es ? "ejecuciones" : "executions"}{" "}
              {a.journal_comparison.executions_same_symbol}
              {" · "}{es ? "rechazos" : "rejections"}{" "}
              {a.journal_comparison.rejections}
              {" · "}{es ? "filas" : "rows"}{" "}
              {a.journal_comparison.window_rows}
            </p>
            {a.structure && (
              <div className="mt-2 border-t border-white/10 pt-1">
                <p className="font-bold">{summarizeStructure(a.structure, lang)}</p>
                <p className="mt-1 text-zinc-300">
                  {es ? "Rango en desarrollo" : "Developing range"}{" "}
                  {a.structure.developing_range.low}–{a.structure.developing_range.high}
                  {" · "}{a.structure.developing_range.state}
                  {" · "}{es ? "medio" : "mid"} {a.structure.developing_range.mid}
                  {a.structure.mid_range_breaks.length
                    ? ` · ${es ? "rupturas del medio" : "mid-range breaks"} ${a.structure.mid_range_breaks.length}` : ""}
                </p>
                <p className="mt-1 text-zinc-400">
                  {es ? "Zonas S/R (memoria local, sin persistencia backend)"
                      : "S/R zones (local memory, no backend persistence)"}:{" "}
                  {a.structure.zones.slice(0, 4).map((z) =>
                    `${z.kind} ${z.low}–${z.high} ${z.state}`).join(" · ") || "—"}
                </p>
                <p className="mt-1 text-zinc-400">
                  {es ? "Retesteos" : "Retests"}:{" "}
                  {a.structure.retests.map((r) =>
                    `${r.name} ${r.level} ${r.state}`).join(" · ")}
                </p>
                {a.structure.room_inside_outer_vwap_bands && (
                  <p className="mt-1 text-zinc-400">
                    {es ? a.structure.room_inside_outer_vwap_bands.label_es
                        : a.structure.room_inside_outer_vwap_bands.label_en}
                    {" · ↑"}{a.structure.room_inside_outer_vwap_bands.room_up_pts}
                    {" ↓"}{a.structure.room_inside_outer_vwap_bands.room_down_pts}
                  </p>)}
                <p className="mt-1 text-zinc-300">
                  {es ? "Pullback de continuación" : "Continuation pullback"}:{" "}
                  {a.structure.continuation_pullback.trend_direction}{" "}
                  {a.structure.continuation_pullback.state}
                  {" · "}{es ? "siguiente zona" : "next zone"} ↑{" "}
                  {a.structure.next_zone.above
                    ? `${a.structure.next_zone.above.zone_center} (${a.structure.next_zone.above.space_pts} pts, ${a.structure.next_zone.above.room_vs_369})`
                    : "—"}
                  {" ↓ "}{a.structure.next_zone.below
                    ? `${a.structure.next_zone.below.zone_center} (${a.structure.next_zone.below.space_pts} pts, ${a.structure.next_zone.below.room_vs_369})`
                    : "—"}
                </p>
                <p className="mt-1 text-amber-200">
                  {es
                    ? "Junto a la Estrategia B, solo observación · ejecución solo tras aprobación del fundador + evidencia"
                    : "Beside Strategy B, observation only · execution only after founder approval + evidence"}
                </p>
              </div>)}
            <ul className="mt-1 text-amber-200">
              {a.a9_compliance.warnings.map((w) => (
                <li key={w.code}>{es ? w.es : w.en}</li>))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}
