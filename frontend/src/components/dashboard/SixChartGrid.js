import React, { useState } from "react";
import SignalChart from "./SignalChart";
import { sixChartLayout } from "./sixChartLayout";
import { buildTvEmbedUrl } from "@/lib/tvEmbedUrl";

/** Six-chart vision (founder Dec 23, 2026): top row indicators, bottom
 * row entry/stop/TP1/TP2, MNQ<->ES switchable. MNQ = native delayed
 * supplied tape with live signal levels; ES = SPX500 CFD proxy embed
 * (labeled, not ES futures) — ES entry levels await an ES signal feed,
 * never copied from MNQ. Paper only. */
export default function SixChartGrid({ indicators }) {
  const [top, setTop] = useState(() => localStorage.getItem("six_chart_top") || "MNQ");
  const layout = sixChartLayout(top);
  const swap = () => { const next = top === "MNQ" ? "ES" : "MNQ"; setTop(next); localStorage.setItem("six_chart_top", next); };
  return (
    <div data-testid="six-chart-grid">
      <div className="flex items-center justify-between px-3 py-2 border-b border-white/10 bg-black/60">
        <span className="text-[0.65rem] font-black tracking-[0.2em] text-white">
          SIX CHARTS · {layout.top} TOP (INDICATORS) · {layout.bottom} BOTTOM (ENTRY/STOP/TP1/TP2)
        </span>
        <button type="button" onClick={swap} data-testid="six-chart-swap"
          className="px-2.5 py-1.5 rounded-sm bg-[#007AFF] text-white text-[0.65rem] font-mono font-bold">
          ⇄ SWAP {layout.bottom} TOP
        </button>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-3">
        {layout.cells.map((c) => (
          <div key={`${c.instrument}-${c.tf}-${c.role}`} className="relative w-full h-[300px] md:h-[340px] bg-[#0A0A0A] border-b lg:border-r border-white/10"
            data-testid={`six-chart-${c.instrument}-${c.tf}`}>
            {c.native ? (
              <SignalChart interval={c.tf} indicators={indicators} />
            ) : (
              <iframe title={`${c.instrument} ${c.label} proxy`} src={buildTvEmbedUrl({ interval: c.tv, indicators })}
                className="absolute inset-0 w-full h-full" frameBorder="0" allowFullScreen />
            )}
            <div className="absolute bottom-8 left-2 z-10 pointer-events-none px-1.5 py-0.5 rounded-sm bg-black/70 border border-white/10">
              <span className="text-[0.55rem] font-black tracking-widest text-[#007AFF]">{c.instrument} · {c.label} · {c.role.toUpperCase()}</span>
              <span className="block text-[0.5rem] font-mono text-zinc-400">{c.feed}{c.role === "entry" && !c.native ? " · entry levels await ES signal" : ""}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
