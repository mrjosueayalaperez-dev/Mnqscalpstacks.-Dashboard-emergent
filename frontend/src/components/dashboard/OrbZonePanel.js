import React, { useEffect, useState } from "react";
import { analyzeOrb, summarize } from "./orbZone";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/** ORB Zone Intelligence (Dec 25, 2026) — paper observe-only.
 * 9:30-9:45 ET opening range + support/resistance zones, test/retest,
 * trendline/gap/wide-candle/mid-range events for MNQ + ES from the
 * existing delayed candle endpoint. DISPLAY-ONLY entry/stop/TP;
 * this panel cannot place orders and does not touch Strategy B. */
export default function OrbZonePanel() {
  const [rows, setRows] = useState([]);
  const [lang, setLang] = useState("en");
  useEffect(() => {
    let alive = true, inFlight = false;
    const poll = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const out = [];
        for (const symbol of ["MNQ", "ES"]) {
          const r = await fetch(
            `${API}/operator/candles?timeframe=1m&count=900&symbol=${symbol}`);
          if (!r.ok) continue;
          const d = await r.json();
          out.push(analyzeOrb(d.candles || [], symbol));
        }
        if (alive && out.length) setRows(out);
      } catch (e) { /* failure-isolated: dashboard continues */ }
      finally { inFlight = false; }
    };
    poll();
    const id = setInterval(poll, 60000);
    return () => { alive = false; clearInterval(id); };
  }, []);

  const t = lang === "es"
    ? { title: "ZONAS ORB · SOLO OBSERVAR", empty: "Esperando velas retrasadas…",
        zones: "Zonas", events: "Eventos", plan: "Plan solo visual",
        bias: "Sesgo diario", entries: "Niveles de entrada visuales", check: "Lista" }
    : { title: "ORB ZONES · OBSERVE-ONLY", empty: "Waiting for delayed candles…",
        zones: "Zones", events: "Events", plan: "Display-only plan",
        bias: "Daily bias", entries: "Display entry levels", check: "Checklist" };
  return (
    <div className="border border-white/10 bg-black/40 p-3 text-white">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-bold tracking-widest">{t.title}</h3>
        <button className="text-xs underline"
          onClick={() => setLang(lang === "en" ? "es" : "en")}>
          {lang === "en" ? "ES" : "EN"}</button>
      </div>
      {!rows.length && <p className="mt-2 text-xs text-zinc-400">{t.empty}</p>}
      <div className="mt-2 grid gap-3 md:grid-cols-2">
        {rows.map((a) => (
          <div key={a.symbol} className="border border-white/10 p-2 text-xs">
            <p className="font-bold">{summarize(a, lang)}</p>
            {a.opening_range && (
              <p className="text-zinc-400">
                {a.session_date_et} · 09:30–09:45 ET · mid {a.opening_range.mid}
                {" · "}width {a.opening_range.width_pts} pts · last {a.last_close}
              </p>)}
            <p className="mt-1 text-zinc-500">{t.zones}</p>
            <ul className="space-y-0.5">
              {(a.zones || []).slice(0, 6).map((z, i) => (
                <li key={i} className={z.kind === "RESISTANCE"
                    ? "border-l-2 border-red-500 pl-2"
                    : "border-l-2 border-emerald-500 pl-2"}>
                  {z.kind} {z.low}–{z.high} · {z.state} · ×{z.touches}
                  {" · "}{z.sources.join("+")}
                </li>))}
            </ul>
            {!!(a.events || []).length && (<>
              <p className="mt-1 text-zinc-500">{t.events}</p>
              <ul className="space-y-0.5">
                {a.events.slice(-5).map((e, i) => (
                  <li key={i}>{e.kind} @ {e.price}</li>))}
              </ul></>)}
            {a.best_nasdaq && (<div className="mt-1">
              <p className="text-sky-300">{t.bias}: {a.best_nasdaq.daily_bias}
                {" · "}EMA8 {a.best_nasdaq.ema.ema8} EMA9 {a.best_nasdaq.ema.ema9}
                {" "}EMA21 {a.best_nasdaq.ema.ema21}
                {" · "}9/21 {a.best_nasdaq.ema.ema9_21_state}
                {" · "}8/21 {a.best_nasdaq.ema.ema8_21_state}</p>
              <p className="text-zinc-400">Fib OR: {a.best_nasdaq.fibonacci_or
                .map((f) => `${f.ratio}:${f.price}`).join(" ")}</p>
              <p className="text-zinc-500">{t.entries}</p>
              <ul>{a.best_nasdaq.entry_levels_display.map((e, i) =>
                <li key={i} className={e.kind === "MID_ZONE_BREAK_ENTRY" ? "font-bold text-amber-300" : ""}>
                  {e.kind === "MID_ZONE_BREAK_ENTRY"
                    ? `${lang === "es" ? e.label_es : e.label_en} ${e.price} · ${lang === "es" ? e.retest_label_es : e.retest_label_en}`
                    : `${e.kind} ${e.price}${e.low != null ? ` (${e.low}–${e.high})` : ""}`}
                </li>)}</ul>
              <p className="text-zinc-500">{t.check}</p>
              <ul>{a.best_nasdaq.checklist.map((c) =>
                <li key={c.id}>{c.ok ? "✓" : "○"} {lang === "es" ? c.es : c.en}</li>)}</ul>
              <p className="text-red-300">{lang === "es"
                ? a.best_nasdaq.claimed_win_rate_note_es
                : a.best_nasdaq.claimed_win_rate_note_en}</p>
            </div>)}
            {a.plan_display_only && (
              <p className="mt-1 text-amber-300">
                {t.plan}: {a.plan_display_only.direction}
                {" "}E {a.plan_display_only.entry_display}
                {" "}SL {a.plan_display_only.stop_display}
                {" "}TP1 {a.plan_display_only.tp1_display}
                {" "}TP2 {a.plan_display_only.tp2_display}
                {" · "}${a.plan_display_only.risk_usd_1_contract}/1 contract
                {a.plan_display_only.within_369_display ? "" : " · OVER $369"}
                {" · "}{lang === "es" ? a.plan_display_only.tp1_note_es : a.plan_display_only.tp1_note_en}
              </p>)}
          </div>))}
      </div>
    </div>
  );
}
