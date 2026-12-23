"""Retrospective decision-trace benchmark, not trading accuracy or forecasts.

Consumes Phase XVII-B acceptance output. A separate reviewer attests original
evidence and blind rubric procedure; signed responses are scored against exact
Phase XV report labels. No production mutation, order, lesson or relay action.
"""
from __future__ import annotations
import argparse, hashlib, json, math, re, sys
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

from phase15_replay_memory import check_report
from phase16_contract import (CoordinationError,canonical,digest,is_hash,stamp,iso,now_utc,
    founder_key,public_key,role_public_key,verify_signature,ROLES,SIGNING_ROLES,LIMITS)
from phase16_knowledge import verify_ed25519

SCHEMA='mnq.phase18'
MODE_FIXTURE='SYNTHETIC_FIXTURE'
MODE_HIST='OPERATOR_SUPPLIED_HISTORICAL'
TASK='CLASSIFY_RECORDED_DECISION_TRACE_ONLY'
MIN_N=10
MIN_CATEGORY=5
MIN_RECURRENCE_DAYS=3
MAX_CASES=10000
LABELS=(
    'ENTRY_RECORDED_BY_CANDIDATE_DEADLINE',
    'RECORDED_AFTER_CANDIDATE_DEADLINE',
    'RECORDED_AFTER_DEADLINE_WITH_BLOCK_HISTORY',
    'REJECTION_OR_HOLD_RECORDED_NOT_MISSED',
    'QUALIFIED_CANDIDATE_NO_DECISION_IN_ATTESTED_SCOPE',
)
RESPONSES=(*LABELS,'ABSTAIN')
SUB_DOMAIN=b'MNQ-PHASE18-TRACE-RESPONSE-V1\n'
SEAL_DOMAIN=b'MNQ-PHASE18-INDEPENDENT-BENCHMARK-REVIEW-V1\n'
INVARIANTS=dict(paperOnly=True,tradePermission=False,canPlaceOrders=False,canModifyRisk=False,
                canModifyStrategy=False,autoApply=False)
class BenchmarkError(ValueError):pass

def require(ok,msg):
    if not ok:raise BenchmarkError(msg)
def keys(x,expected):
    require(isinstance(x,dict) and set(x)==set(expected),'unexpected fields')
def unique(pairs):
    x={}
    for k,v in pairs:
        require(k not in x,'duplicate JSON field');x[k]=v
    return x
def bad(_):raise BenchmarkError('nonfinite JSON constant')
def load(path):
    p=Path(path);require(p.is_file() and p.stat().st_size<=50_000_000,'missing or oversized file')
    return json.loads(p.read_bytes(),object_pairs_hook=unique,parse_constant=bad)
def write(path,x):
    with Path(path).open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,allow_nan=False);f.write('\n')
def bounded_hash(x):require(is_hash(x),'invalid digest');return x
def sealed_body(x,fields,domain,key,now):
    keys(x,(*fields,'signature'))
    body={k:v for k,v in x.items() if k!='signature'}
    require(x['key_fingerprint']==hashlib.sha256(key).hexdigest(),'key fingerprint mismatch')
    require(stamp(x['signed_at'])<=now,'future-dated signature')
    verify_signature(key,domain+canonical(body),x['signature'],verify_ed25519)
    return body
def check_boundaries(x):
    require(isinstance(x,dict) and all(x.get(k) is v for k,v in INVARIANTS.items()),'paper-only boundary missing')

