const {test}=require('node:test');
const assert=require('node:assert/strict');
const {diagnosticReport}=require('../src/components/dashboard/phase13Reliability');
const {agentReportsFrom}=require('../src/components/dashboard/phase11Integration');
const {operationsSection}=require('../src/components/dashboard/missionOrchestrator');
const now=Date.parse('2026-12-23T15:00:00Z');
const time=new Date(now-1000).toISOString();
function fixture(){
  const agents=Array.from({length:9},(_,i)=>({agent_id:'A'+(i+1),status:'OK',record_count:1,
    classifications:{},trade_permission:false,supporting_only:true,records:[{}]}));
  return {
    agentContext:{generated_at:time,agents,paper_only:true,supporting_only:true,trade_permission:false},
    agentReports:{generated_at:time,paper_only:true,trade_permission:false,reports:agents.map(a=>({
      agent_id:a.agent_id,role:'fixture-role',trade_permission:false,signed:false,
      report:{...a,generated_at:time,paper_only:true}
    }))},
    bridge:{environment:'PAPER',paper:{position:{qty:0},fills_source:'SIMULATED'},
      connectivity:{provider:'NOT_CONNECTED',feed:{price_age_seconds:1,price_source_ts:time,checked_at_et:time,age_basis:'source_ts',stale:false,live_feed:false}},
      risk:{daily_pnl:0,max_daily_loss:-600,strategy_b_paper_profile:{risk_cap_dollars:369},recovery_block:null,consistency_block:null}},
    operator:{persistence_ok:true,journal_failures:0,daily_pnl:0,position:{qty:0}},
    journal:{journal:{entries:[{action:'EXECUTED',ts:time,id:'fixture'}],total:20}},
    deployment:{live_cme:true,feed_label:'CME claimed by deployment'}
  };
}
const run=p=>diagnosticReport(p,{now});
const check=(r,id)=>r.checks.find(c=>c.id===id).state;
test('complete fixture: no independent certification or live CME PASS',()=>{
  const r=run(fixture()); assert.equal(r.status,'PARTIALLY_UNVERIFIABLE');
  assert.equal(r.totals.fail,0); assert.equal(check(r,'agent-A9'),'PASS');
  assert.equal(check(r,'market-feed'),'UNKNOWN'); assert.equal(check(r,'signature-verification'),'UNKNOWN');
  assert.equal(check(r,'sim101-reconciliation'),'UNKNOWN'); assert.equal(check(r,'durable-learning'),'UNKNOWN');
  assert.equal(r.totals.pass+r.totals.fail+r.totals.unknown,r.checks.length);
});
test('no evidence never looks healthy',()=>{const r=run(null);assert.equal(r.totals.pass,0);assert.equal(r.totals.fail,0);assert.equal(r.coveragePercent,0);});
test('malformed evidence safely produces report',()=>{assert.doesNotThrow(()=>run({agentContext:{agents:[null,1,[]]},agentReports:{reports:[null]},journal:{entries:[null]}}));});
test('stale agent cycle invalidates evidence',()=>{const p=fixture();const r=diagnosticReport(p,{now:now+121000});assert.equal(check(r,'agent-cycle'),'FAIL');assert.equal(check(r,'agent-A1'),'UNKNOWN');assert.equal(check(r,'supplied-tape'),'FAIL');});
test('future agent timestamp fails',()=>{const p=fixture();p.agentContext.generated_at=new Date(now+1000).toISOString();assert.equal(check(run(p),'agent-cycle'),'FAIL');});
test('missing agent stays unknown',()=>{const p=fixture();p.agentContext.agents.pop();assert.equal(check(run(p),'agent-A9'),'UNKNOWN');});
test('duplicate agent fails',()=>{const p=fixture();p.agentContext.agents.push(p.agentContext.agents[0]);assert.equal(check(run(p),'agent-A1'),'FAIL');});
test('A8 adverse classification surfaces',()=>{const p=fixture();p.agentContext.agents[7].classifications.DISCREPANCY=1;assert.equal(check(run(p),'agent-A8'),'FAIL');});
test('A9 trade authority explicitly fails',()=>{const p=fixture();p.agentContext.agents[8].trade_permission=true;assert.equal(check(run(p),'agent-A9'),'FAIL');});
test('envelope authority violation explicitly fails',()=>{const p=fixture();p.agentReports.trade_permission=true;assert.equal(check(run(p),'context-authority'),'FAIL');});
test('signature presence never certifies validity',()=>{const p=fixture();p.agentReports.reports.forEach(e=>{e.signed=true;e.signature='not-verified';e.fingerprint='fixture'});assert.equal(check(run(p),'signature-verification'),'UNKNOWN');});
test('same-cycle report conflict fails',()=>{const p=fixture();p.agentReports.reports[0].report.status='ERROR';assert.equal(check(run(p),'report-consistency'),'FAIL');});
test('different cycles cannot prove a conflict',()=>{const p=fixture();p.agentReports.reports[0].report.generated_at=new Date(now-2000).toISOString();assert.equal(check(run(p),'report-consistency'),'UNKNOWN');});
test('delayed or proxy feed fails real-time check',()=>{const p=fixture();p.deployment={live_cme:false,feed_label:'DELAYED-ESTIMATE'};assert.equal(check(run(p),'market-feed'),'FAIL');assert.equal(check(run(p),'supplied-tape'),'PASS');});
test('tape with no source timestamp cannot pass',()=>{const p=fixture();delete p.bridge.connectivity.feed.price_source_ts;assert.equal(check(run(p),'supplied-tape'),'UNKNOWN');});
test('bounded journal is not complete history',()=>{const r=run(fixture());assert.equal(check(r,'journal-read'),'PASS');assert.match(r.checks.find(c=>c.id==='journal-read').detail,/cannot prove complete history/);});
test('malformed journal timestamp fails',()=>{const p=fixture();p.journal.journal.entries[0].ts='bad';assert.equal(check(run(p),'journal-read'),'FAIL');});
test('journal total below rows fails',()=>{const p=fixture();p.journal.journal.total=0;assert.equal(check(run(p),'journal-read'),'FAIL');});
test('persistence failure visible',()=>{const p=fixture();p.operator.journal_failures=1;assert.equal(check(run(p),'persistence'),'FAIL');});
test('risk mismatch reported, no mutation',()=>{const p=fixture();p.bridge.risk.max_daily_loss=-300;const before=JSON.stringify(p);const r=run(p);assert.equal(check(r,'risk-config'),'FAIL');assert.equal(JSON.stringify(p),before);assert.equal(r.canModifyRisk,false);});
test('non-paper provider fails',()=>{const p=fixture();p.bridge.connectivity.provider='UNEXPECTED';assert.equal(check(run(p),'paper-boundary'),'FAIL');});
test('consistency block exposed',()=>{const p=fixture();p.bridge.risk.consistency_block={kind:'fixture'};assert.equal(check(run(p),'bridge-blocks'),'FAIL');});
test('PnL divergence surfaces',()=>{const p=fixture();p.operator.daily_pnl=42;assert.equal(check(run(p),'paper-crosscheck'),'FAIL');});
test('invalid clock stays honest',()=>{const r=diagnosticReport(fixture(),{now:1e100});assert.equal(r.checkedAt,null);assert.equal(check(r,'agent-cycle'),'UNKNOWN');});
test('recovery suggestions are non-executable',()=>{const r=run(null);assert.ok(r.recoveryPlan.length);assert.ok(r.recoveryPlan.every(x=>x.autoApply===false));assert.equal(r.canPlaceOrders,false);assert.equal(r.canRestartServices,false);assert.equal(r.tradePermission,false);});
test('existing phase XI adapter now reads actual agent envelope',()=>{const r=agentReportsFrom(fixture());assert.equal(r.length,9);assert.deepEqual(r[0],{agent:'A1',status:'OK',signed:false,timestamp:time,records:1});});
test('old flat adapter still supported',()=>{assert.equal(agentReportsFrom({agentReports:[{agent:'A1',status:'OK'}]})[0].agent,'A1');});
test('mission control sees supplied diagnostic status',()=>{assert.equal(operationsSection({diagnostic:run(fixture())}).diagnosticStatus,'PARTIALLY_UNVERIFIABLE');});
module.exports={fixture,now};
