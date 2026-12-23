import { feedLabel } from "@/lib/fmt";
import React, { useEffect, useRef, useState } from "react";
import { Activity, Wifi, WifiOff, TrendingUp, TrendingDown, Minus } from "lucide-react";
import useMnqLive from "@/components/operator/useMnqLive";
import { buildTvEmbedUrl, PROXY_LABEL, IS_PROXY, TV_LAYOUT_URL, TV_CME_URL, TV_CME_SYMBOL, CHART_SYMBOLS, tvCmeUrl, TV_NQ_URL, TV_MNQ_CME_URL } from "@/lib/tvEmbedUrl";
import SignalChart from "@/components/dashboard/SignalChart";
import ChartTeachPanel from "@/components/dashboard/ChartTeachPanel";
import { INDICATOR_DEFS, normalizeIndicators } from "@/components/dashboard/chartMatch";

const INTERVALS = [
  { label: "SIGNAL", tv: "signal" },
  { label: "TV 1m+5m+15m", tv: "stack" },
  { label: "1m", tv: "1" },
  { label: "5m", tv: "5" },
  { label: "15m", tv: "15" },
  { label: "1h", tv: "60" },
  { label: "4h", tv: "240" },
  { label: "D", tv: "D" },
];

const fmt = (v) =>
  typeof v === "number"
    ? v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : "—";

/**
 * Deterministic TradingView chart — direct `widgetembed` iframe (see
 * lib/tvEmbedUrl.js for why we bypass the official embed script). The live
 * tape above the chart shows the TRUE MNQ price from our own WebSocket feed;
 * the chart plots CAPITALCOM:SPX500, a 1:1 ES structure proxy (main 1m = ES, Dec 22, 2026; paper stays MNQ).
 */
const TvEmbed = ({ interval, indicators }) => (
  <iframe
    key={`${interval}-${JSON.stringify(indicators || {})}`}
    title="ES terminal chart"
    src={buildTvEmbedUrl({ interval, hideSideToolbar: true, withDateRanges: false, indicators })}
    className="absolute inset-0 w-full h-full border-0"
    allowFullScreen
  />
);

/** Big live price with green/red flash on tick direction. */
const LivePrice = ({ tick }) => {
  const prevRef = useRef(null);
  const [dir, setDir] = useState(0);

  useEffect(() => {
    if (typeof tick?.price !== "number") return undefined;
    if (prevRef.current !== null && tick.price !== prevRef.current) {
      setDir(tick.price > prevRef.current ? 1 : -1);
      const t = setTimeout(() => setDir(0), 600);
      prevRef.current = tick.price;
      return () => clearTimeout(t);
    }
    prevRef.current = tick.price;
    return undefined;
  }, [tick?.price]);

  const up = (tick?.change ?? 0) >= 0;
  return (
    <div className="flex items-baseline gap-2 md:gap-3" data-testid="terminal-live-price">
      <span
        className={`font-mono font-black text-2xl md:text-4xl transition-colors duration-300 ${
          dir === 1 ? "text-[#34C759]" : dir === -1 ? "text-[#FF3B30]" : "text-[#FF9500]"
        }`}
        style={dir !== 0 ? { textShadow: `0 0 18px ${dir === 1 ? "rgba(52,199,89,0.6)" : "rgba(255,59,48,0.6)"}` } : undefined}
      >
        {fmt(tick?.price)}
      </span>
      <span className={`font-mono text-xs md:text-sm font-bold ${up ? "text-[#34C759]" : "text-[#FF3B30]"}`}>
        {up ? "▲" : "▼"} {up ? "+" : ""}{fmt(tick?.change)} ({tick?.change_percent ?? 0}%)
      </span>
    </div>
  );
};

const StatCell = ({ label, value, color = "text-white", testId }) => (
  <div className="flex flex-col items-start px-3 py-1.5 border-r border-white/5 last:border-r-0 min-w-0" data-testid={testId}>
    <span className="text-[0.55rem] uppercase tracking-[0.15em] text-zinc-500 whitespace-nowrap">{label}</span>
    <span className={`font-mono text-xs md:text-sm font-bold ${color} whitespace-nowrap`}>{value}</span>
  </div>
);

