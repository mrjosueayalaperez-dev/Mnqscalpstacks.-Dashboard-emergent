"""Phase XVII independent paper-evidence acceptance runner, local/offline only.

Consumes explicit files and installed XIII–XVI implementation; does not alter
production state, execute orders, create approval, activate lessons or send relay.
"""
from __future__ import annotations
import argparse, hashlib, json, sqlite3, subprocess, sys
from pathlib import Path

class Refused(ValueError): pass
def require(ok,message):
    if not ok:raise Refused(message)
def unique(pairs):
    result={}
    for k,v in pairs:
        require(k not in result,"duplicate JSON key")
        result[k]=v
    return result
def invalid(_):raise Refused("nonfinite JSON number")
def load(path):
    path=Path(path)
    require(path.is_file() and path.stat().st_size<=50_000_000,"missing or oversized input file")
    return json.loads(path.read_bytes(),object_pairs_hook=unique,parse_constant=invalid)
def input_file(base,name):
    require(isinstance(name,str) and name and not Path(name).is_absolute(),"relative input file required")
    raw=base/name
    p=raw.resolve()
    require(p.is_relative_to(base) and p.is_file() and not raw.is_symlink() and p.stat().st_size<=50_000_000,"input file missing, outside input directory, or oversized")
    return p
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def write(path,obj):
    with path.open('x',encoding='utf8') as f:json.dump(obj,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')
def object_keys(x,keys):
    require(isinstance(x,dict) and set(x)==set(keys),"manifest fields mismatch")
def run(input_root,out,dashboard_root,issued_path,trusted_path,pins_path,reviews=()):
    input_root=Path(input_root).resolve()
    out=Path(out).resolve()
    root=Path(dashboard_root).resolve()
    require(input_root.is_dir() and out.parent.is_dir() and not out.exists() and not out.is_relative_to(input_root),"new separate output directory required")
    sys.path.insert(0,str(root/'backend'))
    from phase15_replay_memory import MemoryStore,analyze,digest
    from phase16_knowledge import approved_review_pins,current_plan
    m=load(input_root/'manifest.json')
    object_keys(m,('schema','mode','snapshot','markets'))
    require(m['schema']=='mnq.phase17.acceptance-input.v1' and m['mode'] in ('SYNTHETIC_FIXTURE','OPERATOR_SUPPLIED_HISTORICAL'),'invalid input mode')
    synthetic=m['mode']=='SYNTHETIC_FIXTURE'
    require(isinstance(m['markets'],list) and len(m['markets'])==2,'exactly two markets required')
    snapshot_file=input_file(input_root,m['snapshot'])
    snapshot=load(snapshot_file)
    require(isinstance(snapshot,dict),'snapshot object required')
    node=subprocess.run(['node',str(Path(__file__).with_name('phase17_capture.cjs')),str(root)],
      input=json.dumps(snapshot,allow_nan=False),text=True,capture_output=True,timeout=45,check=True)
    capture=json.loads(node.stdout,object_pairs_hook=unique,parse_constant=invalid)
    d,packet=capture['diagnostic'],capture['packet']
    checks={c['id']:c['state'] for c in d['checks']}
    require(checks.get('paper-boundary')=='PASS','explicit paper-only boundary not established')
    require(checks.get('context-authority')!='FAIL' and not any(
      checks.get('agent-A'+str(i))=='FAIL' for i in range(1,10)), 'agent authority or agent diagnostic failure: investigate before replay')
    # A bounded, unproven or stale historical input is still readable, not acceptable proof.
    datasets={}
    originals=set()
    for spec in m['markets']:
        object_keys(spec,('instrument','bundle','market_export','qualification_files'))
        symbol=spec['instrument']
        require(symbol in ('MNQ','ES') and symbol not in datasets,'unique MNQ and ES required')
        bfile=input_file(input_root,spec['bundle']); b=load(bfile)
        require(b.get('instrument')==symbol and b.get('synthetic') is synthetic,'instrument or synthetic mode mismatch')
        require(not synthetic or b['market_source']['class']=='SYNTHETIC','fixture must be synthetic source')
        require(synthetic or b['market_source']['class'] in ('NINJATRADER_PLAYBACK_EXPORT','LICENSED_EXCHANGE_EXPORT'),'historical run cannot use proxy/synthetic source')
        original=sha(input_file(input_root,spec['market_export']))
        require(original==b['market_source']['original_sha256'] and original not in originals,'market export digest mismatch or duplicate across instruments')
        originals.add(original)
        require(isinstance(spec['qualification_files'],dict),'qualification evidence map required')
        refs={x['signal_id']:x['qualification_evidence_sha256'] for x in b['candidates']}
        require(set(spec['qualification_files'])==set(refs),'candidate evidence file map mismatch')
        for sid,filename in spec['qualification_files'].items():
            require(sha(input_file(input_root,filename))==refs[sid],'qualification evidence file hash mismatch')
        require(b['journal_binding']['packet_sha256']==digest(packet),'replay must bind exact regenerated Phase XIV packet')
        report=analyze(b,packet)
        datasets[symbol]=(b,report,sha(bfile),original)
    require(set(datasets)=={'MNQ','ES'},'both instruments required')
    require(all(datasets[s][1]['start']==datasets['MNQ'][1]['start'] and datasets[s][1]['end']==datasets['MNQ'][1]['end'] for s in datasets),'same historical session window required')
    issued,trusted,pins=map(load,(issued_path,trusted_path,pins_path))
    pins=approved_review_pins(pins,issued,trusted)
    require(not synthetic or not reviews,'synthetic mode cannot ingest independent review claims')
    out.mkdir(mode=0o700)
    db=out/'memory.sqlite'
    write(out/'reliability.json',d);write(out/'evidence.json',packet)
    with MemoryStore(db) as mem:
        for symbol in ('MNQ','ES'):
            b,r,_,_=datasets[symbol]
            recorded,inserted=mem.record_replay(b,packet)
            require(inserted and recorded==r,'memory insertion mismatch')
            write(out/(symbol+'-replay.json'),r)
        for file in reviews:mem.record_review(load(file),pins)
        first=mem.export(pins)
    with MemoryStore(db) as mem:
        for symbol in ('MNQ','ES'):
            b,r,_,_=datasets[symbol]
            recorded,inserted=mem.record_replay(b,packet)
            require(not inserted and recorded==r,'restart/idempotence check failed')
        after=mem.export(pins)
    require(first==after and after['report_count']==2,'memory reopen changed evidence')
    plan=current_plan(db,issued,trusted,pins)
    require(not synthetic or not plan['items'],'synthetic proposal escaped gate')
    write(out/'memory-export.json',after);write(out/'knowledge-plan.json',plan)
    audit=dict(schema='mnq.phase17.acceptance-report.v1',mode=m['mode'],
      state='FIXTURE_PIPELINE_EXECUTED' if synthetic else 'HISTORICAL_PIPELINE_EXECUTED_REVIEW_REQUIRED',
      snapshot_sha256=sha(snapshot_file),packet_sha256=digest(packet),capture_at=packet['captureCompletedAt'],
      historical_diagnostics=d['totals'],market_reports=[dict(instrument=s,contract=datasets[s][1]['contract'],
        bundle_file_sha256=datasets[s][2],original_file_sha256=datasets[s][3],report_id=datasets[s][1]['report_id'],
        bars=datasets[s][1]['bar_count'],candidates=datasets[s][1]['candidate_count'],
        observed_counts=datasets[s][1]['counts'],coverage_as_attested=datasets[s][1]['journal_complete_as_attested'],
        complete_market_minutes=datasets[s][1]['market_minutes_complete']) for s in ('MNQ','ES')],
      source_files_hash_matched=True,source_origin_independently_verified=False,
      restart_duplicate_replay_verified=True,chain_tip=after['chain_tip'],
      reviewed_proposal_count=len(plan['items']),knowledge_release_created=False,
      production_acceptance='BLOCKED',live_connection_verified=False,sim101_verified=False,
      paperOnly=True,tradePermission=False,canPlaceOrders=False,canModifyRisk=False,canModifyStrategy=False,autoApply=False,
      blockers=['Independent source/origin and original export content reconciliation','Full repository and device build acceptance',
                'Independent Sim101 and runtime integration evidence','Founder signed release and authorized Connect transport as applicable'])
    write(out/'acceptance.json',audit) # completion marker, only after all stages
    return audit

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('input','out','dashboard-root','issued','trusted','review-pins'):p.add_argument('--'+n,required=True)
    p.add_argument('--review',action='append',default=[])
    a=p.parse_args()
    try:
        r=run(a.input,a.out,a.dashboard_root,a.issued,a.trusted,a.review_pins,a.review)
        print(r['state']+' | production acceptance BLOCKED')
    except (ValueError,KeyError,TypeError,AttributeError,OSError,sqlite3.Error,subprocess.SubprocessError,ImportError) as exc:
        p.exit(2,'Acceptance stopped; no completed report: '+type(exc).__name__+'\n')
if __name__=='__main__':main()
