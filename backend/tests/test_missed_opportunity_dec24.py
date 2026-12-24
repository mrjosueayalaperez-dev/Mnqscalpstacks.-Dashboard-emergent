import sys,os; sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from missed_opportunity import review_session, cause_for
def rej(reason,seq=1,sid="s1"): return {"kind":"REJECTION","seq":seq,"signal_id":sid,"ts":"2026-12-23T14:00:00Z","entry":{"reason":reason}}
def test_paused_missed_rule():
 r=review_session([rej("AUTOMATION_PAUSED")]); s=r["sessions"]["2026-12-23"]
 assert s["missed_count"]==1 and s["missed_by_cause"]=={"RULE":1}
def test_risk_blocked_missed_via_signal_alerts():
 r=review_session([rej("RISK_CAP_EXCEEDED")]); assert r["sessions"]["2026-12-23"]["missed_count"]==1
def test_not_qualified_not_missed():
 r=review_session([rej("NOT_QUALIFIED")]); assert r["sessions"]["2026-12-23"]["missed_count"]==0
def test_stale_data_cause(): assert cause_for("STALE_RANGE","correctly_skipped")=="DATA"
def test_recognition_cause(): assert cause_for("RECOGNITION_FAILURE","missed_opportunity")=="RECOGNITION"
def test_unknown_unverifiable(): assert cause_for("???","correctly_skipped")=="UNVERIFIABLE"
def test_agent_join_and_missing():
 r=review_session([rej("AUTOMATION_PAUSED")],[{"agent_id":"A9","signal_id":"s1"}])
 row=r["sessions"]["2026-12-23"]["rows"][0]; assert row["contributing_agents"]==["A9"] and row["missingEvidence"]==[]
 r2=review_session([rej("AUTOMATION_PAUSED")]); assert "agent_attribution" in r2["sessions"]["2026-12-23"]["rows"][0]["missingEvidence"]
def test_paper_gates():
 r=review_session([]); assert r["paper_only"] and r["canPlaceOrders"] is False and r["autoApply"] is False
 assert r["risk_cap_per_trade"]==369.0 and r["daily_max_loss"]==-600.0
def test_connect_draft_hash():
 r=review_session([rej("AUTOMATION_PAUSED")]); p=r["connect_evidence_packet"]
 assert p["status"]=="DRAFT_ONLY_NOT_LIVE" and p["live_connected"]==0 and len(p["sha256"])==64
def test_en_es_summary():
 s=review_session([rej("AUTOMATION_PAUSED")])["sessions"]["2026-12-23"]
 assert "missed" in s["enforcer_summary_en"] and "perdidas" in s["enforcer_summary_es"]
