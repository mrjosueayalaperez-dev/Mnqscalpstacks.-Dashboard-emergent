import React, { useEffect, useMemo, useRef, useState } from "react";
import axios from "axios";
import { Radio } from "lucide-react";
import { buildDomLadder, groupTapeEvents, sessionizeBars, computeLines, lineRead } from "./domLadder";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const fmtP = (v) => (typeof v === "number" ? v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "—");
const fmtV = (v) => (v >= 1000 ? `${(v / 1000).toFixed(1)}k` : Math.round(v).toString());

// Buy fraction estimate: where the close landed inside the bar's range
const buyFrac = (c) => {
  const range = c.high - c.low;
  if (range <= 0) return c.close >= c.open ? 1 : 0;
  return (c.close - c.low) / range;
};

export const enrich = (candles) =>
  candles.map((c) => {
    const f = buyFrac(c);
    const buy = c.volume * f;
    const sell = c.volume - buy;
    return { ...c, buy, sell, delta: buy - sell };
  });

// ---------- DELTA ----------
const DeltaView = ({ candles }) => {
  const bars = candles.slice(-40);
  const maxAbs = Math.max(1, ...bars.map((b) => Math.abs(b.delta)));
  let cum = 0;
  const cumSeries = bars.map((b) => (cum += b.delta));
  const cumMax = Math.max(1, ...cumSeries.map(Math.abs));
  const totalDelta = cumSeries[cumSeries.length - 1] || 0;
  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <span className="text-[0.6rem] font-mono text-zinc-500">PER-BAR DELTA (1m × {bars.length})</span>
        <span className={`text-xs font-mono font-bold ${totalDelta >= 0 ? "text-[#34C759]" : "text-[#FF3B30]"}`} data-testid="delta-cumulative">
          CUM Δ {totalDelta >= 0 ? "+" : ""}{fmtV(totalDelta)}
        </span>
      </div>
      <div className="relative h-40 flex items-center gap-[2px]">
        <div className="absolute inset-x-0 top-1/2 border-t border-white/10" />
        {bars.map((b, i) => {
          const h = Math.max(2, (Math.abs(b.delta) / maxAbs) * 72);
          const up = b.delta >= 0;
          return (
            <div key={b.time} className="relative flex-1 h-full">
              <div
                className={`absolute left-0 right-0 ${up ? "bg-[#34C759]" : "bg-[#FF3B30]"} rounded-[1px] opacity-80`}
                style={up ? { bottom: "50%", height: `${h}px` } : { top: "50%", height: `${h}px` }}
              />
              <div
                className="absolute w-1 h-1 rounded-full bg-[#007AFF] left-1/2 -translate-x-1/2"
                style={{ top: `${50 - (cumSeries[i] / cumMax) * 45}%` }}
              />
            </div>
          );
        })}
      </div>
      <p className="mt-1 text-[0.55rem] text-zinc-600">Green/red = bar delta · blue dots = cumulative delta path</p>
    </div>
  );
};

