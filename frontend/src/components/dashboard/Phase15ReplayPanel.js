import React, {useRef,useState} from "react";
const {parseReplayImport}=require("./phase15ReplayImport");

export default function Phase15ReplayPanel({lang}){
  const es=lang==="es";
  const [data,setData]=useState(null),[failed,setFailed]=useState(false);
  const latest=useRef(0);
  async function read(file){
    const id=++latest.current;
    setData(null);setFailed(false);
    if(!file)return;
    try{
      if(file.size>20_000_000)throw Error("too large");
      const parsed=parseReplayImport(await file.text());
      if(id===latest.current)setData(parsed);
    }catch{if(id===latest.current)setFailed(true);}
  }
  const renderCounts=rows=><ul className="space-y-1 mt-1">{rows.map(c=><li key={c.status}
    className="flex justify-between gap-3 break-all"><span>{c.status}</span><b>{c.n}</b></li>)}</ul>;
  return <section data-testid="phase15-replay-panel" className="rounded-lg border border-cyan-500/30 p-3 bg-[#101820] text-xs">
    <h3 className="text-sm font-bold text-cyan-200">{es?"Fase XV — Memoria y replay":"Phase XV — Intelligence memory & replay"}</h3>
    <p className="text-white/60 mt-1">{es?"Importar exportación local del laboratorio. No se envía ningún archivo.":"Import an offline lab export. Files are not uploaded."}</p>
    <p className="text-amber-200 mt-1" data-testid="phase15-import-only">{es?"Solo importación: la memoria/replay del backend no está conectada a este panel.":"Import-only: backend memory/replay is not wired to this panel."}</p>
    <label className="block mt-2 text-white/80">
      {es?"Informe, memoria o cursor JSON":"Report, memory or cursor JSON"}
      <input className="block mt-1 max-w-full" type="file" accept=".json,application/json"
        onChange={e=>read(e.target.files?.[0])}/>
    </label>
    {failed&&<p role="alert" className="mt-2 text-rose-300">{es?"Archivo no válido.":"Invalid or unsupported Phase XV file."}</p>}
    {!data&&!failed&&<p className="text-white/50 mt-2">{es?"Sin evidencia importada.":"No imported evidence."}</p>}
    {data&&<div className="mt-2">
      <p className="text-amber-300">{es?"Archivo importado; la firma y la cadena no se verifican en el navegador.":"Imported file; signature and chain are not verified in the browser."}</p>
      {data.type==="REPORT"&&<>
        <p className="mt-1">{data.instrument} · {data.contract} · {data.sourceClass}</p>
        {data.synthetic&&<p className="text-amber-200">{es?"DATOS SINTÉTICOS — no producción":"SYNTHETIC DATA — not production"}</p>}
        <p className="text-white/60 break-all">{data.start} — {data.end}</p>
        <p className="text-white/70">{es?"Minutos completos / cobertura declarada":"Complete minutes / attested journal coverage"}: {String(data.marketComplete)} / {String(data.journalCompleteAttested)}</p>
        {renderCounts(data.counts)}
      </>}
      {data.type==="MEMORY"&&<>
        <p className="mt-1">{es?"Eventos / informes":"Events / reports"}: {data.events} / {data.reports}</p>
        <p>{es?"Propuestas informadas / disputas":"Reported proposals / disputes"}: {data.proposalsReported} / {data.disputesReported}</p>
        <p>{es?"Revisiones no confiables":"Untrusted reviews"}: {data.untrustedReviews}</p>
        <p className="text-white/50 break-all">{es?"Huella de la cadena declarada":"Reported chain tip"}: {data.chainTip}</p>
        <details className="mt-1">
          <summary className="text-cyan-200 cursor-pointer">{es?"Informes recientes":"Recent reports"}</summary>
          {data.summaries.map(r=><div key={r.reportId} className="border-b border-white/10 py-2">
            <b>{r.instrument} · {r.contract}</b> {r.synthetic?"SYNTHETIC":r.sourceClass}{renderCounts(r.counts)}
          </div>)}
        </details>
        <details className="mt-1">
          <summary className="text-cyan-200 cursor-pointer">{es?"Propuestas (sin aplicación)":"Proposals (not applied)"}</summary>
          {data.proposals.map(p=><p key={p.reportId+p.findingId} className="border-b border-white/10 py-1 break-all">{p.instrument} · {p.category}</p>)}
        </details>
      </>}
      {data.type==="CURSOR"&&<>
        <p className="mt-1">{data.instrument} · {data.contract} · {data.cursor}</p>
        <p>{es?"Velas / candidatos visibles":"Visible bars / candidates"}: {data.visibleBars} / {data.visibleCandidates}</p>
        <div className="overflow-auto mt-2"><table className="text-[11px] text-left w-full"><thead><tr><th>UTC</th><th>O</th><th>H</th><th>L</th><th>C</th></tr></thead>
          <tbody>{data.bars.map(b=><tr key={b.closeTime} className="border-t border-white/10"><td>{b.closeTime}</td><td>{b.open}</td><td>{b.high}</td><td>{b.low}</td><td>{b.close}</td></tr>)}</tbody>
        </table></div>
      </>}
      <p className="text-white/50 mt-2">{es?"Solo paper. Sin órdenes, cambios de estrategia ni autoaprendizaje aplicado.":"Paper only. No orders, strategy changes, or automatic learning adoption."}</p>
    </div>}
  </section>;
}
