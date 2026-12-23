import React, { useEffect, useRef, useState } from "react";
import axios from "axios";
import { createChart, createSeriesMarkers, CandlestickSeries, LineSeries, HistogramSeries, ColorType, LineStyle } from "lightweight-charts";
import { CHART_MATCH_COLORS, BUBBLE_LABEL, LEGEND, estimatedBubbles, chartFeedLabel, emaSeriesPoints } from "./chartMatch";
import { displayLineTitle, displaySignalMeta } from "./displaySignal";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// Shift epochs so the time axis reads in ET (lightweight-charts renders UTC)
const etOffsetSec = () => {
  const now = new Date();
  const et = new Date(now.toLocaleString("en-US", { timeZone: "America/New_York" }));
  const utc = new Date(now.toLocaleString("en-US", { timeZone: "UTC" }));
  return Math.round((et - utc) / 1000);
};

const LINE_DEFS = [
  { key: "entry_price", title: "ENTRY", color: "#007AFF", style: LineStyle.Solid, width: 2 },
  { key: "stop_loss", title: "STOP", color: "#FF3B30", style: LineStyle.Dashed, width: 1 },
  { key: "tp1", title: "TP1", color: "#34C759", style: LineStyle.Dashed, width: 1 },
  { key: "tp2", title: "TP2", color: "#34C759", style: LineStyle.Dotted, width: 1 },
];

/**
 * Native MNQ candle chart, TradingView chart-match (founder layout
 * Dec 19, 2026): red VWAP, white EMA21, blue EMA8, orange last-price line,
 * ESTIMATED volume bubbles (bar volume only — not BigTrades tick
 * prints), honest DELAYED/STALE feed label, no RSI / no EMA9.
 * Entry-row / 1m trigger levels: paper journal position first, else
 * active paper signal with TP1/TP2 labeled analytical.
 */
