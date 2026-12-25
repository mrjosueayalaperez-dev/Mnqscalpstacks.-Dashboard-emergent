import React, { useEffect, useState } from "react";
import { analyzeMeanReversion, summarizeMR } from "./meanReversion";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/** M&Q Mean-Reversion Intelligence (Dec 25, 2026) — paper observe-only.
 * Fades stretched moves back toward balance (VWAP/EMA21/balance mid)
 * after exhaustion/rejection at supply/demand. DISPLAY-ONLY plan;
 * cannot place orders, does not touch Strategy B. Delayed tape. */
export default function MeanReversionPanel() {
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
          out.push(analyzeMeanReversion(d.candles || [], symbol));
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
    ? { title: "REVERSIÓN A LA MEDIA · SOLO OBSERVAR",
        empty: "Esperando velas retrasadas…", plan: "Plan solo visual",
        inv: "Invalidación", risk: "riesgo/contrato" }
    : { title: "MEAN REVERSION · OBSERVE-ONLY",
        empty: "Waiting for delayed candles…", plan: "Display-only plan",
        inv: "Invalidation", risk: "risk/contract" };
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
            <p className="font-bold">{summarizeMR(a, lang)}</p>
            {a.plan && (
              <p className="mt-1 text-zinc-300">
                {t.plan}: {a.plan.direction} @ {a.plan.entry}
                {" · SL "}{a.plan.stop}
                {" · TP1 "}{a.plan.tp1_partial_50pct_then_breakeven}
                {" (50% + BE) · TP2 "}{a.plan.tp2_shelf}
                {" · "}{t.risk} ${a.plan.risk_usd_per_contract}
                {a.plan.over_369 ? " · OVER $369" : ""}
                <br />{t.inv}: {a.plan.invalidation}
              </p>)}
          </div>))}
      </div>
    </div>
  );
}
