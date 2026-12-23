const {test}=require('node:test');
const assert=require('node:assert/strict');
const e=require('../src/components/dashboard/phase14Evidence');
const {phase12Section}=require('../src/components/dashboard/phase12Optimization');
const t='2026-12-23T14:00:00Z', t2='2026-12-23T14:01:00Z';
const make=(seq,kind,inst='MNQ',signal='signal-1',time=t,inner={})=>({
  seq,kind,ts:time,signal_id:signal,entry:{
    id:'row-'+seq,symbol:inst,ts:time,action:kind==='EXECUTION'?'BUY':kind,
    bridge:{signal_id:signal,reason:'NOT_QUALIFIED',risk_decision:{outcome:'REJECTED'}},
    ...inner
  }
});
const entry=(seq,inst='MNQ',signal='signal-1',time=t)=>make(seq,'EXECUTION',inst,signal,time,
  {fill_price:27800,sl_price:27795,tp_price:27810,qty:1,fill_price_source:'SIMULATED'});
const exit=(seq,inst='MNQ',signal='signal-1',time=t2)=>make(seq,'EXIT',inst,signal,time,
  {fill_price:27810,exit_pnl:20});
const payload=(rows,total=rows.length)=>({journal:{journal:{entries:rows,total}},deployment:{feed_label:'DELAYED-ESTIMATE'}});
const env=(id,timestamp=t)=>({agent_id:id,trade_permission:false,signed:true,signature:'fixture',
  report:{agent_id:id,generated_at:timestamp,trade_permission:false,paper_only:true,supporting_only:true}});
