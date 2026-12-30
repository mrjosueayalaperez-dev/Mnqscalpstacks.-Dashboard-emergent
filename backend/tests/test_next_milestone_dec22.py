import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from ninjatrader_paper_adapter import validate_intent, order_preview, reconcile, emergency_stop, planned_risk_usd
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
# Dec 29, 2026 hardening: fees/slippage inside the $369 cap, finite-only numerics.
def test_planned_risk_includes_fees_slippage():
    # 50 pts x $2 = $100 stop risk + $4 fees + $1 slippage = $105 all-in.
    assert planned_risk_usd(I) == 105.0
    p = order_preview(I, S)
    assert p["planned_risk_usd"] == 105.0 and p["est_fees_rt_usd"] == 4.0 and p["est_slippage_usd"] == 1.0
def test_risk_boundary_counts_fees():
    # 182 pts = $364 + $5 = $369 exactly: allowed. One tick wider: rejected,
    # even though the bare stop distance alone would fit under $369.
    assert validate_intent({**I,"stop":27800.0-182.0},S)==(True,[])
    assert "RISK_OVER_369" in validate_intent({**I,"stop":27800.0-182.25},S)[1]
    assert "RISK_OVER_369" in validate_intent({**I,"stop":27800.0-184.5},S)[1]
def test_nan_levels_rejected():
    for k in ("entry","stop","target"):
        ok, r = validate_intent({**I,k:math.nan},S)
        assert not ok and f"{k.upper()}_NOT_FINITE" in r
def test_infinite_levels_rejected():
    for k, v in (("entry",math.inf),("stop",-math.inf),("target",math.inf)):
        ok, r = validate_intent({**I,k:v},S)
        assert not ok and f"{k.upper()}_NOT_FINITE" in r
def test_bool_levels_and_qty_rejected():
    assert "ENTRY_MISSING" in validate_intent({**I,"entry":True},S)[1]
    assert "QTY_NOT_1" in validate_intent({**I,"qty":True},S)[1]
def test_nan_daily_pnl_fails_closed():
    # NaN <= -600 is False; without the finite check this bypassed the gate.
    ok, r = validate_intent(I,{**S,"daily_pnl":math.nan})
    assert not ok and "DAILY_PNL_NOT_FINITE" in r
    ok, r = validate_intent(I,{**S,"daily_pnl":math.inf})
    assert not ok and "DAILY_PNL_NOT_FINITE" in r
def test_planned_risk_none_on_non_finite():
    assert planned_risk_usd({**I,"entry":math.nan}) is None
    assert planned_risk_usd({**I,"stop":math.inf}) is None
def test_reconcile_nan_fill_not_evidence():
    ev=[{"signal_id":"s1","kind":"FILL","price":math.nan}]
    assert reconcile(I,ev)["fill_price"] is None
if __name__=="__main__":
    for n,f in sorted(globals().items()):
        if n.startswith("test_"): f(); print("PASS",n)
