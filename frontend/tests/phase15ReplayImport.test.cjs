const {test}=require("node:test");
const assert=require("node:assert/strict");
const {parseReplayImport}=require("../src/components/dashboard/phase15ReplayImport");
const limits={paperOnly:true,tradePermission:false,canPlaceOrders:false,canModifyRisk:false,canModifyStrategy:false,autoApply:false};
const t="2026-12-23T14:00:00Z", t2="2026-12-23T14:01:00Z";
const rid="a".repeat(64), fid="b".repeat(64);
const report={...limits,schema:"mnq.phase15.report.v1",instrument:"MNQ",contract:"MNQH27",report_id:rid,
  synthetic:true,source_class:"SYNTHETIC",start:t,end:t2,counts:{NO_FULL_BAR:1}};
const cursor={...limits,schema:"mnq.phase15.cursor.v1",cursor:t2,instrument:"ES",contract:"ESH27",
  bars:[{instrument:"ES",contract:"ESH27",open:100,high:101,low:99,close:100,close_time:t2,available_at:t2}],
  candidates:[]};
const proposal={instrument:"MNQ",contract:"MNQH27",report_id:rid,finding_id:fid,category:"INVESTIGATE_ENTRY_TIMING",
  requiresFounderApproval:true,autoApply:false,status:"REVIEWER_ATTESTED_PROPOSAL_ONLY"};
const memory={...limits,schema:"mnq.phase15.memory-export.v1",chain_tip:rid,chain_events:2,report_count:1,
  report_summaries:[report],proposals:[proposal],rejected_or_disputed:[],untrusted_reviews:0};
const read=x=>parseReplayImport(JSON.stringify(x));
test("synthetic report displays as unverified",()=>{const r=read(report);assert.equal(r.synthetic,true);assert.equal(r.importVerified,false);assert.equal(r.counts[0].n,1);});
test("root or proxy cannot be silently relabeled",()=>{assert.throws(()=>read({...report,instrument:"SPX500"}));assert.throws(()=>read({...report,contract:"MNQ"}));});
test("memory displays attested proposal as import only",()=>{const r=read(memory);assert.equal(r.proposalsReported,1);assert.equal(r.importVerified,false);assert.equal(r.autoApply,false);});
test("unsafe proposal is refused",()=>assert.throws(()=>read({...memory,proposals:[{...proposal,autoApply:true}]})));
test("unsafe top-level authority refused",()=>assert.throws(()=>read({...report,canPlaceOrders:true})));
test("report count mismatch refused",()=>assert.throws(()=>read({...memory,report_count:2})));
test("negative and malformed counts refused",()=>assert.throws(()=>read({...report,counts:{TEST:-1}})));
test("cursor displays only supplied bars",()=>{const r=read(cursor);assert.equal(r.visibleBars,1);assert.equal(r.instrument,"ES");});
test("future bar refused",()=>assert.throws(()=>read({...cursor,bars:[{...cursor.bars[0],available_at:"2026-12-23T14:02:00Z"}]})));
test("future candidate refused",()=>assert.throws(()=>read({...cursor,candidates:[{instrument:"ES",contract:"ESH27",decision_time:t2,available_at:"2026-12-23T14:02:00Z"}]})));
test("malformed JSON rejected",()=>assert.throws(()=>parseReplayImport("bad")));
test("unknown schema refused",()=>assert.throws(()=>read({...report,schema:"arbitrary"})));