const trace=p=>e.journalTrace(p);
test('capture uses six endpoints once and no other calls',async()=>{
  const paths=[];let tick=0;
  const r=await e.captureEvidenceCycle(async p=>{paths.push(p);return {ok:true};},{wall:()=>Date.parse(t),mono:()=>tick++});
  assert.deepEqual(paths,e.SOURCES.map(x=>x[1]));assert.equal(r.evidenceCapture.timings.length,6);
  assert.ok(r.evidenceCapture.timings.every(x=>x.ms!==null&&x.status==='RECEIVED'));
});
test('endpoint failure stays missing, no secrets exported, failures not counted successful',async()=>{
  const r=await e.captureEvidenceCycle(async p=>{
    if(p==='/agent-context')throw new Error('private-key-secret');return {};
  });
  assert.equal(r.agentContext,null);
  const packet=e.evidencePacket(r);
  assert.equal(packet.timings.find(x=>x.component==='/agent-context').status,'UNAVAILABLE');
  assert.equal(packet.successfulTimings.length,5);
  assert.doesNotMatch(JSON.stringify(packet),/private-key-secret/);
});
test('invalid body does not become a healthy endpoint',async()=>{
  const r=await e.captureEvidenceCycle(async p=>p==='/operator/state'?[]:null);
  assert.equal(r.operator,null);assert.equal(r.evidenceCapture.timings[0].status,'INVALID_BODY');
  assert.equal(e.evidencePacket(r).successfulTimings.length,0);
});
test('clock reversal produces no latency instead of negative',async()=>{
  let tick=100;
  const r=await e.captureEvidenceCycle(async()=>({}),{mono:()=>tick--});
  assert.ok(r.evidenceCapture.timings.every(x=>x.ms===null));
});
test('Phase12 receives measured client latencies, never model or signal latency',async()=>{
  let k=0; const r=await e.captureEvidenceCycle(async()=>({}),{mono:()=>k+=500});
  const packet=e.evidencePacket(r);
  assert.ok(packet.successfulTimings.every(x=>x.component.startsWith('GET ')));
  assert.equal(phase12Section({timings:packet.successfulTimings}).statuses.performance,'OPTIMIZATIONS_PROPOSED');
});
test('missing response not a zero-trade session',()=>{const r=trace(null);assert.equal(r.status,'UNAVAILABLE');assert.equal(r.returned,null);});
test('empty actual response distinguishes no returned rows',()=>{const r=trace(payload([],0));assert.equal(r.returned,0);assert.equal(r.total,0);});
test('nested production envelope exposes numeric paper levels, no TP2',()=>{
  const r=e.normalizeRow(entry(1));assert.equal(r.entry,27800);assert.equal(r.stop,27795);assert.equal(r.target,27810);assert.equal(r.priceSource,'SIMULATED');assert.equal(r.verified,false);assert.ok(!('tp2' in r));
});
test('entry object never coerced to a numeric price',()=>{const r=e.normalizeRow(make(1,'EXECUTION'));assert.equal(r.entry,null);});
test('flat record remains supported',()=>{const r=e.normalizeRow({seq:1,id:'x',kind:'EXECUTION',ts:t,symbol:'ES',signal_id:'s',fill_price:6000});assert.equal(r.instrument,'ES');assert.equal(r.entry,6000);});
test('missing instrument is never relabeled MNQ',()=>{const r=trace(payload([make(1,'REJECTION',null)]));assert.equal(r.byInstrument.UNKNOWN,1);assert.equal(r.byInstrument.MNQ,0);assert.equal(r.traces.length,0);});
test('conflicting symbol and conflicting signal IDs do not group',()=>{
  const a=entry(1); a.symbol='ES'; const b=entry(2); b.entry.bridge.signal_id='other';
  const r=trace(payload([a,b]));assert.equal(r.identityConflicts,2);assert.equal(r.traces.length,0);
});
test('MNQ and ES with same signal ID remain separated',()=>{
  const r=trace(payload([entry(1,'ES'),entry(2,'MNQ'),exit(3,'ES')]));
  assert.equal(r.traces.length,2);assert.equal(r.traces.find(x=>x.instrument==='ES').status,'ENTRY_EXIT_RECORDED');
  assert.equal(r.traces.find(x=>x.instrument==='MNQ').status,'ENTRY_ONLY_IN_TAIL');
});
test('entry and exit linked by exact identity/time, not broker reconciled',()=>{
  const r=trace(payload([exit(2),entry(1)],1000));assert.equal(r.coverage,'BOUNDED_TAIL');
  assert.equal(r.traces[0].status,'ENTRY_EXIT_RECORDED');assert.equal(r.traces[0].independentReconciliation,false);
});
test('entry-only and exit-only are not open or orphaned positions',()=>{
  assert.equal(trace(payload([entry(1)])).traces[0].status,'ENTRY_ONLY_IN_TAIL');
  assert.equal(trace(payload([exit(1)])).traces[0].status,'EXIT_ONLY_IN_TAIL');
});
test('rejection is not automatically missed even if paused',()=>{
  const r=make(1,'REJECTION');r.entry.bridge.reason='AUTOMATION_PAUSED';
  const x=trace(payload([r])).traces[0];assert.equal(x.status,'REJECTION_ONLY_IN_TAIL');assert.equal(x.missedOpportunity,null);
});
test('no invented signal time or late-entry conclusion',()=>{const r=e.normalizeRow(entry(1));assert.equal(r.sourceSignalTime,null);});
test('bad timestamp and missing identity are rejected',()=>{
  const rows=[entry(1,'MNQ','s','bad'),{kind:'EXECUTION',ts:t,entry:{symbol:'ES'}}];
  assert.equal(trace(payload(rows)).invalid,2);
});
test('duplicate identical sequence is counted only once',()=>{
  const a=entry(1);const r=trace(payload([a,a]));assert.equal(r.duplicates,1);assert.equal(r.rows.length,1);
});
test('conflicting copies excluded instead of choosing one',()=>{
  const a=entry(1),b=entry(1);b.entry.fill_price=500;
  const r=trace(payload([a,b]));assert.equal(r.conflictingDuplicates,1);assert.equal(r.rows.length,0);
});
test('same record id with different sequence is ambiguous',()=>{
  const a=entry(1),b=entry(2);b.entry.id=a.entry.id;
  const r=trace(payload([a,b]));assert.equal(r.conflictingDuplicates,1);assert.equal(r.rows.length,0);
});
test('multiple entries or exit before entry require investigation',()=>{
  assert.equal(trace(payload([entry(1),entry(2)])).traces[0].status,'INVESTIGATE_TRACE');
  assert.equal(trace(payload([entry(1,'ES','s',t2),exit(2,'ES','s',t)])).traces[0].status,'INVESTIGATE_TRACE');
});
test('total inconsistent cannot claim complete',()=>{assert.equal(trace(payload([entry(1)],0)).coverage,'INCONSISTENT_TOTAL');});
test('signature presence and report participation do not verify conclusions',()=>{
  const p={agentReports:{reports:[env('A1'),env('A2')]}};
  const f=e.suppliedFindings(p);assert.equal(f.length,2);assert.equal(f[0].verified,false);assert.equal(f[0].signaturePresent,true);
  assert.equal(phase12Section({findings:f}).statuses.collective,'INCOMPLETE_PARTICIPATION');
});
test('duplicate and authority-violating agent envelopes excluded',()=>{
  const bad=env('A3');bad.report.trade_permission=true;
  assert.deepEqual(e.suppliedFindings({agentReports:{reports:[env('A1'),env('A1'),bad,env('A2','bad')]}}),[]);
});
test('packet is allowlisted, without raw records, prompt, secrets, or live claim',()=>{
  const a=entry(1);a.entry.password='example-secret';a.entry.prompt='raw-prompt';
  const p=payload([a]);p.deployment={live_cme:true};
  const r=e.evidencePacket(p);const serialized=JSON.stringify(r);
  assert.doesNotMatch(serialized,/example-secret|raw-prompt/);
  assert.equal(r.feed,'INSTRUMENT_SPECIFIC_REALTIME_UNVERIFIED');assert.equal(r.machineVerified,false);
  assert.equal(r.canPlaceOrders,false);assert.equal(r.canModifyRisk,false);
});
test('missing outcome datasets deliberately do not become scoring samples',()=>{
  const p=e.evidencePacket(payload([entry(1)]));assert.ok(p.gaps.some(g=>g.includes('no benchmark')));
  assert.equal(phase12Section({findings:p.participants,timings:p.successfulTimings}).statuses.benchmarking,'NO_RECORDS_SUPPLIED');
});
test('input snapshot not mutated',()=>{
  const p=payload([exit(2),entry(1)]);const before=JSON.stringify(p);e.evidencePacket(p);assert.equal(JSON.stringify(p),before);
});
