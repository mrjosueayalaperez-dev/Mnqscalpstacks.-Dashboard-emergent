import React, { useState } from "react";
import SignalChart from "./SignalChart";
import { sixChartLayout } from "./sixChartLayout";

/** Six charts: THREE top (indicators) / THREE bottom (entry/stop/TP1/TP2),
 * always three-across at every width (founder Dec 23: "top only two
 * visible need three top three bottom"). Explicit rows + min-w-0 so the
 * third chart can never clip or stack away. Both rows native/operational:
 * ES = delayed Yahoo ES=F candles, MNQ = delayed supplied tape with live
 * paper levels on the entry row. No proxy embeds. Paper only. */
export default function SixChartGrid({ indicators }) {
  // v2 key: old saved MNQ-top put display-only ES on the bottom row.
  const [top, setTop] = useState(() => localStorage.getItem("six_chart_top_v2") || "ES");
  const layout = sixChartLayout(top);
  const swap = () => { const next = top === "MNQ" ? "ES" : "MNQ"; setTop(next); localStorage.setItem("six_chart_top_v2", next); };
  const renderRow = (cells, rowId) => (
    <div className="grid grid-cols-3 w-full" data-testid={rowId}>
      {cells.map((c) => (
        <div key={`${c.instrument}-${c.tf}-${c.role}`}
          className="relative min-w-0 w-full h-[230px] sm:h-[280px] lg:h-[320px] bg-[#0A0A0A] border-b border-r border-white/10 overflow-hidden"
          data-testid={`six-chart-${c.instrument}-${c.tf}`}>
          <SignalChart interval={c.tf} indicators={indicators} symbol={c.instrument} role={c.role} />
          <div className="absolute bottom-8 left-1 z-10 pointer-events-none px-1 py-0.5 rounded-sm bg-black/70 border border-white/10 max-w-[96%]">
            <span className="text-[0.55rem] font-black tracking-widest text-[#007AFF]">{c.instrument} · {c.label} · {c.role.toUpperCase()}</span>
            <span className="hidden sm:block text-[0.5rem] font-mono text-zinc-400">{c.feed}</span>
          </div>
        </div>
      ))}
    </div>
  );
  return (
    <div data-testid="six-chart-grid">
      <div className="flex items-center justify-between gap-2 px-3 py-2 border-b border-white/10 bg-black/60">
        <span className="text-[0.65rem] font-black tracking-[0.2em] text-white">
          SIX CHARTS · {layout.top} TOP ×3 (INDICATORS) · {layout.bottom} BOTTOM ×3 (ENTRY/STOP/TP1/TP2 · OPERATIONAL · 1m TRIGGER ×2)
        </span>
        <button type="button" onClick={swap} data-testid="six-chart-swap"
          className="shrink-0 px-2.5 py-1.5 rounded-sm bg-[#007AFF] text-white text-[0.65rem] font-mono font-bold">
          ⇄ SWAP {layout.bottom} TOP
        </button>
      </div>
      {renderRow(layout.topCells, "six-chart-top-row")}
      {renderRow(layout.bottomCells, "six-chart-bottom-row")}
    </div>
  );
}
