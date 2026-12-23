const {test}=require("node:test");
const assert=require("node:assert/strict");
const {parseCoordinationImport,ROLES}=require("../src/components/dashboard/phase16Import");
const L={paperOnly:true,tradePermission:false,canPlaceOrders:false,canModifyRisk:false,canModifyStrategy:false,autoApply:false,liveRegistrationAuthorized:false,requiresFounderApproval:true};
const h="a".repeat(64),i={reference:h,category:"INVESTIGATE_ENTRY_TIMING",review_reference:"b".repeat(64)};
const t="2026-12-23T15:00:00Z",e="2026-12-23T15:30:00Z";
const plan={...L,schema:"mnq.phase16.plan.v1",scope:"MNQ_ENGINEERING_PAPER_ONLY",route_policy:"PHASE16_FIXED_ROLE_ROUTING_V1",source_chain_tip:h,plan_id:h,items:[i],recipients:ROLES};
const status={...L,schema:"mnq.phase16.status.v1",scope:"MNQ_ENGINEERING_PAPER_ONLY",release_id:h,plan_id:h,source_chain_tip:h,
  checked_at:t,expires_at:e,proposal_count:1,roles:ROLES.map(r=>({role:r,state:["SCOUT","GUARDIAN","ENFORCER","TEACHER"].includes(r)?"LOCAL_VIEW_ONLY_NO_PIN":"AWAITING_LOCAL_ACK"})),
  local_ack_count:0,external_delivery_verified:false,live_connection_verified:false};
const view={...L,schema:"mnq.phase16.role-view.v1",release_id:h,view_id:h,role:"A9",task_code:"WATCH_AND_REPORT_UNAUTHORIZED_ADOPTION",expires_at:e,items:[i]};
const read=x=>parseCoordinationImport(JSON.stringify(x));
test("draft is displayed with no verified state",()=>{const r=read(plan);assert.equal(r.items.length,1);assert.equal(r.roles.length,15);assert.equal(r.importVerified,false);});
test("role view remains read only",()=>{assert.equal(read(view).role,"A9");assert.equal(read(view).autoApply,false);});
test("status displays local receipts only",()=>{const x=structuredClone(status);x.roles[0].state="LOCAL_SIGNED_ACK";x.local_ack_count=1;assert.equal(read(x).ackCount,1);assert.equal(read(x).liveConnectionVerified,false);});
test("false live claim refused",()=>assert.throws(()=>read({...status,live_connection_verified:true})));
test("unknown role refused",()=>assert.throws(()=>read({...view,role:"BROKER"})));
test("wrong role task refused",()=>assert.throws(()=>read({...view,task_code:"PLACE_ORDER"})));
test("unsafe permissions refused",()=>assert.throws(()=>read({...plan,canPlaceOrders:true})));
test("extra raw financial fields refused",()=>assert.throws(()=>read({...plan,items:[{...i,price:99}]})));
test("unregistered assistant cannot report signed receipt",()=>{const x=structuredClone(status);x.roles[9].state="LOCAL_SIGNED_ACK";x.local_ack_count=1;assert.throws(()=>read(x));});
test("ack count mismatch refused",()=>assert.throws(()=>read({...status,local_ack_count:9})));
test("duplicate proposals refused",()=>assert.throws(()=>read({...plan,items:[i,i]})));
test("expired-at-check status refused",()=>assert.throws(()=>read({...status,checked_at:e})));
