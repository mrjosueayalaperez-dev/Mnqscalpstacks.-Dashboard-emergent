import React from "react";

function downloadPacket(packet) {
  const blob = new Blob([JSON.stringify(packet, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "mnq-evidence-" + (packet.captureCompletedAt || "snapshot").replace(/[:.]/g, "-") + ".json";
  try {
    document.body.appendChild(link);
    link.click();
  } finally {
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

export default function Phase14EvidencePanel({ packet, lang }) {
  const es = lang === "es";
  if (!packet) return null;
  const { journal, timings, participants } = packet;
  const reportAvailable = packet.captureCompletedAt !== null;
  const hasData = journal.returned !== null;
  return (
    <section data-testid="phase14-evidence-panel" className="rounded-lg border border-cyan-500/30 p-3 bg-[#101820] text-xs">
      <div className="flex flex-wrap justify-between items-center gap-2">
        <h3 className="text-sm font-bold text-cyan-200">{es ? "Fase XIV — Registro de evidencia" : "Phase XIV — Evidence ledger"}</h3>
        <button type="button" disabled={!reportAvailable} onClick={() => downloadPacket(packet)}
          className="text-cyan-200 border border-cyan-500/40 rounded px-2 py-1 disabled:opacity-40">
          {es ? "Exportar JSON" : "Export JSON"}
        </button>
      </div>
      <p className="text-white/60 mt-1">{es ? "Captura" : "Snapshot"}: {packet.captureCompletedAt || "—"} · PAPER · {es ? "Solo lectura" : "Read-only"}</p>
      <p className="text-white/60 mt-1">{es ? "Fuente de mercado" : "Market feed"}: {packet.feed}</p>
      <div className="grid grid-cols-3 gap-2 mt-3">
        {["MNQ","ES","UNKNOWN"].map(s => (
          <div key={s} className="rounded border border-white/10 p-2">
            <div className="text-white/60">{s==="UNKNOWN"?(es?"Sin símbolo":"Unknown"):s}</div>
            <b className="text-lg text-white">{hasData?journal.byInstrument[s]:"—"}</b>
            <div className="text-white/50">{es?"Filas observadas":"Observed rows"}</div>
          </div>
        ))}
      </div>
      <p className="text-white/70 mt-2">{es ? "Diario" : "Journal"}: {journal.returned??"—"} / {journal.total??"—"} · {journal.coverage}</p>
      <p className="text-amber-300 mt-1">{es ? "Filas inválidas / duplicadas / identidad en conflicto" : "Invalid / duplicate / identity-conflict rows"}:
        {" "}{hasData?journal.invalid:"—"} / {hasData?journal.duplicates:"—"} / {hasData?journal.identityConflicts:"—"}</p>
      <p className="text-white/60 mt-1">{es ? "Agentes con informes suministrados (sin verificación independiente)" : "Agents with supplied reports (not independently verified)"}: {participants.length}/9</p>
      <details className="mt-3" open>
        <summary className="text-cyan-200 cursor-pointer">{es?"Latencia de solicitudes":"Request latency"} ({timings.length}/6)</summary>
        <p className="text-white/50">{es?"Tiempo de ida y vuelta del cliente, no latencia del mercado ni del modelo.":"Client round-trip, not market or model latency."}</p>
        <ul className="space-y-1 mt-1">
          {timings.map(t=><li className="flex flex-wrap justify-between gap-1 border-b border-white/10 py-1" key={t.component}>
            <span className="break-all">{t.component}</span>
            <span className={t.status==="RECEIVED"?"text-emerald-300":"text-amber-300"}>{t.ms===null?"—":t.ms+" ms"} · {t.status}</span>
          </li>)}
        </ul>
      </details>
      <details className="mt-3">
        <summary className="cursor-pointer text-cyan-200">{es?"Trazas por instrumento y señal":"Traces by instrument and signal"} ({journal.traces.length})</summary>
        <p className="text-white/50">{es?"Últimas 20 trazas; no prueban posiciones abiertas ni entradas perdidas.":"Latest 20 traces; they do not establish open positions or missed entries."}</p>
        <ul className="max-h-64 overflow-auto space-y-1 mt-1">
          {journal.traces.slice(0,20).map(t=><li key={JSON.stringify([t.instrument,t.signalId])} className="border-t border-white/10 py-1 break-all">
            <b>{t.instrument} · {t.status}</b>
            <p className="text-white/60">{t.signalId} · {t.last} · {t.events} {es?"eventos":"events"}</p>
          </li>)}
        </ul>
      </details>
      <p className="text-amber-200 mt-2">{es?"A8: se necesita evidencia de mercado independiente para entradas perdidas o tardías.":"A8: independent market evidence required to verify missed or late entries."}</p>
      <p className="text-white/50">{es?"Exportación manual; no memoria persistente ni validación independiente.":"Manual export; no persistent memory or independent validation."}</p>
    </section>
  );
}