def assemble(session_dirs,opened_at,now=None):
    """Re-derive labels from exact report bytes + bound Phase XVII metadata.
    Original-file provenance remains the separate independent reviewer's job.
    """
    now=now or now_utc();opened=stamp(opened_at)
    require(opened<=now,'challenge opens in future')
    require(0<len(session_dirs)<=100,'1–100 sessions required')
    sessions=[];private={};mode=None;windows=[];report_ids=set();excluded=Counter()
    for directory in session_dirs:
        d=Path(directory)
        acceptance=load(d/'acceptance.json');packet=load(d/'evidence.json')
        check_boundaries(acceptance);check_boundaries(packet)
        require(acceptance.get('schema')=='mnq.phase17.acceptance-report.v1','Phase XVII completion marker required')
        m=acceptance.get('mode')
        require(m in (MODE_FIXTURE,MODE_HIST) and (mode is None or mode==m),'mixed or unknown benchmark mode')
        mode=m;synthetic=mode==MODE_FIXTURE
        require(acceptance.get('state')==('FIXTURE_PIPELINE_EXECUTED' if synthetic else 'HISTORICAL_PIPELINE_EXECUTED_REVIEW_REQUIRED')
          and acceptance.get('production_acceptance')=='BLOCKED' and acceptance.get('source_files_hash_matched') is True
          and acceptance.get('restart_duplicate_replay_verified') is True,'invalid XVII acceptance boundary')
        require(digest(packet)==acceptance.get('packet_sha256'),'evidence packet digest mismatch')
        require(packet.get('schema')=='mnq.phase14.evidence.v1','Phase XIV packet required')
        require(stamp(acceptance['capture_at'])==stamp(packet['captureCompletedAt'])<=opened,'capture time not bound to challenge')
        summaries=acceptance.get('market_reports')
        require(isinstance(summaries,list) and len(summaries)==2 and {r.get('instrument') for r in summaries}=={'MNQ','ES'},'exact MNQ and ES summaries required')
        by_market={r['instrument']:r for r in summaries}
        sid=digest(acceptance)
        local_reports=[];window=None
        for market in ('MNQ','ES'):
            report=load(d/(market+'-replay.json'));check_report(report);check_boundaries(report)
            r=report;summary=by_market[market]
            require(r.get('instrument')==market and r.get('contract')==summary.get('contract') and isinstance(r['contract'],str)
              and re.fullmatch(market+r'[FGHJKMNQUVXZ](?:[0-9]{2}|[0-9]{4})',r['contract']),'contract binding mismatch')
            require(r.get('synthetic') is synthetic and r.get('source_class') in (('SYNTHETIC',) if synthetic else ('NINJATRADER_PLAYBACK_EXPORT','LICENSED_EXCHANGE_EXPORT')),'invalid source class for mode')
            rid=bounded_hash(r['report_id'])
            require(rid==summary['report_id'] and rid not in report_ids and r['packet_sha256']==acceptance['packet_sha256']
              and r['source_sha256']==summary['original_file_sha256'],'report binding mismatch or duplicate')
            report_ids.add(rid)
            require(r.get('market_minutes_complete') is True and r.get('journal_complete_as_attested') is True
              and type(r.get('journal_issues')) is int and r['journal_issues']==0,'incomplete replay not benchmarkable')
            require(stamp(r['packet_captured_at'])==stamp(acceptance['capture_at']),'report capture mismatch')
            start,end=stamp(r['start']),stamp(r['end'])
            require(start<end<=stamp(acceptance['capture_at'])<=opened,'invalid historical window')
            require(window is None or window==(start,end),'market replay windows differ')
            window=(start,end);local_reports.append(rid)
            findings=r.get('findings')
            require(isinstance(findings,list) and len(findings)<=20000,'invalid findings list')
            require(r['counts']==dict(Counter(f['status'] for f in findings))==summary['observed_counts'],'finding counts disagree')
            traces=[f for f in findings if f.get('kind')=='CANDIDATE_TRACE']
            require(type(r['candidate_count']) is int and len(traces)==r['candidate_count']==summary['candidates'],'candidate coverage mismatch')
            require(len({f['signal_id'] for f in traces})==len(traces),'duplicate trace signal')
            for f in traces:
                fid=bounded_hash(f['finding_id']);require(fid==digest({k:v for k,v in f.items() if k!='finding_id'}),'finding digest mismatch')
                require(f.get('missed_opportunity_verified') is False,'unsubstantiated missed opportunity')
                if f['status'] not in LABELS:
                    excluded[market]+=1;continue
                require(is_hash(f['candidate_evidence_sha256']),'candidate proof missing')
                cid=digest({'report':rid,'finding':fid})
                require(cid not in private,'duplicate benchmark case')
                private[cid]=dict(case_id=cid,instrument=market,session_id=sid,contract=r['contract'],
                  report_id=rid,source_reference=f['candidate_evidence_sha256'],label=f['status'],session_day=start.date().isoformat())
        require(window is not None,'no window')
        windows.append(window)
        sessions.append(dict(session_id=sid,start=iso(window[0]),end=iso(window[1]),report_ids=sorted(local_reports)))
    windows.sort()
    require(all(a[1]<b[0] for a,b in zip(windows,windows[1:])),'overlapping sessions would duplicate evidence')
    require(len(private)<=MAX_CASES,'case limit exceeded')
    case_views=[{k:v for k,v in c.items() if k not in ('label','session_day')} for _,c in sorted(private.items())]
    body=dict(schema=SCHEMA+'.challenge.v1',mode=mode,task=TASK,opened_at=iso(opened),
      sessions=sorted(sessions,key=lambda s:s['start']),cases=case_views,
      excluded_cases={m:excluded[m] for m in ('MNQ','ES')},roles=list(ROLES),**LIMITS)
    return {**body,'challenge_id':digest(body)},private

def reviewer_key(issued,trusted):
    founder_key(issued,trusted)
    raw=public_key(issued.get('zelator'))
    require(raw==public_key(trusted.get('reviewers',{}).get('zelator')),'reviewer public records disagree')
    require(sum(isinstance(r,dict) and r.get('public_key')==issued['zelator']['public_key'] for r in issued.values())==1,'reviewer identity not independent')
    return raw

