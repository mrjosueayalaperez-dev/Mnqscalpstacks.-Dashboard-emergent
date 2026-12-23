// Local display adapter only: JSON import is not proof of hash-chain/key verification.
const obj=v=>v!==null&&typeof v==="object"&&!Array.isArray(v);
const count=v=>Number.isSafeInteger(v)&&v>=0?v:null;
const hash=v=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v)?v:null;
const code=v=>typeof v==="string"&&/^[A-Z0-9_-]{1,100}$/.test(v)?v:null;
const time=v=>typeof v==="string"&&v.length<=40&&/(?:Z|[+-]\d{2}:\d{2})$/.test(v)&&Number.isFinite(Date.parse(v))?v:null;
const symbol=v=>v==="MNQ"||v==="ES"?v:null;
const contract=(v,i)=>typeof v==="string"&&i&&new RegExp("^"+i+"[FGHJKMNQUVXZ](?:[0-9]{2}|[0-9]{4})$").test(v)?v:null;
const safeLimits=x=>x.paperOnly===true&&x.tradePermission===false&&x.canPlaceOrders===false&&
  x.canModifyRisk===false&&x.canModifyStrategy===false&&x.autoApply===false;
function counts(v){
  if(!obj(v))throw Error("invalid counts");
  return Object.entries(v).slice(0,100).map(([k,n])=>{
    if(!code(k)||count(n)===null)throw Error("invalid count");
    return {status:k,n};
  });
}
function scope(x){
  const inst=symbol(x.instrument);
  if(!inst||!contract(x.contract,inst))throw Error("invalid instrument/contract");
  return {instrument:inst,contract:x.contract};
}
function parseReplayImport(raw){
  if(typeof raw!=="string"||raw.length>20_000_000)throw Error("import exceeds 20 MB");
  const x=JSON.parse(raw);
  if(!obj(x)||!safeLimits(x))throw Error("not a paper-only replay export");
  const base={importVerified:false,paperOnly:true,tradePermission:false,autoApply:false};
  if(x.schema==="mnq.phase15.report.v1"){
    if(!hash(x.report_id)||typeof x.synthetic!=="boolean"||!time(x.start)||!time(x.end)||
      Date.parse(x.start)>=Date.parse(x.end)||!code(x.source_class))throw Error("invalid replay report");
    return {...base,type:"REPORT",...scope(x),reportId:x.report_id,synthetic:x.synthetic,
      sourceClass:x.source_class,start:x.start,end:x.end,counts:counts(x.counts),
      marketComplete:x.market_minutes_complete===true,journalCompleteAttested:x.journal_complete_as_attested===true};
  }
  if(x.schema==="mnq.phase15.memory-export.v1"){
    if(count(x.chain_events)===null||!hash(x.chain_tip)||count(x.report_count)===null||
      !Array.isArray(x.report_summaries)||!Array.isArray(x.proposals)||!Array.isArray(x.rejected_or_disputed)||
      count(x.untrusted_reviews)===null||x.report_summaries.length!==x.report_count)throw Error("invalid memory export");
    const summaries=x.report_summaries.slice(-20).map(r=>{
      if(!hash(r?.report_id)||typeof r.synthetic!=="boolean"||!code(r.source_class))throw Error("invalid memory report");
      return {...scope(r),reportId:r.report_id,synthetic:r.synthetic,sourceClass:r.source_class,counts:counts(r.counts)};
    });
    const proposals=x.proposals.slice(0,50).map(p=>{
      if(!hash(p?.report_id)||!hash(p.finding_id)||!code(p.category)||
        p.status!=="REVIEWER_ATTESTED_PROPOSAL_ONLY"||p.autoApply!==false||p.requiresFounderApproval!==true)
        throw Error("invalid proposal disclosure");
      return {...scope(p),reportId:p.report_id,findingId:p.finding_id,category:p.category};
    });
    return {...base,type:"MEMORY",chainTip:x.chain_tip,events:x.chain_events,reports:x.report_count,
      proposalsReported:x.proposals.length,disputesReported:x.rejected_or_disputed.length,
      untrustedReviews:x.untrusted_reviews,summaries,proposals};
  }
  if(x.schema==="mnq.phase15.cursor.v1"){
    if(!time(x.cursor)||!Array.isArray(x.bars)||!Array.isArray(x.candidates))throw Error("invalid cursor export");
    const scoped=scope(x);
    // Refuse cursor imports that expose timestamps after the cursor.
    const before=t=>time(t)&&Date.parse(t)<=Date.parse(x.cursor);
    const availableBar=b=>obj(b)&&b.instrument===scoped.instrument&&b.contract===scoped.contract&&
      before(b.close_time)&&before(b.available_at)&&Date.parse(b.available_at)>=Date.parse(b.close_time)&&
      [b.open,b.high,b.low,b.close].every(v=>typeof v==="number"&&Number.isFinite(v)&&v>0);
    if(!x.bars.every(availableBar)||!x.candidates.every(c=>obj(c)&&c.instrument===scoped.instrument&&
      c.contract===scoped.contract&&before(c.available_at)&&before(c.decision_time)))throw Error("future or invalid cursor evidence");
    return {...base,type:"CURSOR",...scoped,cursor:x.cursor,visibleBars:x.bars.length,visibleCandidates:x.candidates.length,
      bars:x.bars.slice(-20).map(b=>({closeTime:b.close_time,open:b.open,high:b.high,low:b.low,close:b.close}))};
  }
  throw Error("unsupported Phase XV export");
}
module.exports={parseReplayImport};
