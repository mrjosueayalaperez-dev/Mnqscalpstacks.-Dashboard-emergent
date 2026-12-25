import React, { useEffect, useMemo, useState } from "react";
import { analyzeOrb } from "./orbZone";
import { analyzeMeanReversion } from "./meanReversion";
import { buildChartModel, layoutLabels } from "./intelligenceChart";
import { analyzeVwapBands } from "./vwapBands";
import { DUAL_CHART_SYMBOLS } from "./dualChartLayout";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const W = 920, H = 360, PADL = 8, PADR = 92, PADT = 34, PADB = 22;

/** Visual Intelligence Chart box (Dec 25, 2026) — screenshot-style:
 * candles (delayed, labeled), shaded 9:30-9:45 opening range + zones,
 * support/resistance, trendlines, mid-zone break marker, entry/stop/TP
 * box, mean-reversion stretch, regime label. MNQ top + ES directly
 * below SIMULTANEOUSLY (founder Dec 25: no toggle), each with own
 * flowing green/yellow bands, BALANCE/regime/zones.
 * Paper observe-only, DISPLAY-ONLY: cannot place orders, Strategy B
 * and $369/-$600 untouched. */
function SymbolChart({ symbol, lang }) {
  const [candles, setCandles] = useState([]);
  useEffect(() => {
    let alive = true, inFlight = false;
    const poll = async () => {
      if (inFlight) return; inFlight = true;
      try {
        const r = await fetch(
          `${API}/operator/candles?timeframe=1m&count=900&symbol=${symbol}`);
        if (r.ok) { const d = await r.json();
          if (alive) setCandles(d.candles || []); }
      } catch (e) { /* failure-isolated */ } finally { inFlight = false; }
    };
    poll(); const id = setInterval(poll, 60000);
    return () => { alive = false; clearInterval(id); };
  }, [symbol]);

  const vb = useMemo(() => analyzeVwapBands(candles, symbol),
    [candles, symbol]);
  const m = useMemo(() => buildChartModel(candles,
    analyzeOrb(candles, symbol), analyzeMeanReversion(candles, symbol),
    { symbol, vwapBands: vb.bands }), [candles, symbol, vb]);
  const es = lang === "es";
  const t = es
    ? { title: `${symbol} · GRÁFICO DE INTELIGENCIA · SOLO OBSERVAR`,
        delayed: "RETRASADO — no CME en vivo · SOLO VISUAL",
        empty: "Esperando velas retrasadas…", or: "Rango apertura 9:30–9:45 ET",
        mid: "MEDIO", entry: "ENTRADA", stop: "STOP" }
    : { title: `${symbol} · INTELLIGENCE CHART · OBSERVE-ONLY`,
        delayed: "DELAYED — not live CME · DISPLAY-ONLY",
        empty: "Waiting for delayed candles…", or: "Opening range 9:30–9:45 ET",
        mid: "MID", entry: "ENTRY", stop: "STOP" };

  const x = (time) => PADL + (W - PADL - PADR) *
    (m.t1 > m.t0 ? (time - m.t0) / (m.t1 - m.t0) : 0.5);
  const yRaw = (p) => PADT + (H - PADT - PADB) *
    (1 - (p - m.price_lo) / Math.max(m.price_hi - m.price_lo, 1e-9));
  // Clamp: far TP2/stop render at chart edge with off-chart arrow,
  // never compressing candles (domain capped in model).
  const y = (p) => Math.min(H - PADB, Math.max(PADT, yRaw(p)));
  const bw = m.bars.length
    ? Math.max(1.5, (W - PADL - PADR) / m.bars.length * 0.62) : 3;
  const or = m.opening_range, plan = m.plan_box;
  // Right-axis labels de-collided (Dec 25 defect: ENTRY/BAL/MID/STOP
  // overlapped). Lines stay at true price; text moves with leader tick.
  const labelItems = [];
  const line = (p, color, dash, label) => {
    if (!Number.isFinite(p)) return null;
    const off = p > m.price_hi ? " ↑" : p < m.price_lo ? " ↓" : "";
    labelItems.push({ y: y(p), color, text: `${label} ${p}${off}` });
    return (<line key={label} x1={PADL} x2={W - PADR} y1={y(p)} y2={y(p)}
      stroke={color} strokeWidth="1" strokeDasharray={dash || "none"}
      opacity="0.85" />);
  };
  const renderLabels = () => layoutLabels(labelItems, PADT + 4, H - PADB)
    .map((i, k) => (<g key={k}>
      {i.moved && <line x1={W - PADR} x2={W - PADR + 4} y1={i.y}
        y2={i.label_y} stroke={i.color} strokeWidth="1" opacity="0.7" />}
      <text x={W - PADR + 5} y={i.label_y + 3} fill={i.color}
        fontSize="11">{i.text}</text></g>));

  return (
    <div data-symbol={symbol} className="border border-white/10 bg-black/60 p-3 text-white">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-bold tracking-widest">{t.title}</h3>
        <span className="text-xs font-bold">{symbol}</span>
      </div>
      <p className="mt-1 text-[11px] text-amber-300">{t.delayed}
        {m.stretch ? ` · ${es ? m.stretch.label_es : m.stretch.label_en}` : ""}
        {plan && !plan.within_369_display ? " · ⚠ OVER $369" : ""}
        {m.conflict ? ` · ${es ? m.conflict.label_es : m.conflict.label_en}` : ""}</p>
      {!m.bars.length
        ? <p className="mt-2 text-xs text-zinc-400">{t.empty}</p>
        : (
        <svg viewBox={`0 0 ${W} ${H}`} className="mt-2 w-full" role="img"
          aria-label={`${symbol} intelligence chart, delayed, display-only`}>
          <rect x="0" y="0" width={W} height={H} fill="#0a0f1e" />
          {/* shaded opening range */}
          {or && <rect x={PADL} width={W - PADL - PADR} y={y(or.high)}
            height={Math.max(y(or.low) - y(or.high), 1)}
            fill="#2563eb" opacity="0.16" />}
          {/* support/resistance zones shaded */}
          {m.zones.map((z, i) => (
            <rect key={i} x={PADL} width={W - PADL - PADR}
              y={y(Math.max(z.high, z.center))}
              height={Math.max(y(Math.min(z.low, z.center)) -
                y(Math.max(z.high, z.center)), 2)}
              fill={z.kind === "RESISTANCE" ? "#ef4444" : "#22c55e"}
              opacity="0.13" />))}
          {/* entry/stop/TP box (right side, like screenshots) */}
          {plan && <>
            <rect x={W - PADR - 150} width="150"
              y={y(Math.max(plan.entry, plan.tp2))}
              height={Math.max(Math.abs(y(plan.tp2) - y(plan.entry)), 1)}
              fill="#22c55e" opacity="0.20" />
            <rect x={W - PADR - 150} width="150"
              y={y(Math.max(plan.entry, plan.stop))}
              height={Math.max(Math.abs(y(plan.stop) - y(plan.entry)), 1)}
              fill="#ef4444" opacity="0.22" />
          </>}
          {/* VWAP bands FLOW per candle (rolling 60): GREEN inner ±1sd, YELLOW outer — paths slope with price, not static levels */}
          {(vb.display_series || vb.series).length > 1 && (() => {
            const pts = (vb.display_series || vb.series).filter((s) => s.time >= m.t0 && s.time <= m.t1);
            if (pts.length < 2) return null;
            const poly = (hiKey, loKey, fill, op) => (
              <polygon key={hiKey + loKey} fill={fill} opacity={op}
                points={pts.map((s) => `${x(s.time)},${y(s[hiKey])}`).join(" ") +
                  " " + [...pts].reverse()
                    .map((s) => `${x(s.time)},${y(s[loKey])}`).join(" ")} />);
            const path = (key, color, wdt) => (
              <polyline key={key} fill="none" stroke={color} strokeWidth={wdt}
                opacity="0.95"
                points={pts.map((s) => `${x(s.time)},${y(s[key])}`).join(" ")} />);
            return (<g>
              {poly("upper3", "upper2", "#facc15", 0.16)}
              {poly("lower2", "lower3", "#facc15", 0.16)}
              {poly("upper2", "upper1", "#eab308", 0.32)}
              {poly("lower1", "lower2", "#eab308", 0.32)}
              {poly("upper1", "lower1", "#22c55e", 0.30)}
              {path("upper2", "#facc15", 1.4)}{path("lower2", "#facc15", 1.4)}
              {path("upper1", "#22c55e", 1.4)}{path("lower1", "#22c55e", 1.4)}
              {path("upper3", "#f59e0b", 1)}{path("lower3", "#f59e0b", 1)}
              {path("vwap", "#ffffff", 1.8)}
            </g>);
          })()}
          {/* candles */}
          {m.bars.map((b, i) => {
            const up = b.close >= b.open, c = up ? "#22c55e" : "#ef4444";
            return <g key={i}>
              <line x1={x(b.time)} x2={x(b.time)} y1={y(b.high)} y2={y(b.low)}
                stroke={c} strokeWidth="1" />
              <rect x={x(b.time) - bw / 2} width={bw}
                y={y(Math.max(b.open, b.close))}
                height={Math.max(Math.abs(y(b.open) - y(b.close)), 1)}
                fill={c} /></g>;
          })}
          {/* trendlines */}
          {m.trendlines.map((tl, i) => tl.points.length >= 2 && (
            <line key={i} x1={x(tl.points[0].time)} y1={y(tl.points[0].price)}
              x2={x(m.t1)} y2={y(tl.level_now)}
              stroke={tl.broken ? "#f59e0b" : "#e2e8f0"} strokeWidth="1.4"
              strokeDasharray="5 3" opacity="0.9" />))}
          {or && line(or.high, "#60a5fa", null, "OR-H")}
          {or && line(or.low, "#60a5fa", null, "OR-L")}
          {or && line(or.mid, "#facc15", "4 3", t.mid)}
          {m.stretch && line(m.stretch.balance_mid, "#c084fc", "2 3", "BAL")}
          {plan && line(plan.entry, "#ffffff", null, t.entry)}
          {plan && line(plan.stop, "#ef4444", null, t.stop)}
          {plan && line(plan.tp1, "#4ade80", "4 3", "TP1")}
          {plan && line(plan.tp2, "#22c55e", null, "TP2")}
          {renderLabels()}
          {/* markers: mid-zone break + breaks/retest */}
          {m.markers.map((mk, i) => (
            <g key={i}>
              <circle cx={x(mk.time)} cy={y(mk.price)} r="6" fill="#facc15"
                stroke="#000" strokeWidth="1.5" />
              <text x={Math.min(x(mk.time) + 8, W - PADR - 130)}
                y={Math.max(y(mk.price) - 8, PADT + 12)} fill="#facc15"
                fontSize="11" fontWeight="bold">
                {es ? mk.label_es : mk.label_en}</text>
            </g>))}
          {/* big regime label, screenshot style */}
          <text x={W / 2} y={PADT + 26} textAnchor="middle" fill="#ffffff"
            fontSize="34" fontWeight="900" opacity="0.92">
            {es ? m.regime.label_es : m.regime.label_en}</text>
          <text x={PADL} y={18} fill="#e2e8f0" fontSize="13" fontWeight="bold">
            {symbol} · {m.conflict ? (es ? "ESPERAR — CONFLICTO" : "WAIT — CONFLICT") : m.state} · {t.or} · {t.delayed}</text>
        </svg>)}
      {vb.bands && <p className="mt-1 text-[11px]">
        <span className="text-white font-bold">{vb.kind} {vb.bands.vwap}</span>
        <span className="text-green-400"> · +1σ {vb.bands.upper1} / −1σ {vb.bands.lower1}</span>
        <span className="text-yellow-300"> · +2σ {vb.bands.upper2} / −2σ {vb.bands.lower2}
          · +3σ {vb.bands.upper3} / −3σ {vb.bands.lower3}</span>
        <span className="text-zinc-300"> · {es ? vb.label_es : vb.label_en}
          {" "}· z {vb.z_score} · {vb.zone} · {t.delayed}</span></p>}
    </div>);
}

/** Founder request Dec 25, 2026: MNQ chart, ES chart right below it,
 * both visible at once with balance/regime — no MNQ/ES toggle. */
export default function IntelligenceChartPanel() {
  const [lang, setLang] = useState("en");
  const es = lang === "es";
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between text-white">
        <h3 className="text-sm font-bold tracking-widest">
          {es ? "MNQ + ES · SOLO OBSERVAR" : "MNQ + ES · OBSERVE-ONLY"}</h3>
        <button className="underline px-1 text-xs"
          onClick={() => setLang(es ? "en" : "es")}>{es ? "EN" : "ES"}</button>
      </div>
      {DUAL_CHART_SYMBOLS.map((symbol) => (
        <SymbolChart key={symbol} symbol={symbol} lang={lang} />))}
    </div>);
}
