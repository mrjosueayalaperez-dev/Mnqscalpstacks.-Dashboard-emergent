"""Run real XIII–XVIII code on fabricated, explicitly synthetic test sessions.

All signing keys are ephemeral fixture keys. Never use as production keys.
"""
from __future__ import annotations
import argparse,base64,copy,hashlib,json,sys,subprocess
from pathlib import Path
from datetime import datetime,timezone,timedelta
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from phase18_benchmark import *
DEMO_NOW=datetime(2026,12,23,16,tzinfo=timezone.utc)
def save(path,x):path.write_text(json.dumps(x,indent=2)+'\n')
def record(key,identity=None):
    raw=key.public_key().public_bytes_raw()
    r=dict(status='ISSUED',algorithm='Ed25519',public_key=base64.b64encode(raw).decode(),fingerprint=hashlib.sha256(raw).hexdigest())
    if identity:r['identity']=identity
    return r
def test_keys():
    private={slug:Ed25519PrivateKey.generate() for slug in ('founder','zelator',*SIGNING_ROLES.values())}
    issued={slug:record(k,'josue-ayala-perez' if slug=='founder' else None) for slug,k in private.items()}
    trusted={'founder':issued['founder'],'reviewers':{'zelator':issued['zelator']}}
    reviewers={'schema':'mnq.phase15.trusted-reviewers.v1','reviewers':{'A8':{'role':'A8','public_key_hex':private['validator'].public_key().public_bytes_raw().hex()},'zelator':{'role':'ZELATOR','public_key_hex':private['zelator'].public_key().public_bytes_raw().hex()}}}
    return private,issued,trusted,reviewers
def sign(body,key,domain):return {**body,'signature':key.sign(domain+canonical(body)).hex()}
def make_response(challenge,case,role,classification,keys_,issued,when):
    slug=SIGNING_ROLES[role]
    body=dict(schema=SCHEMA+'.response.v1',challenge_id=challenge['challenge_id'],case_id=case['case_id'],role=role,
      classification=classification,signed_at=iso(when),key_fingerprint=issued[slug]['fingerprint'])
    return sign(body,keys_[slug],SUB_DOMAIN)
def make_review(challenge,submissions,keys_,issued,when):
    body=dict(schema=SCHEMA+'.review.v1',challenge_id=challenge['challenge_id'],response_digests=sorted(digest(s) for s in submissions),
      signed_at=iso(when),key_fingerprint=issued['zelator']['fingerprint'],reviewer='ZELATOR',attestation='SYNTHETIC_TEST_ONLY')
    return sign(body,keys_['zelator'],SEAL_DOMAIN)
def shift(value,day):
    if isinstance(value,str):return value.replace('2026-12-23T',day+'T')
    if isinstance(value,dict):return {k:shift(v,day) for k,v in value.items()}
    if isinstance(value,list):return [shift(v,day) for v in value]
    return value
def filehash(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def session_inputs(template,out,day,phase17,root,number=4):
    out.mkdir()
    original=load(template/'snapshot.json');snap=shift(original,day)
    rows=snap['journal']['journal']['entries'];expanded=[]
    for idx,row in enumerate(rows):
        for j in range(number):
            v=copy.deepcopy(row);v['seq']=idx*number+j+1;v['signal_id']+='-'+str(j);v['entry']['id']+='-'+str(j);expanded.append(v)
    snap['journal']['journal']['entries']=expanded;snap['journal']['journal']['total']=len(expanded)
    save(out/'snapshot.json',snap)
    packet=json.loads(subprocess.run(['node',str(phase17/'tools/phase17_capture.cjs'),str(root)],
        input=json.dumps(snap),text=True,check=True,capture_output=True).stdout)['packet']
    manifest=load(template/'manifest.json')
    for spec in manifest['markets']:
        symbol=spec['instrument'];b=shift(load(template/spec['bundle']),day)
        b['journal_binding']['packet_sha256']=digest(packet)
        original_path=out/spec['market_export'];save(original_path,dict(synthetic=True,instrument=symbol,bars=b['bars']))
        b['market_source']['original_sha256']=filehash(original_path)
        candidate=b['candidates'][0];b['candidates']=[];spec['qualification_files']={}
        for j in range(number):
            c=copy.deepcopy(candidate);c['signal_id']+='-'+str(j)
            name=symbol+'-qualification-'+str(j)+'.json'
            qpath=out/name;save(qpath,dict(synthetic=True,instrument=symbol,signal_id=c['signal_id'],qualification='qualified'))
            c['qualification_evidence_sha256']=filehash(qpath)
            b['candidates'].append(c);spec['qualification_files'][c['signal_id']]=name
        save(out/spec['bundle'],b)
    save(out/'manifest.json',manifest)

def run_demo(out,phase17,root,template):
    out=Path(out).resolve();out.mkdir(mode=0o700)
    phase17=Path(phase17).resolve();root=Path(root).resolve();template=Path(template).resolve()
    sys.path.insert(0,str(phase17/'tools'))
    from phase17_acceptance import run
    keys_,issued,trusted,reviewers=test_keys()
    for filename,x in [('TEST_ONLY_issued.json',issued),('TEST_ONLY_trusted.json',trusted),('TEST_ONLY_reviewers.json',reviewers)]:save(out/filename,x)
    paths=[out/x for x in ('TEST_ONLY_issued.json','TEST_ONLY_trusted.json','TEST_ONLY_reviewers.json')]
    all_reports=[]
    for name,days in [('baseline',['2026-12-15','2026-12-16','2026-12-17']),('current',['2026-12-19','2026-12-20','2026-12-21'])]:
        sessions=[]
        for day in days:
            inp=out/(day+'-fixture');session_inputs(template,inp,day,phase17,root)
            target=out/(day+'-result');run(inp,target,root,*paths);sessions.append(target)
        ch,private=assemble(sessions,iso(DEMO_NOW-timedelta(hours=1)),DEMO_NOW)
        submissions=[]
        counters=Counter()
        # One role's deliberately engineered errors in baseline; other roles sparse/abstain.
        # This is an arithmetic/contract demonstration, NOT a claim of improved intelligence.
        for case in sorted(private.values(),key=lambda c:(c['session_day'],c['instrument'],c['case_id'])):
            market=case['instrument'];idx=counters[market];counters[market]+=1
            correct=case['label']
            wrong=next(v for v in LABELS if v!=correct)
            classification=wrong if name=='baseline' and idx%4 in (0,1) else correct
            if name=='current' and idx==0:classification=wrong
            submissions.append(make_response(ch,case,'A1',classification,keys_,issued,DEMO_NOW-timedelta(minutes=40)))
            if idx<3:submissions.append(make_response(ch,case,'A8','ABSTAIN',keys_,issued,DEMO_NOW-timedelta(minutes=35)))
        rev=make_review(ch,submissions,keys_,issued,DEMO_NOW-timedelta(minutes=20))
        result=score(ch,private,submissions,rev,issued,trusted,DEMO_NOW)
        save(out/(name+'-challenge.json'),ch);save(out/(name+'-responses.json'),submissions);save(out/(name+'-review.json'),rev);save(out/(name+'-score.json'),result)
        all_reports.append(result)
    comparison=compare(*all_reports);save(out/'comparison.json',comparison)
    for r in comparison['rows']:
        if r['role']=='A1':print('SYNTHETIC DEMO ONLY',r)
    print('Fixture baseline and current processed; no production claim, no keys issued.')
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('out','phase17','dashboard-root','template'):p.add_argument('--'+n,required=True)
    a=p.parse_args();run_demo(a.out,a.phase17,a.dashboard_root,a.template)
