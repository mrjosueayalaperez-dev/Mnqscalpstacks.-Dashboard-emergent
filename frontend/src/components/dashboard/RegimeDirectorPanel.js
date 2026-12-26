import React, { useEffect, useState } from "react";
import { analyzeOrb } from "./orbZone";
import { analyzeMeanReversion } from "./meanReversion";
import { analyzeHyperscalp } from "./hyperscalp";
import { analyzeVwapBands } from "./vwapBands";
import { analyzeRegimeDirector, summarizeDirector } from "./regimeDirector";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/** M&Q Regime Director (Dec 25, 2026) — paper observe-only.
 * A1 regime director / A8 validator / A9 watch-only sentinel coordinate
 * ORB + mean-reversion + hyperscalp + VWAP bands. Conflict = WAIT.
 * No fresh 9:30 OR (e.g. Sunday evening) = prior range never reused.
 * Cannot place orders, does not touch Strategy B. Delayed tape. */
export default function RegimeDirectorPanel() {
  const [rows, setRows] = useState([]);
  const [fetchState, setFetchState] = useState({ status: "loading", at: null });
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
            `${API}/operator/candles?timeframe=1m&count=900&symbol=${symbol}`,
            { credentials: "include" });
          if (!r.ok) continue;
          const d = await r.json();
          const candles = d.candles || [];
          out.push(analyzeRegimeDirector({ symbol,
            orb: analyzeOrb(candles, symbol),
            meanReversion: analyzeMeanReversion(candles, symbol),
            hyperscalp: analyzeHyperscalp(candles, symbol),
            vwapBands: analyzeVwapBands(candles, symbol) }));
        }
        if (alive && out.length) {
          setRows(out);
          setFetchState({ status: "ok", at: new Date().toISOString() });
        } else if (alive) {
          setFetchState((prev) => ({ status: "unavailable", at: prev.at }));
        }
      } catch (e) {
        if (alive) setFetchState((prev) => ({ status: "unavailable", at: prev.at }));
      }
      finally { inFlight = false; }
    };
    poll();
    const id = setInterval(poll, 60000);
    return () => { alive = false; clearInterval(id); };
  }, []);
  const es = lang === "es";
  const t = es
    ? { title: "DIRECTOR DE RÉGIMEN A1/A8/A9 · SOLO OBSERVAR",
        empty: "Esperando velas retrasadas…",
        note: "Conflicto = ESPERAR · bandas VWAP = contexto, no entrada · hyperscalp = solo observación" }
    : { title: "REGIME DIRECTOR A1/A8/A9 · OBSERVE-ONLY",
        empty: "Waiting for delayed candles…",
        note: "Conflict = WAIT · VWAP bands = context, not entry · hyperscalp = observation only" };
  return (
    <div className="border border-white/10 bg-black/40 p-3 text-white">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-bold tracking-widest">{t.title}</h3>
        <button className="text-xs underline"
          onClick={() => setLang(lang === "en" ? "es" : "en")}>
          {lang === "en" ? "ES" : "EN"}
        </button>
      </div>
      <p className="mt-1 text-[11px] text-amber-300">{t.note}</p>
      {!rows.length && (
        <p className="mt-2 text-xs text-zinc-400" data-testid="regime-fetch-state">
          {fetchState.status === "unavailable"
            ? (es ? "Velas no disponibles — sin datos inventados; reintentando cada 60s."
                  : "Candles unavailable — nothing invented; retrying every 60s.")
            : t.empty}
        </p>)}
      {rows.length > 0 && (
        <p className="mt-1 text-[11px] text-zinc-500" data-testid="regime-fetch-state">
          {es ? "Última lectura" : "Last fetch"}: {fetchState.at || "—"}
          {fetchState.status === "unavailable"
            ? (es ? " · última lectura falló — mostrando la anterior, puede estar vieja"
                  : " · latest fetch failed — showing previous rows, may be stale")
            : ""}
        </p>)}
      <div className="mt-2 grid gap-3 md:grid-cols-2">
        {rows.map((a) => (
          <div key={a.symbol} className="border border-white/10 p-2 text-xs">
            <p className="font-bold">{summarizeDirector(a, lang)}</p>
            <p className="mt-1 text-zinc-300">
              A1 {a.a1_regime_director.priority.join(" › ")}
              {a.a1_regime_director.conflicts.length
                ? ` · ⚠ ${a.a1_regime_director.conflicts.join(", ")}` : ""}
            </p>
            <ul className="mt-1 text-zinc-400">
              {a.a8_validator.checks.map((c) => (
                <li key={c.id}>{c.ok ? "✓" : "✗"} {es ? c.es : c.en}</li>))}
            </ul>
            <ul className="mt-1 text-amber-200">
              {a.a9_sentinel.warnings.map((w) => (
                <li key={w.code}>{es ? w.es : w.en}</li>))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}