def score(challenge,private,submissions,seal,issued,trusted,now=None):
    now=now or now_utc()
    require(challenge.get('challenge_id')==digest({k:v for k,v in challenge.items() if k!='challenge_id'}),'challenge digest mismatch')
    require(set(private)=={c['case_id'] for c in challenge['cases']},'private case set mismatch')
    require(isinstance(submissions,list) and len(submissions)<=MAX_CASES*len(SIGNING_ROLES),'submission list exceeds limit')
    outcomes={};opened=stamp(challenge['opened_at']);rk=reviewer_key(issued,trusted)
    require(now>=opened,'challenge not open')
    # Every accepted answer is signed by its mapped current role, never an asserted actor.
    for s in submissions:
        require(isinstance(s,dict) and s.get('role') in SIGNING_ROLES,'unmapped role cannot submit scored answer')
        role=s['role'];key=role_public_key(issued,role)
        require(key!=rk,'reviewer cannot score own answer')
        sealed_body(s,('schema','challenge_id','case_id','role','classification','signed_at','key_fingerprint'),SUB_DOMAIN,key,now)
        require(s['schema']==SCHEMA+'.response.v1' and s['challenge_id']==challenge['challenge_id']
          and s['case_id'] in private and s['classification'] in RESPONSES and opened<=stamp(s['signed_at']),
          'answer out of scope')
        pair=(s['case_id'],role)
        require(pair not in outcomes,'duplicate answer for case and role')
        outcomes[pair]=s
    result_mode=challenge['mode']
    if seal is None:
        require(not submissions,'signed answers require exact independently sealed batch to score')
        review_state='AWAITING_INDEPENDENT_SIGNED_BENCHMARK_REVIEW'
    else:
        sealed_body(seal,('schema','challenge_id','response_digests','signed_at','key_fingerprint','reviewer','attestation'),SEAL_DOMAIN,rk,now)
        expected='SYNTHETIC_TEST_ONLY' if result_mode==MODE_FIXTURE else 'ORIGINAL_SOURCE_RECONCILED_AND_BLIND_RUBRIC_PROCEDURE_ATTESTED'
        require(seal['schema']==SCHEMA+'.review.v1' and seal['challenge_id']==challenge['challenge_id']
          and seal['reviewer']=='ZELATOR' and seal['attestation']==expected,'invalid independent review scope')
        require(seal['response_digests']==sorted(digest(s) for s in submissions),'review not bound to exact answer batch')
        require(opened<=stamp(seal['signed_at']) and all(stamp(s['signed_at'])<=stamp(seal['signed_at']) for s in submissions),'review predates answer or challenge')
        review_state='SYNTHETIC_SIGNED_DEMONSTRATION_ONLY' if result_mode==MODE_FIXTURE else 'REVIEWER_ATTESTED_RETROSPECTIVE_BENCHMARK'
    rows=[];conflicts=[];recurrence=[]
    for market in ('MNQ','ES'):
        cases=[c for c in private.values() if c['instrument']==market]
        for role in ROLES:
            mapped=role in SIGNING_ROLES
            try:
                if mapped:role_public_key(issued,role)
            except CoordinationError:mapped=False
            present=[(c,outcomes[(c['case_id'],role)]) for c in cases if (c['case_id'],role) in outcomes]
            answered=[(c,s) for c,s in present if s['classification']!='ABSTAIN']
            hit=sum(c['label']==s['classification'] for c,s in answered)
            n=len(answered);category=Counter(c['label'] for c,s in answered)
            state='NO_PINNED_IDENTITY' if not mapped else 'AWAITING_SIGNED_REVIEW' if seal is None else 'MEASURED' if n>=MIN_N else 'INSUFFICIENT_SAMPLE'
            rows.append(dict(instrument=market,role=role,state=state,eligible=len(cases),returned=len(present),
              missing=len(cases)-len(present),abstained=len(present)-n,answered=n,correct=hit,incorrect=n-hit,
              response_coverage=len(present)/len(cases) if cases and seal is not None and mapped else None,
              answered_coverage=n/len(cases) if cases and seal is not None and mapped else None,
              accuracy=hit/n if state=='MEASURED' else None,answered_label_counts=dict(sorted(category.items())) if seal is not None else {}))
            if seal is not None:
                for label in LABELS:
                    relevant=[(c,s) for c,s in answered if c['label']==label]
                    wrong=[c for c,s in relevant if s['classification']!=label]
                    days={c['session_day'] for c in wrong}
                    if len(relevant)>=MIN_CATEGORY and len(days)>=MIN_RECURRENCE_DAYS:
                        recurrence.append(dict(instrument=market,role=role,classification=label,reviewed=len(relevant),
                          errors=len(wrong),distinct_error_days=len(days),action='INVESTIGATE_ONLY',autoApply=False))
        if seal is not None:
            for c in cases:
                answers={r:outcomes[(c['case_id'],r)]['classification'] for r in SIGNING_ROLES if (c['case_id'],r) in outcomes and outcomes[(c['case_id'],r)]['classification']!='ABSTAIN'}
                if len(set(answers.values()))>1:
                    conflicts.append(dict(case_id=c['case_id'],instrument=market,roles=sorted(answers),disposition='INVESTIGATE_NO_MAJORITY_VOTE'))
    labels={m:dict(sorted(Counter(c['label'] for c in private.values() if c['instrument']==m).items())) if seal is not None else {} for m in ('MNQ','ES')}
    body=dict(schema=SCHEMA+'.score.v1',mode=result_mode,challenge_id=challenge['challenge_id'],
      task=TASK,review_state=review_state,sessions=challenge['sessions'],label_counts=labels,excluded_cases=challenge['excluded_cases'],
      role_metrics=rows,disagreements=conflicts,recurring_error_investigations=recurrence,
      min_scored_sample=MIN_N,min_category_sample=MIN_CATEGORY,min_error_days=MIN_RECURRENCE_DAYS,
      live_performance_verified=False,production_acceptance='BLOCKED',automatic_learning=False,
      signed_review_ref=digest(seal) if seal else None,**LIMITS)
    return {**body,'score_id':digest(body)}

