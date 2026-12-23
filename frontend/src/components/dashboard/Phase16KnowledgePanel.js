import React,{useRef,useState} from "react";
const {parseCoordinationImport}=require("./phase16Import");
export default function Phase16KnowledgePanel({lang}){
  const es=lang==="es";
  const [data,setData]=useState(null),[error,setError]=useState(false);
  const version=useRef(0);
  async function read(file){
    const id=++version.current;setData(null);setError(false);
    if(!file)return;
    try{
      if(file.size>2_000_000)throw Error("oversized file");
      const next=parseCoordinationImport(await file.text());
      if(id===version.current)setData(next);
    }catch{if(id===version.current)setError(true);}
  }
  const rows=items=><ul className="space-y-1 mt-2">{items.map(x=><li key={x.reference} className="border-t border-white/10 pt-1 break-all">{x.category}<p className="text-white/50">{x.reference}</p></li>)}</ul>;
  const label=s=>({LOCAL_SIGNED_ACK:es?"Acuse local informado":"Reported local ACK",
    AWAITING_LOCAL_ACK:es?"Acuse pendiente":"Awaiting local ACK",INVALID_ACK:es?"Acuse no válido":"Invalid ACK",
    LOCAL_VIEW_ONLY_NO_PIN:es?"Vista local sin clave":"Local view only · no key"})[s];
  return <section data-testid="phase16-knowledge-panel" className="rounded-lg border border-cyan-500/30 p-3 bg-[#101820] text-xs">
    <h3 className="text-sm font-bold text-cyan-200">{es?"Fase XVI — Coordinación de conocimiento":"Phase XVI — Knowledge coordination"}</h3>
    <p className="text-white/60 mt-1">{es?"Importar plan, vista o estado local. Sin envío automático.":"Import a local plan, role view or status. No automatic delivery."}</p>
    <label className="block mt-2 text-white/80">{es?"Archivo JSON":"JSON file"}
      <input className="block mt-1 max-w-full" type="file" accept=".json,application/json" onChange={e=>read(e.target.files?.[0])}/>
    </label>
    {error&&<p role="alert" className="text-rose-300 mt-2">{es?"Archivo no válido.":"Invalid or unsupported Phase XVI export."}</p>}
    {!data&&!error&&<p className="text-white/50 mt-2">{es?"Sin evidencia importada.":"No imported coordination evidence."}</p>}
    {data&&<div className="mt-2">
      <p className="text-amber-300">{es?"Importación sin verificar en el navegador; confirme memoria y autorización actuales.":"Unverified browser import; recheck current memory and authorization."}</p>
      {data.type==="PLAN"&&<>
        <p className="mt-2">{es?"Propuestas / roles previstos":"Proposals / planned roles"}: {data.items.length} / {data.roles.length}</p>
        <p className="text-white/60">{es?"Borrador: requiere autorización firmada del fundador.":"Draft: signed founder authorization required."}</p>
        {rows(data.items)}
      </>}
      {data.type==="VIEW"&&<>
        <b>{data.role}</b><p>{data.task}</p><p className="text-white/60">{es?"Expira":"Expires"}: {data.expiresAt}</p>
        {rows(data.items)}
      </>}
      {data.type==="STATUS"&&<>
        <p className="mt-2">{es?"Acuses locales informados":"Reported local acknowledgments"}: {data.ackCount}/{data.roles.length} · {es?"Propuestas":"Proposals"}: {data.proposalCount}</p>
        <p className="text-white/60">{es?"Verificado por exportador":"Export check"}: {data.checkedAt} · {es?"Expira":"Expires"}: {data.expiresAt}</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 mt-2">{data.roles.map(r=><div key={r.role} className="border border-white/10 rounded p-2">
          <b className="text-cyan-200">{r.role}</b><p className={r.state==="INVALID_ACK"?"text-rose-300":"text-white/60"}>{label(r.state)}</p></div>)}</div>
      </>}
      <p className="mt-2 text-white/50">{es?"No prueba conexiones en vivo ni autoriza órdenes o cambios.":"Not proof of live connections, trading authority, or strategy changes."}</p>
    </div>}
  </section>;
}
