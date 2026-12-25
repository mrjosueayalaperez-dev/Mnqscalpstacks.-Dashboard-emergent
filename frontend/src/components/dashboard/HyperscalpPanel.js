import React, { useEffect, useState } from "react";
import { analyzeHyperscalp, summarizeHS } from "./hyperscalp";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/** M&Q Hyperscalp Intelligence (Dec 25, 2026) — paper observe-only.
 * Regime CHOPPY/TREND/BALANCE, level-first POC/VAH/VAL proxy, absorption
 * proxy, ESTIMATED delta proxy (not true footprint/DOM), no-level-no-trade
 * middle warning, DISPLAY-ONLY scalp plan with friction/breakeven.
 * Cannot place orders, does not touch Strategy B. Delayed tape. */
export default function HyperscalpPanel() {
  const [rows, setRows] = useState([]);
  const [lang, setLang] = useState("en");
  useEffect(() => {
    let alive = true, inFlight = false;
    const poll = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const out = [];
        for (const symbol of ["ES", "MNQ"]) {
          const r = await fetch(
            `${API}/operator/candles?timeframe=1m&count=900&symbol=${symbol}`);
          if (!r.ok) continue;
          const d = await r.json();
          out.push(analyzeHyperscalp(d.candles || [], symbol));
        }
        if (alive && out.length) setRows(out);
      } catch (e) { /* failure-isolated */ }
      finally { inFlight = false; }
    };
    poll();
    const id = setInterval(poll, 60000);
    return () => { alive = false; clearInterval(id); };
  }, []);
  const t = lang === "es"
    ? { title: "HYPERSCALP ES/MNQ · SOLO OBSERVAR",
        empty: "Esperando velas retrasadas…", plan: "Plan scalp solo visual",
        warn: "SIN NIVEL = NO OPERAR — precio en el medio",
        proxy: "Perfil POC/VAH/VAL = proxy, no footprint real · Δ = estimado, no delta real",
        fric: "fricción est.", be: "breakeven" }
    : { title: "HYPERSCALP ES/MNQ · OBSERVE-ONLY",
        empty: "Waiting for delayed candles…", plan: "Display-only scalp plan",
        warn: "NO LEVEL = NO TRADE — price in the middle",
        proxy: "POC/VAH/VAL profile = proxy, not true footprint · Δ = estimated, not true delta",
        fric: "friction est.", be: "breakeven" };
  return (
    <div className="border border-white/10 bg-black/40 p-3 text-white">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-bold tracking-widest">{t.title}</h3>
        <button className="text-xs underline"
          onClick={() => setLang(lang === "en" ? "es" : "en")}>
          {lang === "en" ? "ES" : "EN"}
        </button>
      </div>
      <p className="mt-1 text-[11px] text-amber-300">{t.proxy}</p>
      {!rows.length && <p className="mt-2 text-xs text-zinc-400">{t.empty}</p>}
      <div className="mt-2 grid gap-3 md:grid-cols-2">
        {rows.map((a) => (
          <div key={a.symbol} className="border border-white/10 p-2 text-xs">
            <p className="font-bold">{summarizeHS(a, lang)}</p>
            {a.no_level_no_trade && a.regime !== "NO_DATA" && (
              <p className="mt-1 font-bold text-red-300">{t.warn}</p>)}
            {a.plan && (
              <p className="mt-1 text-zinc-300">
                {t.plan}: {a.plan.direction} @ {a.plan.entry}
                {" ("}{a.plan.level}{") · SL "}{a.plan.stop}
                {" ("}{a.plan.stop_ticks}{"t) · TP "}{a.plan.target}
                {" ("}{a.plan.target_ticks}{"t, net $"}{a.plan.target_net_usd}{")"}
                <br />{t.fric} ${a.plan.friction_usd_est}
                {" · "}{t.be} {a.plan.breakeven_ticks}t
                {" · risk $"}{a.plan.risk_usd_per_contract}
                {a.plan.over_369 ? " · OVER $369" : ""}
                <br />{a.plan.confirm}
              </p>)}
          </div>
        ))}
      </div>
    </div>
  );
}
