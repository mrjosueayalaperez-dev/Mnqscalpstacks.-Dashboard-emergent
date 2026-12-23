import React, { useState } from "react";
import { CHART_CATALOG, INDICATOR_TEACH, TIMEFRAME_RELATIONSHIP, teachChart, teachIndicator } from "./chartIntelligence";

/**
 * TEACH mode for every chart (founder Dec 23, 2026): student selects a
 * chart or indicator; Teacher explains what it is, what supplied data
 * shows, why it matters, agent observations (only if supplied), and
 * Strategy B confirm/reject/withhold. Missing feeds are named.
 * Paper only — this panel cannot trade.
 */
export default function ChartTeachPanel({ tick, agents, gates, connected }) {
  const [lang, setLang] = useState("en");
  const [chartId, setChartId] = useState("main-es");
  const [indicator, setIndicator] = useState(null);
  const ctx = {
    price: tick?.price, ema8: tick?.ema8, ema21: tick?.ema21, vwap: tick?.vwap,
    timestamp: tick?.timestamp || tick?.ts || tick?.updated_at,
    ageSeconds: tick?.age_seconds, agents, gates, connected,
  };
  const teach = teachChart(chartId, ctx, lang);
  const ind = indicator ? teachIndicator(indicator, ctx, lang) : null;
  const btn = (active) =>
    `px-2 py-1.5 rounded-sm border text-[0.65rem] font-mono font-bold tracking-wider ${
      active ? "bg-[#007AFF] text-white border-[#007AFF]" : "bg-white/5 text-zinc-300 border-white/15 hover:bg-white/10"}`;
  return (
    <div className="border-b border-white/10 bg-black/50 px-3 py-3" data-testid="chart-teach-panel">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-black tracking-[0.2em] text-[#34C759]">🎓 TEACH · CHART INTELLIGENCE</span>
        <button type="button" className={btn(lang === "en")} onClick={() => setLang("en")} data-testid="teach-lang-en">EN</button>
        <button type="button" className={btn(lang === "es")} onClick={() => setLang("es")} data-testid="teach-lang-es">ES</button>
        <span className="text-[0.6rem] font-mono text-[#FFCC00]">PAPER ONLY · proxy/delayed never labeled real-time CME</span>
      </div>
      <div className="mt-2 flex flex-wrap gap-1.5" data-testid="teach-chart-buttons">
        {CHART_CATALOG.map((c) => (
          <button key={c.id} type="button" className={btn(chartId === c.id)}
            onClick={() => setChartId(c.id)} data-testid={`teach-chart-${c.id}`}>
            {c.title[lang]}
          </button>
        ))}
      </div>
      <div className="mt-2 flex flex-wrap gap-1.5" data-testid="teach-indicator-buttons">
        {Object.keys(INDICATOR_TEACH).map((k) => (
          <button key={k} type="button" className={btn(indicator === k)}
            onClick={() => setIndicator(indicator === k ? null : k)} data-testid={`teach-ind-${k}`}>
            {k.toUpperCase()}
          </button>
        ))}
      </div>
      {teach && (
        <div className="mt-3 space-y-1.5 text-[0.72rem] leading-relaxed text-zinc-200" data-testid="teach-output">
          <p className="font-mono text-[0.65rem] text-[#FFCC00]" data-testid="teach-freshness">{teach.freshness}</p>
          <p><b className="text-white">{lang === "es" ? "Qué es" : "What"}:</b> {teach.what}</p>
          <p><b className="text-white">{lang === "es" ? "Datos actuales" : "Current data"}:</b> {teach.current}</p>
          <p><b className="text-white">{lang === "es" ? "Por qué importa" : "Why it matters"}:</b> {teach.why}</p>
          <p><b className="text-white">{lang === "es" ? "Agentes" : "Agents"}:</b> {teach.agents}</p>
          <p data-testid="teach-verdict"><b className="text-white">Strategy B:</b> {teach.verdict}</p>
          <p className="font-mono text-[0.65rem] text-zinc-400" data-testid="teach-missing">
            {lang === "es" ? "Fuentes faltantes" : "Missing feeds"}: {teach.missingFeeds.join(" · ") || "none"}
          </p>
          <p className="text-zinc-400">{TIMEFRAME_RELATIONSHIP[lang]}</p>
        </div>
      )}
      {ind && (
        <p className="mt-2 text-[0.72rem] text-zinc-200" data-testid="teach-indicator-output">
          <b className="text-white">{ind.key.toUpperCase()}:</b> {ind.text}
          {ind.missingFeed ? ` (${lang === "es" ? "falta" : "missing"}: ${ind.missingFeed})` : ""}
        </p>
      )}
    </div>
  );
}
