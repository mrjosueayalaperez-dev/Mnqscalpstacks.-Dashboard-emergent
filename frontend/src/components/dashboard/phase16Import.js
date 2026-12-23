// Local report projection only; the browser does not authenticate signatures,
// consult the current Phase XV database, or register/dispatch agents.
const ROLES=["A1","A2","A3","A4","A5","A6","A7","A8","A9","SCOUT","ANALYST","GUARDIAN","ENFORCER","TEACHER","CONNECT"];
const STATES=["LOCAL_SIGNED_ACK","AWAITING_LOCAL_ACK","INVALID_ACK","LOCAL_VIEW_ONLY_NO_PIN"];
const TASKS=["COORDINATE_REVIEW_QUEUE","REVIEW_SOURCE_TIMESTAMPS_AND_PROVENANCE","REVIEW_ORDERFLOW_EVIDENCE_AVAILABILITY",
  "REVIEW_FOOTPRINT_EVIDENCE_AVAILABILITY","REVIEW_CLOSED_CANDLE_EVIDENCE_AVAILABILITY","REVIEW_STRUCTURE_EVIDENCE_AVAILABILITY",
  "REVIEW_CROSS_MARKET_CONTEXT_BOUNDARIES","REVIEW_INDEPENDENT_EVIDENCE_AND_CONFLICTS","WATCH_AND_REPORT_UNAUTHORIZED_ADOPTION",
  "REVIEW_OBSERVATION_COVERAGE","INVESTIGATE_RECORDED_PROCESS_GAPS","REVIEW_SAFETY_BOUNDARIES",
  "EXPLAIN_REVIEW_STATUS_WITHOUT_ACTION","REVIEW_EDUCATION_ELIGIBILITY_ONLY","OVERSEE_REVIEW_METADATA_AND_RELAY"];
const CATEGORIES=["INVESTIGATE_ENTRY_TIMING","INVESTIGATE_MISSING_DECISION_TRACE"];
const obj=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
const hash=x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x);
const count=x=>Number.isSafeInteger(x)&&x>=0;
const time=x=>typeof x==="string"&&x.length<=40&&/(?:Z|[+-]\d{2}:\d{2})$/.test(x)&&Number.isFinite(Date.parse(x));
const limits=x=>x.paperOnly===true&&x.tradePermission===false&&x.canPlaceOrders===false&&x.canModifyRisk===false&&
  x.canModifyStrategy===false&&x.autoApply===false&&x.liveRegistrationAuthorized===false&&x.requiresFounderApproval===true;
function items(xs){
  if(!Array.isArray(xs)||xs.length>100)throw Error("invalid items");
  const refs=new Set();
  return xs.map(x=>{
    if(!obj(x)||Object.keys(x).length!==3||!hash(x.reference)||!hash(x.review_reference)||!CATEGORIES.includes(x.category)||refs.has(x.reference))
      throw Error("invalid proposal reference");
    refs.add(x.reference);return {reference:x.reference,category:x.category,reviewReference:x.review_reference};
  });
}
function parseCoordinationImport(raw){
  if(typeof raw!=="string"||raw.length>2_000_000)throw Error("oversized file");
  const x=JSON.parse(raw);
  if(!obj(x)||!limits(x))throw Error("not a review-only coordination export");
  const base={importVerified:false,liveConnectionVerified:false,tradePermission:false,autoApply:false};
  if(x.schema==="mnq.phase16.plan.v1"){
    if(x.scope!=="MNQ_ENGINEERING_PAPER_ONLY"||!hash(x.plan_id)||!hash(x.source_chain_tip)||x.route_policy!=="PHASE16_FIXED_ROLE_ROUTING_V1"||
      !Array.isArray(x.recipients)||x.recipients.length!==ROLES.length||!x.recipients.every((r,i)=>r===ROLES[i]))throw Error("invalid draft");
    return {...base,type:"PLAN",planId:x.plan_id,chainTip:x.source_chain_tip,items:items(x.items),roles:[...ROLES]};
  }
  if(x.schema==="mnq.phase16.status.v1"){
    if(x.scope!=="MNQ_ENGINEERING_PAPER_ONLY"||!hash(x.release_id)||!hash(x.plan_id)||!hash(x.source_chain_tip)||
      !time(x.checked_at)||!time(x.expires_at)||Date.parse(x.checked_at)>=Date.parse(x.expires_at)||
      x.external_delivery_verified!==false||x.live_connection_verified!==false||!count(x.proposal_count)||x.proposal_count<1||x.proposal_count>100||
      !Array.isArray(x.roles)||x.roles.length!==ROLES.length||!count(x.local_ack_count))throw Error("invalid status");
    const roles=x.roles.map((r,i)=>{
      if(!obj(r)||r.role!==ROLES[i]||!STATES.includes(r.state))throw Error("invalid role status");
      if(["SCOUT","GUARDIAN","ENFORCER","TEACHER"].includes(r.role)&&r.state!=="LOCAL_VIEW_ONLY_NO_PIN")throw Error("unregistered role acknowledgment");
      return {role:r.role,state:r.state};
    });
    if(roles.filter(r=>r.state==="LOCAL_SIGNED_ACK").length!==x.local_ack_count)throw Error("ack count mismatch");
    return {...base,type:"STATUS",releaseId:x.release_id,checkedAt:x.checked_at,expiresAt:x.expires_at,
      proposalCount:x.proposal_count,ackCount:x.local_ack_count,roles};
  }
  if(x.schema==="mnq.phase16.role-view.v1"){
    const i=ROLES.indexOf(x.role);
    if(i<0||x.task_code!==TASKS[i]||!hash(x.release_id)||!hash(x.view_id)||!time(x.expires_at))throw Error("invalid role view");
    return {...base,type:"VIEW",role:x.role,task:x.task_code,viewId:x.view_id,releaseId:x.release_id,expiresAt:x.expires_at,items:items(x.items)};
  }
  throw Error("unsupported Phase XVI export");
}
module.exports={parseCoordinationImport,ROLES,STATES};
