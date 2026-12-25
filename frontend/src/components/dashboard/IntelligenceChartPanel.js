import React, { useEffect, useMemo, useState } from "react";
import { analyzeOrb } from "./orbZone";
import { analyzeMeanReversion } from "./meanReversion";
import { buildChartModel } from "./intelligenceChart";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const W = 920, H = 430, PADL = 8, PADR = 92, PADT = 34, PADB = 22;

/** Visual Intelligence Chart box (Dec 25, 2026) — screenshot-style:
 * candles (delayed, labeled), shaded 9:30-9:45 opening range + zones,
 * support/resistance, trendlines, mid-zone break marker, entry/stop/TP
 * box, mean-reversion stretch, CHOPPY regime label. MNQ/ES toggle.
 * Paper observe-only, DISPLAY-ONLY: cannot place orders, Strategy B
 * and $369/-$600 untouched. */
export default function IntelligenceChartPanel() {
  const [symbol, setSymbol] = useState("MNQ");
  const [lang, setLang] = useState("en");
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

  const m = useMemo(() => buildChartModel(candles,
    analyzeOrb(candles, symbol), analyzeMeanReversion(candles, symbol),
    { symbol }), [candles, symbol]);
  const es = lang === "es";
  const t = es
    ? { title: "GRÁFICO DE INTELIGENCIA · SOLO OBSERVAR",
        delayed: "RETRASADO — no CME en vivo · SOLO VISUAL",
        empty: "Esperando velas retrasadas…", or: "Rango apertura 9:30–9:45 ET",
        mid: "MEDIO", entry: "ENTRADA", stop: "STOP" }
    : { title: "INTELLIGENCE CHART · OBSERVE-ONLY",
        delayed: "DELAYED — not live CME · DISPLAY-ONLY",
        empty: "Waiting for delayed candles…", or: "Opening range 9:30–9:45 ET",
        mid: "MID", entry: "ENTRY", stop: "STOP" };

  const x = (time) => PADL + (W - PADL - PADR) *
    (m.t1 > m.t0 ? (time - m.t0) / (m.t1 - m.t0) : 0.5);
  const y = (p) => PADT + (H - PADT - PADB) *
    (1 - (p - m.price_lo) / Math.max(m.price_hi - m.price_lo, 1e-9));
  const bw = m.bars.length
    ? Math.max(1.5, (W - PADL - PADR) / m.bars.length * 0.62) : 3;
  const or = m.opening_range, plan = m.plan_box;
  const line = (p, color, dash, label) => (
    <g key={label}>
      <line x1={PADL} x2={W - PADR} y1={y(p)} y2={y(p)} stroke={color}
        strokeWidth="1" strokeDasharray={dash || "none"} opacity="0.85" />
      <text x={W - PADR + 5} y={y(p) + 3} fill={color} fontSize="11">{label} {p}</text>
    </g>);

  return (
    <div className="border border-white/10 bg-black/60 p-3 text-white">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-bold tracking-widest">{t.title}</h3>
        <div className="flex gap-2 text-xs">
          {["MNQ", "ES"].map((s) => (
            <button key={s} onClick={() => setSymbol(s)}
              className={symbol === s ? "bg-white text-black px-2 py-0.5 font-bold"
                : "border border-white/30 px-2 py-0.5"}>{s}</button>))}
          <button className="underline px-1"
            onClick={() => setLang(es ? "en" : "es")}>{es ? "EN" : "ES"}</button>
        </div>
      </div>
      <p className="mt-1 text-[11px] text-amber-300">{t.delayed}
        {m.stretch ? ` · ${es ? m.stretch.label_es : m.stretch.label_en}` : ""}
        {plan && !plan.within_369_display ? " · ⚠ OVER $369" : ""}</p>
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
          {/* markers: mid-zone break + breaks/retest */}
          {m.markers.map((mk, i) => (
            <g key={i}>
              <circle cx={x(mk.time)} cy={y(mk.price)} r="6" fill="#facc15"
                stroke="#000" strokeWidth="1.5" />
              <text x={x(mk.time) + 8} y={y(mk.price) - 8} fill="#facc15"
                fontSize="11" fontWeight="bold">
                {es ? mk.label_es : mk.label_en}</text>
            </g>))}
          {/* big regime label, screenshot style */}
          <text x={W / 2} y={PADT + 26} textAnchor="middle" fill="#ffffff"
            fontSize="34" fontWeight="900" opacity="0.92">
            {es ? m.regime.label_es : m.regime.label_en}</text>
          <text x={PADL} y={18} fill="#e2e8f0" fontSize="13" fontWeight="bold">
            {symbol} · {m.state} · {t.or} · {t.delayed}</text>
        </svg>)}
    </div>);
}
