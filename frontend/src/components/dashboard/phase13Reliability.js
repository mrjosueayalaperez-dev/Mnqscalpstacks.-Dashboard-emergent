// Phase XIII: evidence-based, read-only reliability checks.
// No network, orders, risk mutations, automatic repairs or write access.
// All checks describe the supplied snapshot, not independent certification.
const AGENTS = Object.freeze(Array.from({length: 9}, (_, i) => 'A' + (i + 1)));
const LIMITS = Object.freeze({paperOnly: true, canPlaceOrders: false, canModifyRisk: false,
  canRestartServices: false, tradePermission: false, autoApply: false});
const isObj = x => x !== null && typeof x === 'object' && !Array.isArray(x);
const number = x => typeof x === 'number' && Number.isFinite(x);
const count = x => Number.isInteger(x) && x >= 0;
const stamp = x => typeof x === 'string' && /(?:Z|[+-]\d{2}:\d{2})$/.test(x) && Number.isFinite(Date.parse(x)) ? Date.parse(x) : null;
const upper = x => typeof x === 'string' ? x.toUpperCase() : '';
const policy = Object.freeze({contextMaxAgeSeconds: 120, feedMaxAgeSeconds: 120});
function diagnosticReport(payload, {now = Date.now(), expectedDailyMaxLoss = -600, expectedRiskCap = 369} = {}) {
  const p = isObj(payload) ? payload : {};
  const clockValid = number(now) && Math.abs(now) <= 8640000000000000;
  const checks = [];
  const add = (id, state, source, detail, owner, next) => checks.push({id,state,source,detail,owner,next});
  const ctx = isObj(p.agentContext) ? p.agentContext : {};
  const rep = isObj(p.agentReports) ? p.agentReports : {};
  const bridge = isObj(p.bridge) ? p.bridge : {};
  const op = isObj(p.operator) ? p.operator : {};
  const age = t => t === null || !clockValid ? null : (now-t)/1000;
  const ctxAge = age(stamp(ctx.generated_at));
  const cycleFresh = number(ctxAge) && ctxAge >= 0 && ctxAge <= policy.contextMaxAgeSeconds;
  add('agent-cycle', cycleFresh ? 'PASS' : ctxAge === null ? 'UNKNOWN' : 'FAIL',
    '/api/agent-context.generated_at', cycleFresh ? 'Timestamped recent cycle' : ctxAge === null ? 'Missing or invalid timestamp' : 'Stale or future-dated cycle', 'A1', 'Refresh the read-only context and verify server clock.');
  const rows = Array.isArray(ctx.agents) ? ctx.agents : [];
  for (const id of AGENTS) {
    const matches = rows.filter(a=>isObj(a)&&a.agent_id===id);
    const a = matches[0];
    let state='UNKNOWN', detail='No uniquely identified current agent report';
    if(matches.length>1){state='FAIL';detail='Duplicate agent identity';}
    else if(a){
      const status = upper(a.status);
      const cl = isObj(a.classifications) ? a.classifications : {};
      const bad = ['VIOLATION','DISCREPANCY','ERROR','DISCONNECTED','STALE','ATTENTION'];
      const badClaim = Object.entries(cl).some(([k,v])=>bad.includes(upper(k))&&number(v)&&v>0);
      const missingClaim = Object.entries(cl).some(([k,v])=>['UNVERIFIABLE','NO_DATA','UNKNOWN'].includes(upper(k))&&number(v)&&v>0);
      if(a.trade_permission===true || a.supporting_only===false){state='FAIL';detail='Unexpected authority in agent evidence';}
      else if(bad.includes(status)||badClaim){state='FAIL';detail='Agent reports '+(status||'adverse classification'); if(badClaim) detail+='; adverse evidence classification present';}
      else if(cycleFresh && ['OK','COMPLIANT','VALIDATED'].includes(status) && a.trade_permission===false && a.supporting_only===true && count(a.record_count) && a.record_count>0 && !missingClaim){
        state='PASS';detail='Fresh supporting-only cycle; '+a.record_count+' reported record(s)';
      } else detail='Status '+(status||'missing')+'; evidence incomplete, stale, or unverified';
    }
    add('agent-'+id,state,'/api/agent-context.agents',detail,id,'Inspect the named agent evidence; recheck through Connect.');
  }
  const envelopes = Array.isArray(rep.reports) ? rep.reports : [];
  let matching=0, signed=0, mismatched=0, differentCycle=0;
  for(const id of AGENTS){
    const es=envelopes.filter(e=>isObj(e)&&e.agent_id===id);
    const as=rows.filter(a=>isObj(a)&&a.agent_id===id);
    if(es.length>1){mismatched++;continue;}
    if(es.length!==1||as.length!==1)continue;
    const e=es[0], r=e.report, a=as[0];
    if(isObj(r)&&stamp(r.generated_at)!==null&&stamp(ctx.generated_at)!==null&&r.generated_at!==ctx.generated_at){differentCycle++;continue;}
    if(!isObj(r)||r.agent_id!==id||r.generated_at!==ctx.generated_at||r.status!==a.status||
       !count(r.record_count)||r.record_count!==a.record_count||r.trade_permission!==false||r.paper_only!==true||r.supporting_only!==true||e.trade_permission!==false){mismatched++;continue;}
    matching++;
    if(e.signed===true&&typeof e.signature==='string'&&e.signature&&typeof e.fingerprint==='string'&&e.fingerprint)signed++;
  }
  add('report-consistency',mismatched?'FAIL':matching===9&&cycleFresh?'PASS':'UNKNOWN','/api/agent-reports + agent-context',matching+'/9 matching metadata; '+mismatched+' conflicts; '+differentCycle+' different-cycle reports. '+signed+'/9 report signature present (not cryptographically verified here).','A8','Compare same-cycle envelopes; verify signatures with pinned Connect keys.');
  add('context-authority',ctx.trade_permission===true||ctx.supporting_only===false||ctx.paper_only===false||rep.trade_permission===true||rep.paper_only===false?'FAIL':
    ctx.trade_permission===false&&ctx.supporting_only===true&&ctx.paper_only===true&&rep.trade_permission===false&&rep.paper_only===true?'PASS':'UNKNOWN',
    '/api/agent-context + agent-reports','Envelope reports must be paper-only and supporting-only as applicable; no trade authority.','A9','Escalate authority violations; no permission changes.');
  add('signature-verification','UNKNOWN','Connect independent verification','Signature presence is not proof of verification; no independent verification result supplied.','A8','Obtain a signed Connect verification verdict; never export private seeds.');
  const f=bridge.connectivity?.feed;
  const fa=f?.price_age_seconds;
  const measuredAge = age(stamp(f?.price_source_ts));
  const checkedAge = age(stamp(f?.checked_at_et));
  // This bridge explicitly reads no live market data. Separate supplied
  // tape freshness from real-time CME verification and never conflate them.
  const tapeFail = f?.stale===true || (number(fa)&&(fa<0||fa>policy.feedMaxAgeSeconds)) ||
    (number(measuredAge)&&(measuredAge<0||measuredAge>policy.feedMaxAgeSeconds)) ||
    (number(checkedAge)&&(checkedAge<0||checkedAge>policy.feedMaxAgeSeconds));
  const tapePass = number(fa)&&fa>=0&&f?.stale===false&&f?.age_basis==='source_ts'&&
    number(measuredAge)&&measuredAge>=0&&number(checkedAge)&&checkedAge>=0;
  add('supplied-tape',tapeFail?'FAIL':tapePass?'PASS':'UNKNOWN',
    '/api/paper-bridge/status.connectivity.feed',
    'Supplied tape age at check: '+(number(fa)?fa+'s':'unknown')+'; source timestamp age now: '+(number(measuredAge)?Math.round(measuredAge)+'s':'unknown')+'. Diagnostic limit 120s, not a broker gate.','A2','Check source timestamp and supplied tape refresh.');
  const d=p.deployment;
  const label = typeof (d?.feed_label??d?.feed)==='string' ? (d.feed_label??d.feed) : '';
  const delayed = /delayed|yahoo|proxy|CFD/i.test(label);
  add('market-feed',delayed||d?.live_cme===false?'FAIL':'UNKNOWN',
    '/api/deployment + paper-bridge/status.connectivity.feed',
    'Deployment feed label: '+(label||'unknown')+'; bridge live_feed: '+String(f?.live_feed??'unknown')+'. No independent instrument-specific CME evidence supplied.','A2','Verify both ES and MNQ with source timestamps; delayed/proxy is not real-time CME.');
  const j=isObj(p.journal?.journal)?p.journal.journal:p.journal;
  const entries=Array.isArray(j?.entries)?j.entries:null;
  const total=j?.total;
  const shape=entries!==null&&count(total)&&total>=entries.length;
  const invalid=entries?.filter(e=>!isObj(e)||stamp(e.ts??e.time??e.timestamp??e.entry?.ts)===null||typeof (e.kind??e.event??e.action)!=='string').length;
  add('journal-read',entries===null?'UNKNOWN':invalid>0||(count(total)&&total<entries.length)?'FAIL':shape?'PASS':'UNKNOWN',
    '/api/paper-bridge/journal','Returned '+(entries?.length??'unknown')+' rows of '+(count(total)?total:'unknown')+'; invalid rows '+(invalid??'unknown')+'. Bounded tail cannot prove complete history.','A8','Read bounded journal; reconcile full export before asserting continuity.');
  const jf=op.journal_failures;
  add('persistence',op.persistence_ok===false||(count(jf)&&jf>0)?'FAIL':op.persistence_ok===true&&jf===0?'PASS':'UNKNOWN',
    '/api/operator/state','Persistence '+String(op.persistence_ok??'unknown')+'; reported journal failures '+(count(jf)?jf:'unknown')+'.','A9','Check persistent storage and restart read-back; never reset or delete records.');
  const risk=bridge.risk;
  const daily=risk?.max_daily_loss, cap=risk?.strategy_b_paper_profile?.risk_cap_dollars;
  const dq=bridge.paper?.position?.qty;
  const explicitPaper=bridge.environment==='PAPER'&&bridge.paper?.fills_source==='SIMULATED'&&bridge.connectivity?.provider==='NOT_CONNECTED';
  add('paper-boundary',bridge.environment&&bridge.environment!=='PAPER'||bridge.paper?.fills_source&&bridge.paper.fills_source!=='SIMULATED'||bridge.connectivity?.provider&&bridge.connectivity.provider!=='NOT_CONNECTED'?'FAIL':explicitPaper?'PASS':'UNKNOWN',
    '/api/paper-bridge/status','Bridge reports '+(bridge.environment??'unknown')+'; fills '+(bridge.paper?.fills_source??'unknown')+'; provider '+(bridge.connectivity?.provider??'unknown')+'.','A9','Verify execution isolation; do not connect or arm accounts.');
  add('risk-config',number(daily)&&daily!==expectedDailyMaxLoss||number(cap)&&cap!==expectedRiskCap||number(dq)&&Math.abs(dq)>1?'FAIL':
    number(daily)&&daily===expectedDailyMaxLoss&&cap===expectedRiskCap&&number(dq)&&Math.abs(dq)<=1?'PASS':'UNKNOWN',
    '/api/paper-bridge/status.risk','Reported daily limit '+(daily??'unknown')+'; planned cap '+(cap??'unknown')+'; bridge qty '+(dq??'unknown')+'. Checks against supplied baseline; combined exposure not proven.','A9','Escalate any mismatch to founder; never change limits.');
  add('bridge-blocks',risk?.recovery_block||risk?.consistency_block?'FAIL':
    isObj(risk)&&risk.recovery_block===null&&risk.consistency_block===null?'PASS':'UNKNOWN',
    '/api/paper-bridge/status.risk','Recovery / consistency block: '+(risk?.recovery_block||risk?.consistency_block?'reported':risk?.recovery_block===null&&risk?.consistency_block===null?'none reported':'unknown')+'.','A9','Investigate existing blocks; do not clear or restart automatically.');
  // Bridge and operator snapshots are not atomically captured. Differences
  // are discrepancies to investigate, not a definitive fill reconciliation.
  const bqty=bridge.paper?.position?.qty, oqty=op.position?.qty;
  const bpn=bridge.risk?.daily_pnl, opn=op.daily_pnl;
  const have=number(bqty)&&number(oqty)&&number(bpn)&&number(opn);
  add('paper-crosscheck',have?(bqty!==oqty||Math.abs(bpn-opn)>0.005?'FAIL':'PASS'):'UNKNOWN',
    '/api/operator/state + paper-bridge/status','Non-atomic snapshots: bridge qty/PnL '+(bqty??'?')+'/'+(bpn??'?')+'; operator '+(oqty??'?')+'/'+(opn??'?')+'.','A8','Refresh both snapshots; reconcile by execution IDs if discrepancy persists.');
  add('sim101-reconciliation','UNKNOWN','Independent NinjaTrader Sim101 export','No independently verified Sim101 account, fill or position evidence in Phase XI payload.','A8','Compile AddOn and reconcile a read-only Sim101 export on Windows.');
  add('durable-learning','UNKNOWN','Restart acceptance evidence','No before/after restart evidence supplied.','A1','Verify persistent mission and learning records after a controlled restart.');
  const totals={pass:0,fail:0,unknown:0}; checks.forEach(c=>totals[c.state.toLowerCase()]++);
  const status=totals.fail?'ISSUES_FOUND':totals.unknown?'PARTIALLY_UNVERIFIABLE':'HEALTHY_AS_SUPPLIED';
  return {checkedAt:clockValid?new Date(now).toISOString():null,status,checks,totals,
    coveragePercent:Math.round(100*(totals.pass+totals.fail)/checks.length),
    passedPercent:Math.round(100*totals.pass/checks.length),
    recoveryPlan:checks.filter(c=>c.state!=='PASS').map(c=>({id:c.id,owner:c.owner,action:c.next,autoApply:false})),
    note:'Coverage and passed checks are not probabilities, trade advice or independent certification. Read-only evidence; no orders.',
    ...LIMITS};
}
module.exports={AGENTS,LIMITS,policy,diagnosticReport};
