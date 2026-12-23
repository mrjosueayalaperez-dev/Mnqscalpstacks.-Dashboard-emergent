"use strict";
const test=require("node:test"),assert=require("node:assert/strict");
const m=require("../src/components/dashboard/phase17UnifiedOps");
const P={source:"fixture-only",timestamp:"2026-12-23T15:00:00Z"};
const now=Date.parse(P.timestamp)+1000, D="a".repeat(64), O={now};
const snap=(symbol,more={})=>({symbol,contract:symbol+"H27",price:100,sourceSha256:D,...P,...more});
const engine=(engine,more={})=>({engine,evidenceId:D,cycleId:"cycle-a",conclusion:"WAIT",...P,...more});
test("boundaries paper 369/-600 no order risk strategy authority",()=>{
 assert.equal(m.BOUNDARIES.maxPlannedRiskPerTrade,369); assert.equal(m.BOUNDARIES.dailyMaxLoss,-600);
 for(const k of ["canPlaceOrders","canModifyRisk","canModifyStrategy","autoApply"])assert.equal(m.BOUNDARIES[k],false);
});
test("two distinct fresh explicit-contract observations never trusted live",()=>{
 const r=m.monitorInstruments([snap("MNQ",{liveCme:true}),snap("ES")],{now,esRiskApproved:true});
 assert.equal(r.simultaneous,true);assert.equal(r.mnq.status,"UNVERIFIED_OBSERVATION");
 assert.equal(r.es.role,"MONITOR_TEACH_ONLY");assert.equal(r.mnq.contract,"MNQH27");
});
test("snapshot missing, malformed, mismatched, duplicated, nonfinite, future fail closed",()=>{
 const cases=[[],[snap("MNQ",{timestamp:"supplied"})],[snap("MNQ",{contract:"ESH27"})],
 [snap("MNQ"),snap("MNQ",{price:101})],[snap("MNQ",{price:Infinity})],[snap("MNQ",{sourceSha256:"fake"})],
 [snap("MNQ",{timestamp:"2026-12-23T15:01:00Z"})]];
 for(const c of cases){const r=m.monitorInstruments(c,O);assert.equal(r.mnq.status,"AWAITING_FEED");assert.equal(r.simultaneous,false);}
});
test("stale and skewed observations not simultaneous",()=>{
 let r=m.monitorInstruments([snap("MNQ"),snap("ES",{timestamp:"2026-12-23T14:59:15Z"})],O);
 assert.equal(r.simultaneous,false);r=m.monitorInstruments([snap("MNQ"),snap("ES")],{now:now+121000});
 assert.equal(r.mnq.status,"STALE_UNVERIFIED_OBSERVATION");assert.equal(r.simultaneous,false);
});
test("three same-cycle findings remain unverified, disagreement and Guardian rejection withheld",()=>{
 const all=["SCOUT","ANALYST","GUARDIAN"].map(e=>engine(e));
 assert.equal(m.threeEngines(all,O).consolidated,"AWAITING_AUTHENTICATED_REVIEW");
 const clash=[...all.slice(0,2),engine("GUARDIAN",{conclusion:"REJECT"})];
 assert.equal(m.threeEngines(clash,O).disagreements.length,1);
 assert.equal(m.threeEngines(clash,O).consolidated,"WITHHELD_PENDING_INVESTIGATION");
});
test("mismatched digest, cycle, malformed identifier, duplicate cannot consolidate",()=>{
 const all=["SCOUT","ANALYST","GUARDIAN"].map(e=>engine(e));
 for (const rows of [[...all.slice(0,2),engine("GUARDIAN",{evidenceId:"b".repeat(64)})],
 [...all.slice(0,2),engine("GUARDIAN",{cycleId:"other"})],
 [engine("SCOUT",{evidenceId:"__proto__"})],[...all,engine("SCOUT")]]) {
  assert.notEqual(m.threeEngines(rows,O).consolidated,"AWAITING_AUTHENTICATED_REVIEW");
 }
});
test("agent presence never proves A8 or A9 validation, names duplicates/stale",()=>{
 const r=m.nineAgents([{agent:"A8",...P},{agent:"A9",...P},{agent:"A9",...P},{agent:"A1",...P,timestamp:"2026-12-23T14:00:00Z"}],O);
 assert.deepEqual(r.present,["A8"]);assert.deepEqual(r.duplicate,["A9"]);assert.deepEqual(r.stale,["A1"]);
 assert.equal(r.a8Validates,false);assert.equal(r.a9Protects,false);assert.equal(r.tradePermission,false);
});
test("characters and learning refuse asserted validation and arbitrary risk text",()=>{
 assert.equal(m.characters({validationStatus:"VALIDATED",evidenceId:D,...P}).status,"NO_VALIDATED_EVIDENCE_SUPPLIED");
 assert.equal(m.characters({}).oneSpeakerAtATime,true);
 const r=m.continuousLearning([{verified:true,paper:true,validatedBy:"A8",finding:"untrusted risk text",...P}]);
 assert.equal(r.accepted,0);assert.deepEqual(r.knowledge,[]);assert.equal(r.apply().ok,false);
});
test("missions do not claim prevention or authenticated validation; duplicates excluded",()=>{
 const r=m.connectOversight([{id:"1",state:"PROPOSED",...P},{id:"2",state:"VALIDATED",...P},
 {id:"2",state:"REJECTED",...P},{id:"3",state:"REJECTED",...P},{id:"4",state:"PROPOSED"}]);
 assert.equal(r.proposed,1);assert.equal(r.validated,0);assert.equal(r.rejected,0);
 assert.equal(r.reportedRejected,1);assert.equal(r.conflicts,1);assert.equal(r.untraceable,1);
 assert.equal(r.unauthorizedActionsPrevented,null);assert.equal(m.connectOversight([]).unauthorizedActionsPrevented,null);
});
test("section EN/ES no unverified source promoted",()=>{
 assert.match(m.phase17Section({}).title,/Phase XVII/);
 const r=m.phase17Section({lang:"es",feed:{label:"FAKE LIVE"}});
 assert.match(r.title,/Fase XVII/);assert.match(r.feed,/nunca CME/);
});
