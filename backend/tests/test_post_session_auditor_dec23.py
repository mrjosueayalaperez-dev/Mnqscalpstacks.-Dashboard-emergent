import sys,os; sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from post_session_auditor import classify_event,audit,daily_weekly
def ex(entry,stop,tp): return {"kind":"EXECUTION","ts":"2026-12-22T14:08:00Z","signal_id":"s","entry":{"symbol":"MNQ","fill_price":entry,"sl_price":stop,"tp_price":tp}}
def test_valid(): assert classify_event(ex(27843.25,27760.5,27847.25))['classification']=='valid_entry'
def test_far_target_invalid(): assert classify_event(ex(27778.25,27874.75,26304.5))['classification']=='invalid_entry'
def test_over_cap(): assert classify_event(ex(1000,0,1010))['classification']=='invalid_entry'
def test_missed(): assert classify_event({"kind":"REJECTION","entry":{"reason":"AUTOMATION_PAUSED"}})['classification']=='missed_opportunity'
def test_skipped(): assert classify_event({"kind":"REJECTION","entry":{"reason":"NOT_QUALIFIED"}})['classification']=='correctly_skipped'
def test_unverifiable(): assert classify_event({"kind":"EXECUTION","entry":{}})['classification']=='unverifiable'
def test_delayed_not_verified():
 a=audit([ex(27843.25,27760.5,27847.25)],feed_label="delayed"); assert a['verified_real_time'] is False and a['can_place_orders'] is False
def test_daily(): assert daily_weekly([ex(27843.25,27760.5,27847.25)])['daily']['2026-12-22']['valid_entry']==1
if __name__=='__main__':
 for n,f in sorted(globals().items()):
  if n.startswith('test_'): f(); print(n,'ok')
