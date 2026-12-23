// Version/feed visibility. Proxy/delayed never labeled live CME.
export function feedLabel(kind){return {cme_live:'CME REAL-TIME',delayed:'DELAYED ~1m - not live',proxy:'SPX500 CFD proxy - not ES/MES futures',missing:'FEED MISSING'}[kind]||'FEED UNKNOWN';}
export function deploymentLine(d={}){return `commit ${String(d.git_commit||'unknown').slice(0,7)} · ${d.data_label||feedLabel('delayed')} · Sim101 ${d.ninjatrader?.connected?'connected':'not connected'} · PAPER $369/-$600`;}
export function validateTargets({entry,stop,tp1,tp2,inner,outer,side}={}){
 const errs=[]; if(![entry,stop].every(Number.isFinite))errs.push('entry/stop required');
 if(side==='SHORT'&&!(stop>entry))errs.push('short stop must be above entry');
 if(side==='LONG'&&!(stop<entry))errs.push('long stop must be below entry');
 for(const [n,v] of [['TP1',tp1],['TP2',tp2]]) if(v!=null&&!Number.isFinite(v))errs.push(n+' not validated');
 if(inner&&outer&&!(outer.low<=inner.low&&outer.high>=inner.high))errs.push('OUTER must enclose INNER');
 return {ok:errs.length===0,errors:errs};}