export const SignalChart = ({ interval = "1m", indicators, symbol = "MNQ", role = "entry" }) => {
  const holderRef = useRef(null);
  const chartRef = useRef(null);
  const seriesRef = useRef({});
  const priceLinesRef = useRef([]);
  const [signal, setSignal] = useState(null);
  const [position, setPosition] = useState(null);
  const [feed, setFeed] = useState("NO DATA");
  const markersRef = useRef(null);

  useEffect(() => {
    const el = holderRef.current;
    if (!el) return undefined;
    const chart = createChart(el, {
      autoSize: true,
      localization: { locale: "en-US" },
      layout: {
        background: { type: ColorType.Solid, color: "#0A0A0A" },
        textColor: "#71717a",
        fontSize: 10,
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: "rgba(255,255,255,0.04)" },
        horzLines: { color: "rgba(255,255,255,0.04)" },
      },
      timeScale: { timeVisible: true, secondsVisible: false, borderColor: "rgba(255,255,255,0.1)" },
      rightPriceScale: { borderColor: "rgba(255,255,255,0.1)" },
      crosshair: { horzLine: { labelBackgroundColor: "#182234" }, vertLine: { labelBackgroundColor: "#182234" } },
    });
    const candles = chart.addSeries(CandlestickSeries, {
      upColor: "#34C759", downColor: "#FF3B30",
      wickUpColor: "#34C759", wickDownColor: "#FF3B30",
      borderVisible: false,
      // Orange last-price line (founder TradingView layout).
      priceLineColor: CHART_MATCH_COLORS.price,
      priceLineWidth: 1,
      lastValueVisible: true,
    });
    const mkLine = (color) =>
      chart.addSeries(LineSeries, { color, lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    // Volume histogram pinned to the bottom of the pane (founder layout).
    const volume = chart.addSeries(HistogramSeries, {
      priceScaleId: "",
      priceLineVisible: false,
      lastValueVisible: false,
    });
    chart.priceScale("").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    seriesRef.current = { candles, ema21: mkLine(CHART_MATCH_COLORS.ema21), ema8: mkLine(CHART_MATCH_COLORS.ema8), vwap: mkLine(CHART_MATCH_COLORS.vwap), volume };
    markersRef.current = createSeriesMarkers(candles, []);
    chartRef.current = chart;
    return () => { chart.remove(); chartRef.current = null; };
  }, []);

  // Candles + indicator lines
  useEffect(() => {
    let stop = false;
    let first = true;
    const off = etOffsetSec();
    const shift = (rows) => rows.map((r) => ({ ...r, time: r.time + off }));
    const load = async () => {
      try {
        const { data } = await axios.get(`${API}/operator/candles`, { params: { timeframe: interval, count: 200, symbol } });
        // Never plot MNQ bars as ES if an older backend ignores symbol.
        if (data.symbol && data.symbol !== symbol) { setFeed(`${symbol} · NO DATA — backend returned ${data.symbol}`); return; }
        if (stop || !data.candles?.length || !seriesRef.current.candles) return;
        const shifted = shift(data.candles);
        seriesRef.current.candles.setData(shifted);
        seriesRef.current.ema21.setData(shift(data.ema21 || []));
        // Blue EMA8: backend series when served, else computed from
        // the same candles (identical SMA-seeded EMA) — never invented.
        seriesRef.current.ema8.setData(
          data.ema8?.length ? shift(data.ema8) : emaSeriesPoints(shifted, 8)
        );
        seriesRef.current.vwap.setData(shift(data.vwap || []));
        seriesRef.current.volume?.setData(
          shifted
            .filter((c) => typeof c.volume === "number")
            .map((c) => ({
              time: c.time,
              value: c.volume,
              color: c.close >= c.open ? "rgba(52,199,89,0.45)" : "rgba(255,59,48,0.45)",
            }))
        );
        // ESTIMATED volume bubbles from bar volume only (chartMatch.js).
        markersRef.current?.setMarkers(
          indicators?.bubbles === false ? [] : estimatedBubbles(shifted)
        );
        setFeed(chartFeedLabel(data));
        if (first) {
          chartRef.current?.timeScale().fitContent();
          first = false;
        }
      } catch (e) {
        console.error("[SignalChart] candles load failed:", e?.message || e);
      }
    };
    load();
    const t = setInterval(load, 20000);
    return () => { stop = true; clearInterval(t); };
  }, [interval, indicators?.bubbles, symbol]);

  // Indicator toggles (founder panel): VWAP / EMA21 / blue EMA8 / price
  useEffect(() => {
    const s = seriesRef.current;
    if (!s.candles) return;
    s.vwap?.applyOptions({ visible: indicators?.vwap !== false });
    s.ema21?.applyOptions({ visible: indicators?.ema21 !== false });
    s.ema8?.applyOptions({ visible: indicators?.ema8 !== false });
    s.candles.applyOptions({ priceLineVisible: indicators?.price !== false });
    s.volume?.applyOptions({ visible: indicators?.volume !== false });
  }, [indicators?.vwap, indicators?.ema21, indicators?.ema8, indicators?.price, indicators?.volume]);

  // Operational levels (entry row, MNQ only): live paper journal position
  // first (entry/stop/official TP), else the active paper signal
  // (TP1/TP2 analytical offsets, labeled). ES never inherits MNQ levels.
  useEffect(() => {
    if (symbol !== "MNQ" || (role !== "entry" && role !== "trigger")) { setSignal(null); setPosition(null); return undefined; }
    let stop = false;
    const load = async () => {
      try {
        const [{ data: st }, { data: act }] = await Promise.all([
          axios.get(`${API}/paper-bridge/status`),
          axios.get(`${API}/signals`, { params: { limit: 1, status: "active" } }),
        ]);
        if (stop) return;
        const pos = st?.paper?.position;
        setPosition(pos && pos.qty ? pos : null);
        setSignal(Array.isArray(act) ? (act[0] || null) : null);
      } catch { /* next poll retries */ }
    };
    load();
    const t = setInterval(load, 8000);
    return () => { stop = true; clearInterval(t); };
  }, [symbol, role]);

  // Draw / redraw the price lines
  useEffect(() => {
    const candles = seriesRef.current.candles;
    if (!candles) return;
    priceLinesRef.current.forEach((l) => candles.removePriceLine(l));
    priceLinesRef.current = [];
    if ((role !== "entry" && role !== "trigger") || symbol !== "MNQ") return;
    const levels = position ? {
      entry_price: position.avg_entry, stop_loss: position.sl_price,
      tp1: position.tp_price, tp2: signal?.tp2,
    } : signal;
    if (!levels) return;
    LINE_DEFS.forEach((d) => {
      const price = levels[d.key];
      if (typeof price !== "number" || !price) return;
      priceLinesRef.current.push(
        candles.createPriceLine({
          price,
          color: d.color,
          lineWidth: d.width,
          lineStyle: d.style,
          axisLabelVisible: true,
          title: position ? `${d.title}${d.key === "tp1" ? " OFFICIAL" : d.key === "tp2" ? " ANALYTICAL" : ""}` : displayLineTitle(d.key, signal),
        })
      );
    });
  }, [signal, position, symbol, role]);

  return (
    <div className="relative w-full h-full" data-testid={`signal-chart-${symbol}-${interval}`}>
      <div ref={holderRef} className="absolute inset-0" />
      <div className="absolute top-1.5 right-1.5 z-10 pointer-events-none select-none px-1.5 py-0.5 rounded-sm bg-black/70 border border-white/10" data-testid="chart-match-legend">
        <span className="flex flex-wrap items-center gap-1.5 text-[0.6rem] font-black tracking-widest">
          {LEGEND.en.map((l) => (
            <span key={l.key} style={{ color: l.color, opacity: indicators?.[l.key] === false ? 0.3 : 1 }}>
              — {l.label}{indicators?.[l.key] === false ? " OFF" : ""}
            </span>
          ))}
        </span>
        <span className="block text-[0.5rem] font-mono text-zinc-400" data-testid="chart-feed-label">
          {feed} · {BUBBLE_LABEL.en}
        </span>
      </div>
      {(role === "entry" || role === "trigger") && (
        <div className="absolute top-1.5 left-1.5 z-10 pointer-events-none select-none px-1.5 py-0.5 rounded-sm bg-black/70 border border-[#34C759]/40 max-w-[92%]" data-testid="operational-levels-badge">
          {symbol !== "MNQ" ? (
            <span className="block text-[0.55rem] font-black tracking-widest text-[#FFCC00]">AWAITING ES SIGNAL · ES PAPER NOT APPROVED · CHART OPERATIONAL</span>
          ) : position ? (
            <>
              <span className="block text-[0.55rem] font-black tracking-widest text-[#34C759]">PAPER POSITION · JOURNAL LEVELS · OPERATIONAL</span>
              <span className="block text-[0.55rem] font-black tracking-widest text-white">{position.side} {position.qty} MNQ @ {position.avg_entry} · STOP {position.sl_price} · TP {position.tp_price}</span>
            </>
          ) : signal ? (
            <>
              <span className="block text-[0.55rem] font-black tracking-widest text-[#34C759]">PAPER SIGNAL · OPERATIONAL · TP1/TP2 ANALYTICAL</span>
              <span className={`block text-[0.55rem] font-black tracking-widest ${signal.side === "long" ? "text-[#34C759]" : "text-[#FF3B30]"}`}>{signal.side?.toUpperCase()} {signal.entry_price} · {displaySignalMeta(signal)}</span>
            </>
          ) : (
            <span className="block text-[0.55rem] font-black tracking-widest text-zinc-300">AWAITING PAPER SIGNAL · OPERATIONAL · 1 MNQ $369/-$600</span>
          )}
        </div>
      )}
    </div>
  );
};

export default SignalChart;
