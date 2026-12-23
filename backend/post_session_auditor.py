"""Strategy B V5 Post-Session Auditor. Read-only, paper only.
Classifies journal/recognition events using only fields present at event time.
Never places orders, never invents levels, delayed/proxy != verified real-time."""
RISK_CAP=369.0; DAILY_LIMIT=-600.0
def _f(v):
 try: return float(v)
 except Exception: return None
def classify_event(ev):
 e=ev.get('entry',ev) if isinstance(ev,dict) else {}
 kind=ev.get('kind'); reason=e.get('reason') or (e.get('bridge') or {}).get('risk_decision',{}).get('reason')
 entry,stop,tp=_f(e.get('fill_price')),_f(e.get('sl_price')),_f(e.get('tp_price'))
 marker={"ts":ev.get('ts') or e.get('ts'),"symbol":e.get('symbol'),"entry":entry,"stop":stop,"tp1":tp,"tp2":e.get('tp2_price'),"signal_id":ev.get('signal_id')}
 if kind=='EXECUTION':
  if entry is None or stop is None or tp is None: return {**marker,"classification":"unverifiable","evidence":"missing entry/stop/target"}
  risk=abs(entry-stop)*2.0+5.0  # MNQ $2/pt + fees/slippage allowance in profile
  target_pts=abs(tp-entry)
  if risk>RISK_CAP: return {**marker,"classification":"invalid_entry","evidence":f"planned risk ${risk:.2f} > $369"}
  if target_pts>400: return {**marker,"classification":"invalid_entry","evidence":f"target {target_pts:.2f} pts away - stale/absurd boundary, not scalp target"}
  return {**marker,"classification":"valid_entry","evidence":f"planned risk ${risk:.2f} within cap"}
 if kind=='REJECTION':
  if reason in ('AUTOMATION_PAUSED','POSITION_ALREADY_OPEN'): return {**marker,"classification":"missed_opportunity","evidence":reason}
  if reason=='NOT_QUALIFIED': return {**marker,"classification":"correctly_skipped","evidence":reason}
  if reason: return {**marker,"classification":"correctly_skipped","evidence":reason}
  return {**marker,"classification":"unverifiable","evidence":"rejection without reason"}
 if kind=='EXIT': return {**marker,"classification":"exit_recorded","evidence":e.get('action')}
 return {**marker,"classification":"unverifiable","evidence":f"unknown kind {kind}"}
def audit(events, feed_label="delayed"):
 rows=[classify_event(e) for e in events]
 from collections import Counter
 counts=Counter(r['classification'] for r in rows)
 verified = feed_label in ('cme_real_time','live_cme')
 return {"paper_only":True,"can_place_orders":False,"feed_label":feed_label,"verified_real_time":verified,
  "note":"Delayed/proxy data is never verified real-time evidence." if not verified else "CME real-time labeled by source.",
  "counts":dict(counts),"markers":rows,
  "es":"unverifiable - no ES executions in MNQ paper journal; ES evaluated separately, one combined paper position"}
def daily_weekly(events):
 from collections import Counter,defaultdict
 d=defaultdict(Counter); w=defaultdict(Counter)
 for e in events:
  ts=str(e.get('ts') or '')[:10]; c=classify_event(e)['classification']
  if ts: d[ts][c]+=1; w[ts[:7]][c]+=1
 return {"daily":{k:dict(v) for k,v in sorted(d.items())},"monthly_rollup":{k:dict(v) for k,v in sorted(w.items())}}
