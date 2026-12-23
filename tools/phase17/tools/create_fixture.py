"""Create exclusively synthetic dual-market fixtures; not market or account evidence."""
import argparse, hashlib, json, subprocess
from datetime import datetime,timedelta,timezone
from pathlib import Path
def generate(out,root):
    out=Path(out);out.mkdir(parents=True)
    base=datetime(2026,12,23,14,tzinfo=timezone.utc)
    def ts(seconds):return (base+timedelta(seconds=seconds)).isoformat().replace('+00:00','Z')
    def write(name,body):
        p=out/name;p.write_text(json.dumps(body,indent=2)+'\n');return hashlib.sha256(p.read_bytes()).hexdigest()
    agents=[dict(agent_id=f'A{i}',status='OK',record_count=1,classifications={},trade_permission=False,supporting_only=True,records=[{}]) for i in range(1,10)]
    snap=dict(agentContext=dict(generated_at=ts(599),agents=agents,paper_only=True,supporting_only=True,trade_permission=False),
      agentReports=dict(generated_at=ts(599),paper_only=True,trade_permission=False,reports=[dict(agent_id=a['agent_id'],role='fixture-role',trade_permission=False,signed=False,report=dict(a,generated_at=ts(599),paper_only=True)) for a in agents]),
      bridge=dict(environment='PAPER',paper=dict(position=dict(qty=0),fills_source='SIMULATED'),
      connectivity=dict(provider='NOT_CONNECTED',feed=dict(price_age_seconds=1,price_source_ts=ts(599),checked_at_et=ts(599),age_basis='source_ts',stale=False,live_feed=False)),
      risk=dict(daily_pnl=0,max_daily_loss=-600,strategy_b_paper_profile=dict(risk_cap_dollars=369),recovery_block=None,consistency_block=None)),
      operator=dict(persistence_ok=True,journal_failures=0,daily_pnl=0,position=dict(qty=0)),
      deployment=dict(live_cme=False,feed_label='SYNTHETIC_FIXTURE'),
      journal=dict(journal=dict(total=2,entries=[
        dict(seq=1,ts=ts(130),kind='EXECUTION',signal_id='fixture-MNQ',entry=dict(id='fixture-row-MNQ',symbol='MNQ',action='BUY',fill_price=100,sl_price=95,tp_price=105,fill_price_source='SIMULATED')),
        dict(seq=2,ts=ts(90),kind='REJECTION',signal_id='fixture-ES',entry=dict(id='fixture-row-ES',symbol='ES',action='BUY',reason='FIXTURE_HOLD'))])),
      evidenceCapture=dict(startedAt=ts(590),completedAt=ts(600),timings=[]))
    write('snapshot.json',snap)
    c=json.loads(subprocess.run(['node',str(Path(__file__).with_name('phase17_capture.cjs')),str(root)],input=json.dumps(snap),text=True,capture_output=True,check=True).stdout)
    packet=c['packet']
    packet_hash=hashlib.sha256(json.dumps(packet,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    markets=[]
    for symbol in ('MNQ','ES'):
        contract=symbol+'H27';sid='fixture-'+symbol
        bars=[dict(instrument=symbol,contract=contract,open_time=ts(i*60),close_time=ts((i+1)*60),available_at=ts((i+1)*60),open=100,high=101,low=99,close=100) for i in range(5)]
        original=write(symbol+'-FAKE-market.json',dict(synthetic=True,instrument=symbol,bars=bars))
        evidence=write(symbol+'-FAKE-qualification.json',dict(synthetic=True,instrument=symbol,signal_id=sid,qualification='qualified'))
        bundle=dict(schema='mnq.phase15.replay-input.v1',instrument=symbol,contract=contract,start=ts(0),end=ts(300),
          author='SYNTHETIC_FIXTURE',synthetic=True,market_source=dict(id='SYNTHETIC_FIXTURE',original_sha256=original,**{'class':'SYNTHETIC'}),
          journal_binding=dict(packet_sha256=packet_hash,instrument=symbol,contract=contract,complete_scope_attested=True),bars=bars,
          candidates=[dict(signal_id=sid,instrument=symbol,contract=contract,decision_time=ts(60),available_at=ts(60),entry_deadline=ts(120),context_bar_close=ts(60),strategy='B',qualification='qualified',side='LONG',qualification_evidence_sha256=evidence)])
        write(symbol+'-bundle.json',bundle)
        markets.append(dict(instrument=symbol,bundle=symbol+'-bundle.json',market_export=symbol+'-FAKE-market.json',qualification_files={sid:symbol+'-FAKE-qualification.json'}))
    write('manifest.json',dict(schema='mnq.phase17.acceptance-input.v1',mode='SYNTHETIC_FIXTURE',snapshot='snapshot.json',markets=markets))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);p.add_argument('--dashboard-root',required=True);a=p.parse_args();generate(a.out,a.dashboard_root)