/** Live confluence signal from EMA21 + VWAP only (founder layout: no RSI by default). */
const SignalBar = ({ tick }) => {
  if (!tick?.price) return null;
  const aboveEma = tick.price > tick.ema21;
  const aboveVwap = tick.price > tick.vwap;
  const isBuy = aboveEma && aboveVwap;
  const isSell = !aboveEma && !aboveVwap;

  const chips = [
    { label: `EMA21 ${aboveEma ? "ABOVE" : "BELOW"}`, ok: aboveEma },
    { label: `VWAP ${aboveVwap ? "ABOVE" : "BELOW"}`, ok: aboveVwap },
  ];

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 border-t border-white/10 bg-white/[0.02]" data-testid="terminal-signal-bar">
      <div className="flex items-center gap-2">
        <span className="text-[0.55rem] uppercase tracking-[0.2em] text-zinc-500">PAPER Signal</span>
        {isBuy ? (
          <span className="flex items-center gap-1.5 px-2 py-0.5 rounded-sm bg-[#34C759]/15 border border-[#34C759]/40 text-[#34C759] text-xs font-black tracking-wider" data-testid="terminal-signal-buy">
            <TrendingUp className="w-3.5 h-3.5" /> BUY PUNCH
          </span>
        ) : isSell ? (
          <span className="flex items-center gap-1.5 px-2 py-0.5 rounded-sm bg-[#FF3B30]/15 border border-[#FF3B30]/40 text-[#FF3B30] text-xs font-black tracking-wider" data-testid="terminal-signal-sell">
            <TrendingDown className="w-3.5 h-3.5" /> SELL PUNCH
          </span>
        ) : (
          <span className="flex items-center gap-1.5 px-2 py-0.5 rounded-sm bg-white/5 border border-white/15 text-zinc-400 text-xs font-black tracking-wider" data-testid="terminal-signal-neutral">
            <Minus className="w-3.5 h-3.5" /> NEUTRAL — WAIT
          </span>
        )}
      </div>
      <div className="flex items-center gap-1.5">
        {chips.map((c) => (
          <span
            key={c.label}
            className={`px-1.5 py-0.5 rounded-sm text-[0.55rem] font-mono font-bold tracking-wider border ${
              c.ok ? "border-[#34C759]/30 text-[#34C759] bg-[#34C759]/10" : "border-[#FF3B30]/30 text-[#FF3B30] bg-[#FF3B30]/10"
            }`}
          >
            {c.label}
          </span>
        ))}
      </div>
    </div>
  );
};

/**
 * Indicator panel — founder TradingView MNQ.SCALP.STACKS list with
 * toggles (Dec 19, 2026): red VWAP, white EMA21, blue EMA8, orange price, EST
 * bubbles (native SIGNAL chart), volume, RSI locked OFF (not in the
 * founder layout). Toggles drive both the TradingView embed studies
 * and the native SignalChart series; persisted per browser.
 */
