// Phase XIV: measure and normalize evidence already returned by six read-only GETs.
// Capture is ephemeral until an operator explicitly exports a bounded snapshot.
// No trade signals, execution authority, storage writes, or self-modification.
const LIMITS = Object.freeze({ paperOnly:true, tradePermission:false, canPlaceOrders:false,
  canModifyRisk:false, canModifyStrategy:false, autoApply:false, independentVerification:false });
const SOURCES = Object.freeze([
  ['operator','/operator/state'], ['agentContext','/agent-context'],
  ['agentReports','/agent-reports'], ['journal','/paper-bridge/journal?limit=200'],
  ['deployment','/deployment'], ['bridge','/paper-bridge/status'],
].map(Object.freeze));
const obj = v => v && typeof v==='object' && !Array.isArray(v);
const num = v => typeof v==='number'&&Number.isFinite(v)?v:null;
const int = v => Number.isSafeInteger(v)&&v>=0;
const iso = v => typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(v)&&Number.isFinite(Date.parse(v))?v:null;
const safeId = v => typeof v==='string'&&/^[A-Za-z0-9_.:@-]{1,160}$/.test(v)?v:null;
const code = v => typeof v==='string'&&/^[A-Z0-9_-]{1,64}$/.test(v)?v:null;
const symbol = v => ['MNQ','ES'].includes(v)?v:null;
const validTime = v => Number.isFinite(v)&&Math.abs(v)<=8640000000000000;
const clockIso = v => validTime(v)?new Date(v).toISOString():null;
const ms = (start,end) => Number.isFinite(start)&&Number.isFinite(end)&&end>=start?Math.round((end-start)*10)/10:null;

async function captureEvidenceCycle(get, {wall=Date.now, mono=()=>performance.now()}={}) {
  const startedAt = clockIso(wall());
  const results = await Promise.all(SOURCES.map(async ([key,path]) => {
    const start=mono(); let data=null, status='UNAVAILABLE';
    try {
      const value=await get(path);
      if(obj(value)||(key==='journal'&&Array.isArray(value))){data=value;status='RECEIVED';}
      else status='INVALID_BODY';
    } catch { /* no raw exception, auth headers, or credentials in diagnostics */ }
    const elapsed=ms(start,mono());
    return { key,data,timing:{component:path, ms:elapsed, status, receivedAt:clockIso(wall()), measurement:'CLIENT_GET_ROUND_TRIP'} };
  }));
  return { ...Object.fromEntries(results.map(r=>[r.key,r.data])),
    evidenceCapture:{startedAt, completedAt:clockIso(wall()), timings:results.map(r=>r.timing)} };
}

// The backend's journal API wraps inner entries in {seq,ts,kind,signal_id,entry}.
// Never confuse the nested entry object with an entry price.
function unwrapJournalRow(row) {
  if(!obj(row)) return null;
  if(!obj(row.entry)) return row;
  return { ...row.entry,
    kind:row.kind??row.entry.kind, ts:row.ts??row.entry.ts,
    seq:row.seq??row.entry.seq, signal_id:row.signal_id??row.entry.signal_id };
}
function journalEnvelope(payload) {
  const j=payload?.journal;
  if(Array.isArray(j)) return {entries:j,total:null};
  if(Array.isArray(j?.journal?.entries)) return {entries:j.journal.entries,total:j.journal.total};
  if(Array.isArray(j?.entries)) return {entries:j.entries,total:j.total};
  return null;
}
function normalizeRow(row) {
  const e=unwrapJournalRow(row);
  if(!e)return null;
  const inner=obj(row.entry)?row.entry:row;
  const ids=[row.signal_id,inner.signal_id,inner.bridge?.signal_id,inner.source_alert?.signal_id].filter(v=>v!=null);
  const sig=safeId(ids[0]);
  const idConflict=ids.some(v=>safeId(v)!==sig||!safeId(v));
  const syms=[row.symbol,row.instrument,inner.symbol,inner.instrument].filter(v=>v!=null);
  const inst=symbol(syms[0]);
  const symbolConflict=syms.some(v=>symbol(v)!==inst||!symbol(v));
  const seq=int(row.seq)?row.seq:null;
  const recordId=safeId(inner.id);
  const time=iso(row.ts??inner.ts);
  const kind=code(row.kind??inner.kind??inner.event??inner.action);
  if(!time||!kind||(!recordId&&seq===null))return null;
  const decision=inner.bridge?.risk_decision??inner.risk_decision;
  const qualification=decision?.detail?.qualification_status??inner.qualification_status;
  return { seq,recordId,time,kind,instrument:symbolConflict?null:inst,signalId:idConflict?null:sig,
    identityConflict:idConflict||symbolConflict, side:['BUY','SELL','LONG','SHORT'].includes(inner.action)?inner.action:
      ['BUY','SELL','LONG','SHORT'].includes(inner.side)?inner.side:null,
    quantity:num(inner.qty),entry:kind==='EXECUTION'?num(inner.fill_price):null,
    stop:kind==='EXECUTION'?num(inner.sl_price):null,target:kind==='EXECUTION'?num(inner.tp_price):null,
    exit:kind==='EXIT'?num(inner.fill_price??inner.exit_price):null,
    exitPnl:kind==='EXIT'?num(inner.exit_pnl??inner.realized_pnl??inner.pnl):null,
    reason:code(inner.bridge?.reason??decision?.reason??inner.exit_reason??inner.reason),
    qualification: ['qualified','not_qualified','qualified_alert_reported'].includes(qualification)?qualification:null,
    analystDisposition:code(inner.bridge?.analyst_disposition),
    riskOutcome:code(decision?.outcome), priceSource:code(inner.fill_price_source),
    strategyId:safeId(inner.bridge?.strategy_id??inner.source_alert?.strategy_id),
    // No source timestamp inferred from receipt time, no TP2 or P&L imagined.
    sourceSignalTime:iso(inner.signal_ts??inner.signalTime),
    source:'PAPER_BRIDGE_JOURNAL', verified:false };
}

