import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from ninjatrader_paper_adapter import validate_intent, order_preview, reconcile, emergency_stop
I = {"account":"Sim101","instrument":"MNQ","contract_expiry":"03-26","qty":1,"side":"LONG","signal_id":"s1","entry":27800.0,"stop":27750.0,"target":27900.0}
S = {"daily_pnl":0,"position_open":False,"automation_paused":False,"kill_switch":False,"host_heartbeat_ok":True,"addon_heartbeat_ok":True,"account_seen":"Sim101"}
def test_valid(): assert validate_intent(I,S)==(True,[])
def test_live_account_rejected(): assert "ACCOUNT_NOT_SIM101" in validate_intent({**I,"account":"Live"},S)[1]
def test_risk_cap(): assert "RISK_OVER_369" in validate_intent({**I,"stop":27500.0},S)[1]
def test_daily_600(): assert "DAILY_LOSS_LIMIT" in validate_intent(I,{**S,"daily_pnl":-600})[1]
def test_paused_default(): assert "AUTOMATION_PAUSED" in validate_intent(I,{**S,"automation_paused":True})[1]
def test_offline_fails_closed(): assert not validate_intent(I,{**S,"addon_heartbeat_ok":False})[0]
def test_preview_paper_only():
    p=order_preview(I,S); assert p["paper_only"] and not p["live_order_capability"] and p["flatten_et"]=="15:30"
def test_reconcile():
    ev=[{"signal_id":"s1","kind":k} for k in ("ACK","FILL","STOP_WORKING","TARGET_WORKING")]
    ev[1]["price"]=27801.0; r=reconcile(I,ev); assert r["bracket_attached"] and r["fill_price"]==27801.0
def test_emergency(): assert emergency_stop(S)["requires_founder_restart"]
if __name__=="__main__":
    for n,f in sorted(globals().items()):
        if n.startswith("test_"): f(); print("PASS",n)