const IndicatorPanel = ({ indicators, onToggle }) => (
  <div
    className="flex flex-wrap items-center gap-2 px-3 py-2.5 border-b border-white/10 bg-black/60"
    data-testid="indicator-panel"
  >
    <span className="text-[0.65rem] font-black uppercase tracking-[0.2em] text-zinc-300 mr-1 w-full sm:w-auto">
      Indicators · MNQ.SCALP.STACKS
    </span>
    {INDICATOR_DEFS.map((d) => {
      const on = indicators[d.key] !== false && !d.lockedOff;
      return (
        <button
          key={d.key}
          type="button"
          disabled={d.lockedOff}
          onClick={() => onToggle(d.key)}
          data-testid={`indicator-toggle-${d.key}`}
          aria-pressed={on}
          title={d.lockedOff ? "RSI is not in the founder TradingView layout" : d.note.en}
          className={`flex items-center gap-1.5 px-2.5 py-2 rounded-sm border text-[0.7rem] font-mono font-bold tracking-wider transition-colors ${
            on
              ? "bg-white/10 border-white/25 text-white"
              : "bg-white/[0.02] border-white/10 text-zinc-500"
          } ${d.lockedOff ? "cursor-not-allowed opacity-60" : "hover:bg-white/15"}`}
        >
          <span
            className="inline-block w-3 h-[3px] rounded-full"
            style={{ background: d.color, opacity: on ? 1 : 0.35 }}
          />
          {d.label.en}
          <span className={on ? "text-[#34C759]" : "text-zinc-600"}>{on ? "ON" : "OFF"}</span>
        </button>
      );
    })}
    <span className="text-[0.65rem] font-mono text-zinc-400 w-full sm:w-auto" data-testid="indicator-panel-note">
      VWAP · EMA21 white · EMA8 blue · orange price · EST bubbles · volume — ON by default · bubbles ESTIMATED, not BigTrades · EMA21 blanca · EMA8 azul
      <span data-testid="dashboard-build-marker"> · build Dec19-EMA8-ENFORCER</span>
    </span>
  </div>
);

/**
 * TradingViewLivePanel — lawful live reference (Dec 20, 2026).
 * Founder has a TradingView CME subscription: real-time inside
 * TradingView for his eyes. TradingView Terms §3 = display-only, and
 * paid plans do not change widget data (delayed only; CME futures not
 * in anonymous embeds), so NO webhook/price ingestion into the tape.
 * Dashboard tape stays Yahoo DELAYED/STALE-labeled; embed is CFD proxy.
 * Buttons open his MNQ.SCALP.STACKS layout / CME_MINI:ES1! in TV.
 */
const TradingViewLivePanel = ({ tick }) => (
  <div className="px-3 py-3 border-b border-[#34C759]/40 bg-[#34C759]/[0.07]" data-testid="tv-live-panel">
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
      <span className="flex items-center gap-1.5 text-xs md:text-sm font-black tracking-wider text-[#34C759]">
        <span className="w-2 h-2 rounded-full bg-[#34C759] animate-pulse" />
        TRADINGVIEW CME — LIVE FOR YOUR EYES
      </span>
      <span className="text-[0.65rem] font-mono text-zinc-300">
        Your CME subscription is real-time in TradingView (no “D” badge = live). · Tu suscripción CME es en tiempo real en TradingView (sin “D” = en vivo).
      </span>
    </div>
    <div className="mt-2 flex flex-wrap gap-2">
      <a href={TV_LAYOUT_URL} target="_blank" rel="noopener noreferrer" data-testid="tv-open-layout"
        className="px-3 py-2 rounded-sm bg-[#34C759] text-black text-xs font-black tracking-wider hover:bg-[#2fb350]">
        ▶ OPEN MY LAYOUT — LIVE CME
      </a>
      <a href={TV_CME_URL} target="_blank" rel="noopener noreferrer" data-testid="tv-open-cme-symbol"
        className="px-3 py-2 rounded-sm border border-[#34C759]/60 text-[#34C759] text-xs font-black tracking-wider hover:bg-[#34C759]/10">
        {TV_CME_SYMBOL} 1m
      </a>
    </div>
    <p className="mt-2 text-[0.65rem] font-mono leading-relaxed text-[#FFCC00]" data-testid="tv-live-honest-label">
      Dashboard tape: {feedLabel(tick)} (Yahoo NQ=F, ~10m delayed when market open, STALE when closed) — paper reference only, NOT real-time. Main chart embed below is ES via SPX500 CFD proxy, not ES futures. Paper = MNQ only. TradingView prices never feed this dashboard (display-only terms). · Cinta del dashboard: retrasada — solo referencia paper, NO tiempo real.
    </p>
  </div>
);


