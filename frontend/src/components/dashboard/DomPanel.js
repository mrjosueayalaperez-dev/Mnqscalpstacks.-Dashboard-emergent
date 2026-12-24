import React, { useEffect, useMemo, useState } from "react";
import axios from "axios";
import { ChevronDown, ChevronUp, Rows3 } from "lucide-react";
import { DomView, enrich } from "./OrderFlowChart";
import { sessionizeBars, computeLines } from "./domLadder";
import { DOM_PANEL_COPY, positionMarkers } from "./domPanelCopy";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const fmtP = (v) =>
  typeof v === "number"
    ? v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : "—";

const MARKER_STYLE = {
  entry: "border-[#007AFF]/50 text-[#007AFF] bg-[#007AFF]/10",
  takeProfit: "border-[#34C759]/50 text-[#34C759] bg-[#34C759]/10",
  stopLoss: "border-[#FF3B30]/50 text-[#FF3B30] bg-[#FF3B30]/10",
};

/**
 * Always-visible DOM beside the chart (desktop) / collapsible under it
 * (mobile) — founder ask Dec 19, 2026: DOM was missing from the blue
 * chart-mode list on the surface he was looking at and there was no DOM
 * next to the standard chart. The chart-mode DOM stays as the full-width
 * view; this panel reuses the exact same DomView ladder logic.
 *
 * ESTIMATED tape only — not true depth, supporting-only, no trade
 * permission (see domPanelCopy.js honesty contract).
 */
export default function DomPanel() {
  const [lang, setLang] = useState(() => {
    try {
      return localStorage.getItem("mqDomLang") === "es" ? "es" : "en";
    } catch {
      return "en";
    }
  });
  const [open, setOpen] = useState(
    () => typeof window === "undefined" || window.matchMedia("(min-width: 1024px)").matches
  );
  const [candles, setCandles] = useState([]);
  const [lastClose, setLastClose] = useState(null);
  const [dailyBars, setDailyBars] = useState([]);
  const [position, setPosition] = useState(null);

  const copy = DOM_PANEL_COPY[lang];

  const pickLang = (next) => {
    setLang(next);
    try {
      localStorage.setItem("mqDomLang", next);
    } catch {
      /* storage unavailable — language still applies for this session */
    }
  };

  useEffect(() => {
    if (!open) return;
    let alive = true;
    // Never stack polls: a slow read must not spawn concurrent
    // duplicates on the 512 MB backend (Dec 24, 2026).
    const busy = { candles: false, position: false, lines: false };
    const loadCandles = async () => {
      if (busy.candles) return;
      busy.candles = true;
      try {
        const { data } = await axios.get(`${API}/operator/candles?timeframe=1m&count=60`);
        if (alive && Array.isArray(data.candles)) {
          setCandles(enrich(data.candles));
          setLastClose(data.last_close);
        }
      } catch {
        /* keep last */
      } finally {
        busy.candles = false;
      }
    };
    const loadPosition = async () => {
      if (busy.position) return;
      busy.position = true;
      try {
        const { data } = await axios.get(`${API}/paper-bridge/status`);
        if (alive) setPosition(data?.paper?.position || null);
      } catch {
        /* keep last — markers never invented on a failed read */
      } finally {
        busy.position = false;
      }
    };
    const loadLines = async () => {
      if (busy.lines) return;
      busy.lines = true;
      try {
        const { data } = await axios.get(`${API}/operator/candles?timeframe=1m&count=3000`);
        if (alive && Array.isArray(data.candles)) setDailyBars(sessionizeBars(data.candles));
      } catch {
        /* keep last */
      } finally {
        busy.lines = false;
      }
    };
    loadCandles();
    loadPosition();
    loadLines();
    const t1 = setInterval(loadCandles, 10000);
    const t2 = setInterval(loadPosition, 10000);
    const t3 = setInterval(loadLines, 300000);
    return () => {
      alive = false;
      clearInterval(t1);
      clearInterval(t2);
      clearInterval(t3);
    };
  }, [open]);

  const lines = useMemo(() => {
    if (dailyBars.length === 0) return null;
    const today = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(new Date());
    return computeLines(dailyBars, today);
  }, [dailyBars]);

  const markers = positionMarkers(position);

  return (
    <section
      className="col-span-1 md:col-span-4 lg:col-span-3 min-w-0 bg-[#0D0D0F] border border-white/10 rounded-sm p-3"
      data-testid="dom-panel"
      aria-label={copy.title}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 text-[0.65rem] font-black tracking-wider text-white leading-tight">
          <Rows3 className="w-3.5 h-3.5 text-[#007AFF] shrink-0" />
          {copy.title}
        </span>
        <span className="flex items-center gap-1 shrink-0">
          {["en", "es"].map((l) => (
            <button
              key={l}
              onClick={() => pickLang(l)}
              aria-pressed={lang === l}
              className={`px-1.5 py-0.5 rounded-[2px] text-[0.55rem] font-black tracking-wider border transition-colors ${
                lang === l
                  ? "border-[#007AFF] bg-[#007AFF]/15 text-[#007AFF]"
                  : "border-white/10 text-zinc-500 hover:text-zinc-300"
              }`}
              data-testid={`dom-panel-lang-${l}`}
            >
              {l.toUpperCase()}
            </button>
          ))}
          <button
            onClick={() => setOpen((o) => !o)}
            aria-expanded={open}
            aria-label={open ? copy.collapse : copy.expand}
            className="p-1 rounded-sm hover:bg-white/10 transition-colors"
            data-testid="dom-panel-toggle"
          >
            {open ? (
              <ChevronUp className="w-4 h-4 text-zinc-400" />
            ) : (
              <ChevronDown className="w-4 h-4 text-zinc-400" />
            )}
          </button>
        </span>
      </div>

      {open && (
        <div className="mt-2">
          <p className="text-[0.55rem] leading-snug text-zinc-500" data-testid="dom-panel-supporting">
            {copy.supporting}
          </p>

          {markers.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1 mt-2" data-testid="dom-panel-markers">
              <span
                className={`px-1.5 py-0.5 rounded-[2px] text-[0.55rem] font-mono font-bold border ${
                  position.side === "LONG"
                    ? "border-[#34C759]/50 text-[#34C759] bg-[#34C759]/10"
                    : "border-[#FF3B30]/50 text-[#FF3B30] bg-[#FF3B30]/10"
                }`}
              >
                {position.side} {position.qty}
              </span>
              {markers.map((m) => (
                <span
                  key={m.key}
                  className={`px-1.5 py-0.5 rounded-[2px] text-[0.55rem] font-mono font-bold border ${MARKER_STYLE[m.key]}`}
                  data-testid={`dom-marker-${m.key}`}
                >
                  {copy[m.key]} {fmtP(m.price)}
                </span>
              ))}
            </div>
          ) : (
            <p className="mt-2 text-[0.55rem] text-zinc-600" data-testid="dom-panel-flat">
              {copy.flat}
            </p>
          )}

          <div className="mt-2">
            {candles.length === 0 ? (
              <div className="h-40 flex items-center justify-center text-xs text-zinc-500">
                {copy.loading}
              </div>
            ) : (
              <DomView candles={candles} lastClose={lastClose} lines={lines} compact />
            )}
          </div>
        </div>
      )}
    </section>
  );
}