def compare(baseline,current):
    """Only call with two freshly recomputed score results, not asserted imports."""
    require(baseline['mode']==current['mode'] and baseline['signed_review_ref'] and current['signed_review_ref'],'same mode, two reviewed cohorts required')
    require(baseline['challenge_id']!=current['challenge_id'],'cannot compare same challenge')
    require(max(stamp(s['end']) for s in baseline['sessions'])<min(stamp(s['start']) for s in current['sessions']),
            'current cohort must follow baseline without overlapping windows')
    prior={(r['instrument'],r['role']):r for r in baseline['role_metrics']}
    rows=[]
    for row in current['role_metrics']:
        other=prior[(row['instrument'],row['role'])]
        comparable=(row['state']==other['state']=='MEASURED' and row['answered']==row['eligible'] and other['answered']==other['eligible']
          and row['answered_label_counts']==other['answered_label_counts'])
        rows.append(dict(instrument=row['instrument'],role=row['role'],state='DESCRIPTIVE_COMPARISON_ONLY' if comparable else 'NOT_COMPARABLE',
          baseline_accuracy=other['accuracy'] if comparable else None,current_accuracy=row['accuracy'] if comparable else None,
          accuracy_delta_percentage_points=round(100*(row['accuracy']-other['accuracy']),3) if comparable else None))
    return dict(schema=SCHEMA+'.comparison.v1',mode=current['mode'],baseline_score_id=baseline['score_id'],current_score_id=current['score_id'],
        rows=rows,causal_improvement_verified=False,production_acceptance='BLOCKED',**LIMITS)

def evaluate(spec,issued,trusted,now=None):
    """Reconstruct challenge and labels from frozen local session paths."""
    keys(spec,('sessions','challenge','responses','review'))
    supplied=load(spec['challenge'])
    actual,private=assemble(spec['sessions'],supplied['opened_at'],now)
    require(actual==supplied,'challenge no longer matches source replay cohort')
    return score(actual,private,load(spec['responses']) if spec['responses'] else [],
                 load(spec['review']) if spec['review'] else None,issued,trusted,now)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    d=sub.add_parser('draft');d.add_argument('--session',action='append',required=True);d.add_argument('--opened-at',required=True);d.add_argument('--out',required=True)
    for name in ('score','compare'):
        d=sub.add_parser(name);d.add_argument('--spec',required=True);d.add_argument('--issued',required=True);d.add_argument('--trusted',required=True);d.add_argument('--out',required=True)
        if name=='compare':d.add_argument('--baseline-spec',required=True)
    a=p.parse_args()
    try:
        if a.command=='draft':result,_=assemble(a.session,a.opened_at)
        else:
            issued,trusted=load(a.issued),load(a.trusted)
            result=evaluate(load(a.spec),issued,trusted)
            if a.command=='compare':result=compare(evaluate(load(a.baseline_spec),issued,trusted),result)
        write(a.out,result);print('PHASE XVIII OFFLINE REPORT WRITTEN')
    except (ValueError,KeyError,TypeError,AttributeError,OSError,OverflowError) as exc:
        p.exit(2,'Phase XVIII refused: '+str(exc)+'\n')
if __name__=='__main__':main()