/** EsMesChartsPanel — ES + MES cards (Dec 22, 2026 founder: MNQ card
 * removed, zero cash anywhere). Embeds SPX500 CFD proxies labeled; live
 * CME links to TradingView (founder subscription, display-only, no
 * ingestion). MNQ = LIVE CME button only, no embed card.
 * EMA8 blue / EMA21 white / VWAP red studies; paper stays MNQ only. */
const EsMesChartsPanel = ({ indicators }) => (
  <div className="border-b border-white/10 bg-black/40" data-testid="es-mes-charts-panel">
    <div className="flex flex-wrap items-center gap-2 px-3 py-2">
      <span className="text-xs font-black tracking-[0.2em] text-white">ES + MES CHARTS</span>
      <span className="text-[0.65rem] font-mono text-zinc-400">EMA8 blue · EMA21 white · VWAP red · ES/MES = SPX500 CFD proxy · NOT CME futures · paper = MNQ only · ES/MES = proxy SPX500 · paper = solo MNQ</span>
      <a href={TV_MNQ_CME_URL} target="_blank" rel="noopener noreferrer" data-testid="tv-open-mnq-live"
        className="px-2.5 py-1.5 rounded-sm bg-[#34C759] text-black text-[0.65rem] font-black tracking-wider hover:bg-[#2fb350]">
        ▶ MNQ LIVE CME
      </a>
      <a href={TV_NQ_URL} target="_blank" rel="noopener noreferrer" data-testid="tv-open-nq"
        className="px-2 py-1 rounded-sm border border-white/25 text-zinc-200 text-[0.65rem] font-black tracking-wider hover:bg-white/10">
        NQ LIVE CME ↗
      </a>
    </div>
    <div className="grid grid-cols-1 lg:grid-cols-2">
      {CHART_SYMBOLS.map((sym) => (
        <div key={sym.key} className="border-t lg:border-t-0 lg:border-r border-white/10 last:border-r-0" data-testid={`chart-card-${sym.key.toLowerCase()}`}>
          <div className="flex flex-wrap items-center gap-2 px-3 py-2">
            <span className="text-sm font-black tracking-widest text-[#FF9500]">{sym.key}</span>
            <span className="text-[0.65rem] font-mono text-zinc-300">{sym.name}</span>
            <span className="text-[0.6rem] font-mono font-bold px-1.5 py-0.5 rounded-sm bg-[#FFCC00]/15 text-[#FFCC00]">{sym.proxyLabel}</span>
            <a href={tvCmeUrl(sym.cme)} target="_blank" rel="noopener noreferrer" data-testid={`tv-open-${sym.key.toLowerCase()}-live`}
              className="ml-auto px-2.5 py-1.5 rounded-sm bg-[#34C759] text-black text-[0.65rem] font-black tracking-wider hover:bg-[#2fb350]">
              ▶ {sym.key} LIVE CME
            </a>
          </div>
          <div className="relative w-full h-[300px] bg-[#0A0A0A]">
            <iframe title={`${sym.key} chart`} loading="lazy"
              src={buildTvEmbedUrl({ interval: "1", indicators, symbol: sym.proxy })}
              className="absolute inset-0 w-full h-full border-0" allowFullScreen />
          </div>
          <p className="px-3 py-1.5 text-[0.6rem] font-mono text-zinc-500">{sym.cme} live in TradingView (no “D” = live) · embed proxy delayed/display only · {sym.key} en vivo en TradingView</p>
        </div>
      ))}
    </div>
  </div>
);

/**
 * LiveTerminalChart — full-width dashboard terminal: official TradingView
 * Advanced Chart (CAPITALCOM:SPX500 — ES 1:1 proxy) framed by a live WebSocket tape
 * (price / session levels / indicators) and a real-time confluence signal bar.
 */