function journalTrace(payload) {
  const j=journalEnvelope(payload);
  if(!j)return {status:'UNAVAILABLE', returned:null,total:null,rows:[],traces:[],invalid:0,duplicates:0,
    conflictingDuplicates:0, identityConflicts:0,coverage:'UNKNOWN',
    byInstrument:{MNQ:0,ES:0,UNKNOWN:0}};
  const entries=j.entries;
  const normalized=entries.map(normalizeRow);
  const seen=new Map(), rejected=new Set(), recordKeys=new Map();let invalid=0,duplicates=0,conflictingDuplicates=0;
  for(const r of normalized){
    if(!r){invalid++;continue;}
    const key=r.seq===null?'id:'+r.recordId:'seq:'+r.seq;
    if(seen.has(key)){
      duplicates++;
      if(JSON.stringify(seen.get(key))!==JSON.stringify(r)){conflictingDuplicates++;rejected.add(key);}
    } else seen.set(key,r);
    if(r.recordId){
      const prior=recordKeys.get(r.recordId);
      if(prior&&prior!==key){
        duplicates++;
        conflictingDuplicates++;
        rejected.add(prior);
        rejected.add(key);
      }else recordKeys.set(r.recordId,key);
    }
  }
  // Conflicting copies are excluded, never pick a winning version.
  const rows=[...seen.entries()].filter(([k])=>!rejected.has(k)).map(([,r])=>r)
    .sort((a,b)=>Date.parse(a.time)-Date.parse(b.time)||(a.seq??0)-(b.seq??0));
  const byInstrument={MNQ:0,ES:0,UNKNOWN:0};
  const groups=new Map();
  let identityConflicts=0;
  for(const r of rows){
    byInstrument[r.instrument||'UNKNOWN']++;
    if(r.identityConflict)identityConflicts++;
    if(!r.instrument||!r.signalId||r.identityConflict)continue;
    const key=JSON.stringify([r.instrument,r.signalId]);
    if(!groups.has(key))groups.set(key,[]);
    groups.get(key).push(r);
  }
  const traces=[...groups.values()].map(events=>{
    const executions=events.filter(r=>r.kind==='EXECUTION');
    const exits=events.filter(r=>r.kind==='EXIT');
    const rejections=events.filter(r=>r.kind==='REJECTION');
    const anomalies=executions.length>1||exits.length>1||
      (executions.length===1&&exits.length===1&&Date.parse(exits[0].time)<Date.parse(executions[0].time));
    let status='CONTEXT_ONLY_IN_TAIL';
    if(anomalies)status='INVESTIGATE_TRACE';
    else if(executions.length&&exits.length)status='ENTRY_EXIT_RECORDED';
    else if(executions.length)status='ENTRY_ONLY_IN_TAIL';
    else if(exits.length)status='EXIT_ONLY_IN_TAIL';
    else if(rejections.length)status='REJECTION_ONLY_IN_TAIL';
    return {instrument:events[0].instrument,signalId:events[0].signalId,
      status,events:events.length,executions:executions.length,exits:exits.length,
      rejections:rejections.length,first:events[0].time,last:events.at(-1).time,
      // This is only an ID/time association in one bounded paper journal.
      independentReconciliation:false,missedOpportunity:null };
  }).sort((a,b)=>Date.parse(b.last)-Date.parse(a.last));
  const total=int(j.total)?j.total:null;
  const coverage=total===null?'UNKNOWN':total<entries.length?'INCONSISTENT_TOTAL':
    total>entries.length?'BOUNDED_TAIL':'ALL_ROWS_REPORTED_NOT_INDEPENDENTLY_PROVEN';
  return {status:invalid||duplicates||identityConflicts||coverage==='INCONSISTENT_TOTAL'?'ISSUES_IN_OBSERVED_ROWS':'OBSERVED_TAIL',
    returned:entries.length,total,rows,traces,invalid,duplicates,conflictingDuplicates,identityConflicts,coverage,byInstrument};
}

