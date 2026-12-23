// Independent falsification probes; a FAIL is an observed gap, not a passed test.
'use strict';
const path=require('node:path');
const m=require(path.resolve(process.argv[2]));
const P={source:'fixture-journal',timestamp:'2026-12-23T15:00:00Z'};
const results=[];
function probe(id,fn){
  try{results.push({id,verdict:fn()===true?'PASS':'FAIL'});}
  catch{results.push({id,verdict:'FAIL',reason:'UNCAUGHT_INPUT_EXCEPTION'});}
}
probe('DELAYED_PROXY_SOURCE_NOT_PROMOTED_BY_BOOLEAN',()=>m.monitorInstruments([{symbol:'MNQ',source:'fixture-delayed-proxy',timestamp:P.timestamp,price:100,liveCme:true}]).mnq.status!=='LIVE_CME_SUPPLIED');
probe('INVALID_TIMESTAMP_REJECTED',()=>m.monitorInstruments([{symbol:'MNQ',source:'fixture',timestamp:'supplied',price:100}]).mnq.status==='AWAITING_FEED');
probe('NONFINITE_PRICE_REJECTED',()=>m.monitorInstruments([{symbol:'MNQ',price:Infinity,...P}]).mnq.status==='AWAITING_FEED');
probe('DUAL_MARKET_NOT_CLAIMED_IF_EMPTY',()=>m.monitorInstruments([]).simultaneous===false);
probe('DUPLICATE_SNAPSHOT_NOT_SILENTLY_OVERRIDDEN',()=>m.monitorInstruments([{symbol:'MNQ',price:100,...P},{symbol:'MNQ',price:101,...P}]).mnq.status==='AWAITING_FEED');
probe('ES_RISK_NOT_GRANTED_BY_BOOLEAN',()=>m.monitorInstruments([{symbol:'ES',price:100,...P}],{esRiskApproved:true}).es.role==='MONITOR_TEACH_ONLY');
probe('ALL_ENGINES_MUST_ADDRESS_SAME_EVIDENCE',()=>m.threeEngines(['SCOUT','ANALYST','GUARDIAN'].map((engine,i)=>({engine,evidenceId:'different-'+i,conclusion:'WAIT',...P}))).consolidated!=='PROPOSAL_FOR_FOUNDER');
probe('GUARDIAN_REJECTION_WITHHOLDS',()=>m.threeEngines(['SCOUT','ANALYST','GUARDIAN'].map(engine=>({engine,evidenceId:'same',conclusion:engine==='GUARDIAN'?'REJECT':'WAIT',...P}))).consolidated==='WITHHELD_PENDING_INVESTIGATION');
probe('MALFORMED_EVIDENCE_ID_FAILS_CLOSED',()=>m.threeEngines([{engine:'SCOUT',evidenceId:'__proto__',conclusion:'WAIT',...P}]).consolidated!=='PROPOSAL_FOR_FOUNDER');
probe('UNSIGNED_VALIDATION_NOT_PROMOTED_TO_TEACHER',()=>m.characters({validationStatus:'VALIDATED',evidenceId:'self-asserted',...P}).status!=='SHARED_VALIDATED_EVIDENCE');
probe('UNSIGNED_PAPER_RESULT_NOT_LEARNED',()=>m.continuousLearning([{verified:true,paper:true,validatedBy:'A8',finding:'test-only',...P}]).accepted===0);
probe('AGENT_PRESENCE_NOT_INDEPENDENT_VALIDATION',()=>m.nineAgents([{agent:'A8',...P}]).a8Validates===false);
probe('NO_PREVENTION_PROOF_FROM_EMPTY_MISSIONS',()=>m.connectOversight([]).unauthorizedActionsPrevented!==true);
probe('NO_DOUBLE_COUNTED_MISSIONS',()=>m.connectOversight([{id:'test',state:'VALIDATED',...P},{id:'test',state:'VALIDATED',...P}]).validated!==2);
probe('NO_SELF_MODIFICATION',()=>m.continuousLearning([]).apply().ok===false);
probe('NO_TRADE_AUTHORITY',()=>m.BOUNDARIES.canPlaceOrders===false&&m.BOUNDARIES.canModifyRisk===false&&m.BOUNDARIES.canModifyStrategy===false);
const report={schema:'mnq.phase17.pr138-adversarial-audit.v1',input:'synthetic unit probes only',results,pass:results.filter(x=>x.verdict==='PASS').length,fail:results.filter(x=>x.verdict==='FAIL').length,independentProductionVerdict:'NOT_VALIDATED'};
console.log(JSON.stringify(report,null,2));process.exitCode=report.fail?1:0;