export default function LiveTerminalChart() {
  const { tick, connected } = useMnqLive();
  // Phone fix (Dec 19): default to native SIGNAL view — it is the only
  // view that draws ALL founder indicators (red VWAP, white EMA21, blue EMA8,
  // orange price, EST bubbles, volume). The TV embed stack cannot draw
  // bubbles/price and its studies may not render on phone/weekend.
  // Fresh v3 keys (Dec 19 evening fix): a saved TradingView interval
  // (terminal_tf_v2) hid the blue EMA8 — the anonymous TV embed has no
  // EMA8 study — and the founder reported EMA8 + Enforcer avatar not
  // showing on the old bundle. v3 starts on SIGNAL with EMA8 forced ON
  // once (other v2 toggles carry over); later choices persist in v3.
  const [interval, setInterval_] = useState(() => localStorage.getItem("terminal_tf_v3") || "signal");
  const [indicators, setIndicators] = useState(() => {
    try {
      const savedV3 = JSON.parse(localStorage.getItem("mnq_indicators_v3") || "null");
      if (savedV3) return normalizeIndicators(savedV3);
      const savedV2 = JSON.parse(localStorage.getItem("mnq_indicators_v2") || "null");
      return normalizeIndicators({ ...(savedV2 || {}), ema8: true });
    } catch {
      return normalizeIndicators(null);
    }
  });
  const toggleIndicator = (key) =>
    setIndicators((prev) => {
      const next = normalizeIndicators({ ...prev, [key]: !prev[key] });
      localStorage.setItem("mnq_indicators_v3", JSON.stringify(next));
      return next;
    });
  const pickInterval = (tv) => {
    setInterval_(tv);
    localStorage.setItem("terminal_tf_v3", tv);
  };

  // Auto-flip to SIGNAL view the moment a new LIVE punch fires (event from ExecutionPanel)
  useEffect(() => {
    const flip = () => {
      setInterval_("signal");
      localStorage.setItem("terminal_tf_v3", "signal");
    };
    window.addEventListener("mnq:new-live-signal", flip);
    return () => window.removeEventListener("mnq:new-live-signal", flip);
  }, []);

  return (
    <div className="col-span-1 md:col-span-4 lg:col-span-12 bg-[#0D0D0F] border border-white/10 rounded-sm overflow-hidden" data-testid="live-terminal-chart">
      {/* Header row */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 border-b border-white/10 bg-[#0A0A0A]">
        <div className="flex items-center gap-2.5">
          <Activity className="w-4 h-4 text-[#34C759]" />
          <span className="text-xs md:text-sm font-black tracking-[0.2em] text-white">ES CHART · MNQ PAPER</span>
          <span className={`text-[0.6rem] font-mono font-bold px-1.5 py-0.5 rounded-sm ${IS_PROXY ? "bg-[#FFCC00]/15 text-[#FFCC00]" : "bg-white/5 text-zinc-300"}`} data-testid="chart-symbol-label">{PROXY_LABEL}</span>
          <span className="hidden sm:inline text-[0.6rem] font-mono text-zinc-500">
            MNQ tape: <span className={feedLabel(tick) === "REAL-TIME" ? "text-[#34C759]" : "text-[#FFCC00]"} data-testid="feed-label">{feedLabel(tick)}</span>
          </span>
          <div
            className={`flex items-center gap-1 px-1.5 py-0.5 rounded-sm ${connected ? "bg-[#34C759]/10" : "bg-[#FF3B30]/10"}`}
            data-testid="terminal-ws-status"
          >
            {connected ? <Wifi className="w-3 h-3 text-[#34C759]" /> : <WifiOff className="w-3 h-3 text-[#FF3B30]" />}
            <span className={`text-[0.5rem] font-bold tracking-wider ${connected ? "text-[#34C759]" : "text-[#FF3B30]"}`}>
              {connected ? "CONNECTED" : "RECONNECT"}
            </span>
            {connected && <span className="w-1.5 h-1.5 rounded-full bg-[#34C759] animate-pulse" />}
          </div>
          {tick?.market_state && (
            <span className="hidden md:inline text-[0.55rem] font-mono uppercase tracking-wider text-zinc-500">
              {tick.market_state}
            </span>
          )}
        </div>

        {/* Timeframe selector */}
        <div className="flex items-center gap-1" data-testid="terminal-timeframes">
          {INTERVALS.map((iv) => (
            <button
              key={iv.tv}
              onClick={() => pickInterval(iv.tv)}
              data-testid={`terminal-tf-${iv.label}`}
              className={`px-2 py-1 rounded-sm text-[0.6rem] font-mono font-bold tracking-wider transition-colors duration-150 ${
                interval === iv.tv
                  ? "bg-[#007AFF] text-white"
                  : "bg-white/5 text-zinc-400 hover:bg-white/10 hover:text-white"
              }`}
            >
              {iv.label}
            </button>
          ))}
        </div>
      </div>

      <TradingViewLivePanel tick={tick} />
      <EsMesChartsPanel indicators={indicators} />

      {/* Live tape: price + session levels + indicators */}
      <div className="flex flex-wrap items-center gap-x-2 gap-y-2 px-3 py-2 border-b border-white/10">
        <LivePrice tick={tick} />
        <div className="flex flex-1 flex-wrap items-center justify-end overflow-x-auto">
          <StatCell label="Session High" value={fmt(tick?.day_high)} color="text-[#34C759]" testId="terminal-session-high" />
          <StatCell label="Session Low" value={fmt(tick?.day_low)} color="text-[#FF3B30]" testId="terminal-session-low" />
          <StatCell label="VWAP" value={fmt(tick?.vwap)} color="text-[#FF3B30]" testId="terminal-vwap" />
          <StatCell label="EMA 21" value={fmt(tick?.ema21)} testId="terminal-ema21" />
          <StatCell label="EMA 8" value={fmt(tick?.ema8)} color="text-[#0091FF]" testId="terminal-ema8" />
        </div>
      </div>

      <IndicatorPanel indicators={indicators} onToggle={toggleIndicator} />
      <ChartTeachPanel tick={tick} />

      {/* Chart — SIGNAL (native candles + signal level lines), stacked 1m/5m/15m TV, or single TV timeframe */}
      {interval === "signal" ? (
        <div data-testid="terminal-signal-stack">
          {[{ tf: "1m", label: "1m · ENTRY" }, { tf: "5m", label: "5m · BIAS" }, { tf: "15m", label: "15m · RANGE" }].map((p) => (
            <div key={p.tf} className="relative w-full h-[300px] md:h-[360px] bg-[#0A0A0A] border-b border-white/10 last:border-b-0">
              <SignalChart interval={p.tf} indicators={indicators} />
              <div className="absolute bottom-8 left-2 z-10 pointer-events-none select-none px-1.5 py-0.5 rounded-sm bg-black/70 border border-white/10">
                <span className="text-[0.55rem] font-black tracking-widest text-[#007AFF]">MNQ · {p.label}</span>
              </div>
            </div>
          ))}
        </div>
      ) : interval === "stack" ? (
        <div data-testid="terminal-chart-stack">
          {[{ tv: "1", label: "1m · ENTRY" }, { tv: "5", label: "5m · BIAS" }, { tv: "15", label: "15m · RANGE" }].map((p) => (
            <div key={p.tv} className="relative w-full h-[300px] md:h-[360px] bg-[#0A0A0A] border-b border-white/10 last:border-b-0">
              <TvEmbed interval={p.tv} indicators={indicators} />
              <div className="absolute bottom-8 left-14 z-10 pointer-events-none select-none px-1.5 py-0.5 rounded-sm bg-black/70 border border-white/10">
                <span className="text-[0.55rem] font-black tracking-widest text-[#007AFF]">ES · {p.label}</span>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="relative w-full h-[420px] md:h-[560px] bg-[#0A0A0A]">
          <TvEmbed interval={interval} indicators={indicators} />
          <div className="absolute bottom-2 right-14 z-10 pointer-events-none select-none opacity-30">
            <span className="text-[0.55rem] font-black tracking-widest text-white/40">ES • SCALP STACKS · paper MNQ</span>
          </div>
        </div>
      )}

      <SignalBar tick={tick} />
    </div>
  );
}