function suppliedFindings(payload) {
  const report=payload?.agentReports;
  if(!Array.isArray(report?.reports))return [];
  const seen=new Set(), out=[];
  const occurrences=new Map();
  for(const e of report.reports)if(obj(e)&&typeof e.agent_id==='string')occurrences.set(e.agent_id,(occurrences.get(e.agent_id)||0)+1);
  // Presence only. Signed boolean/bytes from the source are not verification.
  for(const e of report.reports){
    if(!obj(e)||!/^A[1-9]$/.test(e.agent_id)||occurrences.get(e.agent_id)!==1||e.report?.agent_id!==e.agent_id||
       !iso(e.report?.generated_at)||e.trade_permission!==false||e.report?.trade_permission!==false||
       e.report?.paper_only!==true||e.report?.supporting_only!==true||seen.has(e.agent_id))continue;
    seen.add(e.agent_id);
    out.push({participant:e.agent_id,time:e.report.generated_at,source:'agent-reports',
      verified:false, signaturePresent:e.signed===true&&typeof e.signature==='string'&&e.signature.length>0});
  }
  return out;
}
function evidencePacket(payload) {
  const journal=journalTrace(payload);
  const capture=payload?.evidenceCapture;
  // Only fixed, allow-listed endpoints and scalar measurements are exported.
  const timings=SOURCES.flatMap(([,path])=>{
    const matching=Array.isArray(capture?.timings)?capture.timings.filter(t=>t?.component===path):[];
    if(matching.length!==1)return [];
    const t=matching[0];
    const status=['RECEIVED','UNAVAILABLE','INVALID_BODY'].includes(t.status)?t.status:'UNKNOWN';
    return [{component:path,ms:num(t.ms)!==null&&t.ms>=0?t.ms:null,status,
      receivedAt:iso(t.receivedAt),measurement:'CLIENT_GET_ROUND_TRIP'}];
  });
  const participants=suppliedFindings(payload);
  const label=payload?.deployment?.feed_label??payload?.deployment?.feed;
  const feed=/delayed|yahoo|proxy|cfd/i.test(typeof label==='string'?label:'')?'DELAYED_OR_PROXY_AS_REPORTED':
    'INSTRUMENT_SPECIFIC_REALTIME_UNVERIFIED';
  const gaps=[
    'Independent market replay and qualification data: not supplied; missed/late entries unverified.',
    'NinjaTrader Sim101 independent fills: not supplied.',
    'Verified outcome and independently validated mistake datasets: not supplied; no benchmark or learning score.',
    'No persistent frontend evidence store: export is an operator-held snapshot.',
  ];
  return {schema:'mnq.phase14.evidence.v1',captureStartedAt:iso(capture?.startedAt),
    captureCompletedAt:iso(capture?.completedAt),
    journal,timings,participants,feed,gaps,
    successfulTimings:timings.filter(t=>t.status==='RECEIVED'&&t.ms!==null).map(t=>({component:'GET '+t.component,ms:t.ms})),
    machineVerified:false, ...LIMITS };
}
module.exports={LIMITS,SOURCES,captureEvidenceCycle,unwrapJournalRow,normalizeRow,journalTrace,suppliedFindings,evidencePacket};