// ---------- VOLUME PROFILE ----------
const VolumeProfileView = ({ candles, lastClose }) => {
  const { rows, maxVol, pocIdx } = useMemo(() => {
    const lo = Math.min(...candles.map((c) => c.low));
    const hi = Math.max(...candles.map((c) => c.high));
    const N = 22;
    const step = (hi - lo) / N || 1;
    const buckets = Array.from({ length: N }, (_, i) => ({ price: hi - step * (i + 0.5), buy: 0, sell: 0 }));
    candles.forEach((c) => {
      const f = buyFrac(c);
      const first = Math.max(0, Math.min(N - 1, Math.floor((hi - c.high) / step)));
      const last = Math.max(0, Math.min(N - 1, Math.floor((hi - c.low) / step)));
      const span = last - first + 1;
      for (let i = first; i <= last; i++) {
        buckets[i].buy += (c.volume * f) / span;
        buckets[i].sell += (c.volume * (1 - f)) / span;
      }
    });
    const vols = buckets.map((b) => b.buy + b.sell);
    return { rows: buckets, maxVol: Math.max(1, ...vols), pocIdx: vols.indexOf(Math.max(...vols)) };
  }, [candles]);

  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <span className="text-[0.6rem] font-mono text-zinc-500">VOLUME AT PRICE (1m × {candles.length})</span>
        <span className="text-[0.6rem] font-mono text-[#FFCC00]" data-testid="vp-poc">POC {fmtP(rows[pocIdx]?.price)}</span>
      </div>
      <div className="space-y-[2px]">
        {rows.map((r, i) => {
          const total = r.buy + r.sell;
          const w = (total / maxVol) * 100;
          const isPoc = i === pocIdx;
          const isCur = lastClose >= r.price - Math.abs(rows[0].price - rows[1].price) / 2 && lastClose < r.price + Math.abs(rows[0].price - rows[1].price) / 2;
          return (
            <div key={r.price} className={`flex items-center gap-2 ${isPoc ? "bg-[#FFCC00]/5" : ""}`}>
              <span className={`w-16 shrink-0 text-right text-[0.55rem] font-mono ${isCur ? "text-[#007AFF] font-bold" : isPoc ? "text-[#FFCC00]" : "text-zinc-500"}`}>
                {fmtP(r.price)}
              </span>
              <div className="flex-1 h-2.5 flex rounded-[1px] overflow-hidden bg-white/[0.03]">
                <div className="bg-[#34C759]/70" style={{ width: `${(r.buy / total || 0) * w}%` }} />
                <div className="bg-[#FF3B30]/70" style={{ width: `${(r.sell / total || 0) * w}%` }} />
              </div>
              <span className="w-10 shrink-0 text-[0.5rem] font-mono text-zinc-600">{fmtV(total)}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
};

// ---------- FOOTPRINT ----------
const FootprintView = ({ candles }) => {
  const cols = candles.slice(-8);
  return (
    <div>
      <span className="block text-[0.6rem] font-mono text-zinc-500 mb-2">SELL × BUY PER PRICE CELL (last {cols.length} bars)</span>
      <div className="flex gap-1.5 overflow-x-auto pb-1">
        {cols.map((c) => {
          const f = buyFrac(c);
          const cells = 5;
          const step = (c.high - c.low) / cells || 0.25;
          const rows = Array.from({ length: cells }, (_, i) => {
            const cellTop = c.high - step * i;
            // weight volume toward the close location
            const closeCell = Math.max(0, Math.min(cells - 1, Math.floor((c.high - c.close) / step)));
            const weight = 1 + (i === closeCell ? 1.5 : 0);
            return { price: cellTop - step / 2, weight };
          });
          const wSum = rows.reduce((s, r) => s + r.weight, 0);
          const up = c.close >= c.open;
          return (
            <div key={c.time} className="shrink-0 w-[76px]">
              <div className={`text-center text-[0.5rem] font-mono mb-1 ${up ? "text-[#34C759]" : "text-[#FF3B30]"}`}>
                {new Date(c.time * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
              </div>
              <div className="space-y-[2px]">
                {rows.map((r) => {
                  const vol = (c.volume * r.weight) / wSum;
                  const buy = Math.round(vol * f);
                  const sell = Math.round(vol - buy);
                  const dom = buy > sell;
                  return (
                    <div
                      key={r.price}
                      className={`px-1 py-[3px] rounded-[1px] text-center text-[0.5rem] font-mono border ${
                        dom ? "bg-[#34C759]/10 border-[#34C759]/25 text-[#34C759]" : "bg-[#FF3B30]/10 border-[#FF3B30]/25 text-[#FF3B30]"
                      }`}
                    >
                      <span className="text-[#FF3B30]/90">{fmtV(sell)}</span>
                      <span className="text-zinc-600 mx-0.5">×</span>
                      <span className="text-[#34C759]/90">{fmtV(buy)}</span>
                    </div>
                  );
                })}
              </div>
              <div className={`text-center text-[0.5rem] font-mono mt-1 ${c.delta >= 0 ? "text-[#34C759]" : "text-[#FF3B30]"}`}>
                Δ {c.delta >= 0 ? "+" : ""}{fmtV(c.delta)}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

// ---------- DOM (TAPE LADDER) ----------
const LINE_SHORT = { range_high: "RH", range_low: "RL", swing_high: "SH", swing_low: "SL" };
const LINE_NAME = { range_high: "RANGE HIGH", range_low: "RANGE LOW", swing_high: "SWING HIGH", swing_low: "SWING LOW" };
const POSITION_TEXT = {
  ABOVE_SWING_HIGH: "ABOVE SWING HIGH",
  ABOVE_RANGE_HIGH: "ABOVE RANGE — BELOW SWING",
  INSIDE_RANGE: "INSIDE RANGE",
  BELOW_RANGE_LOW: "BELOW RANGE — ABOVE SWING",
  BELOW_SWING_LOW: "BELOW SWING LOW",
  UNKNOWN: "",
};
const TREND_GLYPH = { building: "▲", fading: "▼", steady: "•", none: "" };
const RECENT_BARS = 10;

export const DomView = ({ candles, lastClose, lines, compact = false }) => {
  const ladder = useMemo(
    () => buildDomLadder(candles, { lines, recentBars: RECENT_BARS }),
    [candles, lines]
  );
  const events = useMemo(() => groupTapeEvents(candles).slice(-5).reverse(), [candles]);
  const read = useMemo(
    () => lineRead(lines, lastClose, Math.max(ladder.step / 2, 0.25)),
    [lines, lastClose, ladder.step]
  );
  const currentRowRef = useRef(null);
  const ladderBoxRef = useRef(null);
  useEffect(() => {
    const box = ladderBoxRef.current;
    const row = currentRowRef.current;
    if (box && row) box.scrollTop = row.offsetTop - box.clientHeight / 2 + row.clientHeight / 2;
  }, [ladder]);

  const readText = read.testing.length
    ? `TESTING ${read.testing.map((k) => LINE_NAME[k]).join(" + ")}`
    : POSITION_TEXT[read.position] || "";

  return (
    <div>
      <div className="flex items-center justify-between mb-1">
        <span className="text-[0.6rem] font-mono text-zinc-500">
          ESTIMATED TAPE LADDER · SELL × BUY AT PRICE (EST.) (1m × {candles.length}) · {fmtV(ladder.step)}-PT ROWS
        </span>
        {readText && (
          <span className={`text-[0.6rem] font-mono font-bold ${read.testing.length ? "text-[#FFCC00]" : "text-[#007AFF]"}`} data-testid="dom-line-read">
            {readText}
          </span>
        )}
      </div>
      {lines && (
        <div className="flex flex-wrap items-center gap-1 mb-2" data-testid="dom-lines">
          {Object.keys(LINE_SHORT).map((k) => (
            <span key={k} className={`px-1.5 py-0.5 rounded-[2px] text-[0.5rem] font-mono border ${typeof lines[k] === "number" ? "border-[#FFCC00]/40 text-[#FFCC00] bg-[#FFCC00]/5" : "border-white/10 text-zinc-600"}`}>
              {LINE_SHORT[k]} {typeof lines[k] === "number" ? fmtP(lines[k]) : `— ${lines.reasons?.[k] || "N/A"}`}
            </span>
          ))}
          <span className="text-[0.5rem] font-mono text-zinc-600" title="Levels are derived from America/New_York calendar-day bars — a provisional approximation of canonical futures sessions until the intelligence layer serves completed-session lines directly.">
            LINES: CALENDAR-DAY APPROX.
          </span>
        </div>
      )}
      <div className="flex items-center gap-1.5 mb-1 px-0.5">
        <span className={`${compact ? "w-10" : "w-[4.25rem]"} shrink-0 text-right text-[0.5rem] font-mono text-zinc-600`}>SELL</span>
        <span className="flex-1" />
        <span className={`${compact ? "w-14" : "w-16"} shrink-0 text-center text-[0.5rem] font-mono text-zinc-600`}>PRICE</span>
        <span className="flex-1" />
        <span className={`${compact ? "w-10" : "w-[4.25rem]"} shrink-0 text-[0.5rem] font-mono text-zinc-600`}>BUY</span>
      </div>
      <div ref={ladderBoxRef} className={`relative overflow-y-auto space-y-[2px] pr-0.5 ${compact ? "max-h-[24rem] lg:max-h-[30rem]" : "max-h-80"}`}>
        {ladder.rows.map((r) => {
          const sellW = (r.sell / ladder.maxSide) * 100;
          const buyW = (r.buy / ladder.maxSide) * 100;
          const sellRecentW = (r.recentSell / ladder.maxSide) * 100;
          const buyRecentW = (r.recentBuy / ladder.maxSide) * 100;
          return (
            <div
              key={r.price}
              ref={r.isCurrent ? currentRowRef : null}
              className={`flex items-center gap-1.5 rounded-[1px] ${r.isCurrent ? "bg-[#007AFF]/10" : r.lines.length ? "bg-[#FFCC00]/5" : ""}`}
              title={`Session buy ${fmtV(r.buy)} · sell ${fmtV(r.sell)} — last ${RECENT_BARS} bars buy ${fmtV(r.recentBuy)} · sell ${fmtV(r.recentSell)} (${r.trend})`}
            >
              <span className="w-3 shrink-0 text-center text-[0.5rem] text-zinc-500">{TREND_GLYPH[r.trend]}</span>
              <span className={`${compact ? "w-10" : "w-14"} shrink-0 text-right leading-tight`}>
                <span className={`block text-[0.55rem] font-mono ${r.sell > 0 ? "text-[#FF3B30]" : "text-zinc-700"}`}>{fmtV(r.sell)}</span>
                <span className="block text-[0.45rem] font-mono text-zinc-600">{fmtV(r.recentSell)}</span>
              </span>
              <div className="flex-1 h-3 flex justify-end rounded-[1px] bg-white/[0.03] overflow-hidden">
                <div className="relative h-full bg-[#FF3B30]/50" style={{ width: `${sellW}%` }}>
                  <div className="absolute right-0 top-0 h-full bg-[#FF3B30]" style={{ width: sellW > 0 ? `${(sellRecentW / sellW) * 100}%` : "0%" }} />
                </div>
              </div>
              <span className={`${compact ? "w-14" : "w-16"} shrink-0 text-center leading-tight ${r.isCurrent ? "text-[#007AFF]" : r.isPoc ? "text-[#FFCC00]" : "text-zinc-400"}`}>
                <span className={`block text-[0.55rem] font-mono ${r.isCurrent || r.isPoc ? "font-bold" : ""}`}>{fmtP(r.price)}</span>
                <span className="block text-[0.45rem] font-mono">
                  {r.lines.map((l) => (
                    <span key={l.key} className="mr-0.5 px-0.5 rounded-[1px] bg-[#FFCC00]/15 text-[#FFCC00]">{LINE_SHORT[l.key]}</span>
                  ))}
                  {r.isCurrent && <span className="text-[#007AFF]">LAST</span>}
                  {r.isPoc && !r.isCurrent && <span className="text-[#FFCC00]">POC</span>}
                </span>
              </span>
              <div className="flex-1 h-3 rounded-[1px] bg-white/[0.03] overflow-hidden">
                <div className="relative h-full bg-[#34C759]/50" style={{ width: `${buyW}%` }}>
                  <div className="absolute left-0 top-0 h-full bg-[#34C759]" style={{ width: buyW > 0 ? `${(buyRecentW / buyW) * 100}%` : "0%" }} />
                </div>
              </div>
              <span className={`${compact ? "w-10" : "w-14"} shrink-0 leading-tight`}>
                <span className={`block text-[0.55rem] font-mono ${r.buy > 0 ? "text-[#34C759]" : "text-zinc-700"}`}>{fmtV(r.buy)}</span>
                <span className="block text-[0.45rem] font-mono text-zinc-600">{fmtV(r.recentBuy)}</span>
              </span>
            </div>
          );
        })}
      </div>
      <p className="mt-1 text-[0.55rem] text-zinc-600">
        Bright segment = last {RECENT_BARS} bars · ▲ building ▼ fading vs session pace · big number = session, small = recent
      </p>
      {events.length > 0 && (
        <div className="mt-2">
          <span className="block text-[0.6rem] font-mono text-zinc-500 mb-1">RECONSTRUCTED TAPE — consecutive same-side bars grouped</span>
          <div className="flex flex-wrap gap-1.5">
            {events.map((e, i) => (
              <span key={`${e.startTime}-${i}`} className={`px-1.5 py-1 rounded-[2px] text-[0.5rem] font-mono border ${e.side === "BUY" ? "border-[#34C759]/30 text-[#34C759] bg-[#34C759]/5" : e.side === "SELL" ? "border-[#FF3B30]/30 text-[#FF3B30] bg-[#FF3B30]/5" : "border-white/10 text-zinc-500"}`}>
                {e.side} ×{e.bars} · {fmtV(e.volume)} · {fmtP(e.fromPrice)}→{fmtP(e.toPrice)}
              </span>
            ))}
          </div>
        </div>
      )}
      <p className="mt-2 text-[0.5rem] text-zinc-700">
        Tape ladder: traded volume at price from the delayed Yahoo 1m tape. Price is the MNQ-equivalent front-month price; volume shown is NQ=F (E-mini) volume, not MNQ volume. No resting order book, queue position, or Level 2 depth in this feed.
      </p>
    </div>
  );
};

const TITLES = { footprint: "FOOTPRINT (EST.)", delta: "DELTA (EST.)", volume_profile: "VOLUME PROFILE", dom: "DOM · ESTIMATED TAPE — NOT TRUE DEPTH" };

/** Order-flow style chart views computed from the live MNQ 1m candle feed. */
export default function OrderFlowChart({ mode }) {
  const [candles, setCandles] = useState([]);
  const [lastClose, setLastClose] = useState(null);
  const [dailyBars, setDailyBars] = useState([]);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const { data } = await axios.get(`${API}/operator/candles?timeframe=1m&count=60`);
        if (alive && Array.isArray(data.candles)) {
          setCandles(enrich(data.candles));
          setLastClose(data.last_close);
        }
      } catch { /* keep last */ }
    };
    load();
    const t = setInterval(load, 10000);
    return () => { alive = false; clearInterval(t); };
  }, []);

  // DOM only: pull the widest candle window the feed cache holds and
  // derive daily bars from it, so the four strategy lines are computed
  // (lines-engine definitions) rather than supplied. The derived bars
  // are grouped by America/New_York calendar date — a provisional
  // approximation of canonical futures sessions, labeled as such in
  // the view — until the intelligence layer serves completed-session
  // lines over an API. The cache usually spans only the current
  // session — then the lines fail closed with reason codes and the
  // ladder renders without them.
  useEffect(() => {
    if (mode !== "dom") return;
    let alive = true;
    const load = async () => {
      try {
        const { data } = await axios.get(`${API}/operator/candles?timeframe=1m&count=3000`);
        if (alive && Array.isArray(data.candles)) setDailyBars(sessionizeBars(data.candles));
      } catch { /* keep last */ }
    };
    load();
    const t = setInterval(load, 300000);
    return () => { alive = false; clearInterval(t); };
  }, [mode]);

  const lines = useMemo(() => {
    if (mode !== "dom" || dailyBars.length === 0) return null;
    const today = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(new Date());
    return computeLines(dailyBars, today);
  }, [mode, dailyBars]);

  return (
    <div className="col-span-1 md:col-span-4 lg:col-span-12 bg-[#0D0D0F] border border-white/10 rounded-sm p-3" data-testid="orderflow-chart">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <span className="flex items-center gap-2 text-xs font-black tracking-wider text-white">
          <Radio className="w-3.5 h-3.5 text-[#34C759] animate-pulse" />
          MNQ {TITLES[mode] || "CHART"}
        </span>
        <span className="font-mono text-sm font-bold text-white" data-testid="orderflow-price">{fmtP(lastClose)}</span>
      </div>
      {candles.length === 0 ? (
        <div className="h-40 flex items-center justify-center text-xs text-zinc-500">Loading delayed candles… / Cargando velas retrasadas…</div>
      ) : mode === "delta" ? (
        <DeltaView candles={candles} />
      ) : mode === "volume_profile" ? (
        <VolumeProfileView candles={candles} lastClose={lastClose} />
      ) : mode === "dom" ? (
        <DomView candles={candles} lastClose={lastClose} lines={lines} />
      ) : (
        <FootprintView candles={candles} />
      )}
      <p className="mt-2 text-[0.5rem] text-zinc-700">Estimated from delayed OHLCV (Yahoo NQ=F) — not exchange bid/ask, not true depth / Estimado desde OHLCV retrasado — no es profundidad real.</p>
    </div>
  );
}
