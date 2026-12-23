import copy
import json
import sqlite3
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from phase15_replay_memory import (
    ATTESTATIONS, EvidenceError, MemoryStore, analyze, canonical, digest, dt, iso,
    state_at, validate_review, load_json, write_json, main,
)
T="2026-12-23T14:00:00Z"
def at(seconds): return iso(dt(T)+timedelta(seconds=seconds))
def row(seq, kind, signal="s1", instrument="MNQ", when=130, **kw):
    return dict(seq=seq,recordId="row-"+str(seq),kind=kind,time=at(when),signalId=signal,
                instrument=instrument,identityConflict=False,side="BUY",entry=100,stop=95,target=105,priceSource="SIMULATED",**kw)
def fixture(*,synthetic=True,source=None,rows=None,bounded=False):
    rows=[row(1,"EXECUTION")] if rows is None else rows
    packet=dict(schema="mnq.phase14.evidence.v1",paperOnly=True,tradePermission=False,canPlaceOrders=False,
                captureCompletedAt=at(600),journal=dict(rows=rows,returned=len(rows),total=len(rows)+(1 if bounded else 0),
                invalid=0,duplicates=0,conflictingDuplicates=0,identityConflicts=0,
                coverage="BOUNDED_TAIL" if bounded else "ALL_ROWS_REPORTED_NOT_INDEPENDENTLY_PROVEN"))
    bars=[dict(instrument="MNQ",contract="MNQH27",open_time=at(i*60),close_time=at((i+1)*60),
               available_at=at((i+1)*60),open=100,high=101,low=99,close=100) for i in range(5)]
    bars[3]["high"]=106
    candidate=dict(signal_id="s1",instrument="MNQ",contract="MNQH27",decision_time=at(60),
                   available_at=at(60),entry_deadline=at(120),context_bar_close=at(60),strategy="B",
                   qualification="qualified",side="LONG",qualification_evidence_sha256="a"*64)
    bundle=dict(schema="mnq.phase15.replay-input.v1",instrument="MNQ",contract="MNQH27",start=T,end=at(300),
                author="REPLAY_OPERATOR",synthetic=synthetic,
                market_source=dict(id="fixture-source",original_sha256="b"*64,
                                   **{"class":source or ("SYNTHETIC" if synthetic else "NINJATRADER_PLAYBACK_EXPORT")}),
                journal_binding=dict(packet_sha256=digest(packet),instrument="MNQ",contract="MNQH27",complete_scope_attested=True),
                bars=bars,candidates=[candidate])
    return bundle,packet
def bind(b,p): b["journal_binding"]["packet_sha256"]=digest(p)
def status(r,kind="CANDIDATE_TRACE"): return [f["status"] for f in r["findings"] if f["kind"]==kind]
def keys(reviewer="A8"):
    key=Ed25519PrivateKey.generate()
    pins={"schema":"mnq.phase15.trusted-reviewers.v1","reviewers":{reviewer:{"role":"A8","public_key_hex":key.public_key().public_bytes_raw().hex()}}}
    return key,pins
def review_for(r,key,reviewer="A8",verdict="APPROVE_PROPOSAL_ONLY",ids=None):
    body=dict(schema="mnq.phase15.review.v1",report_id=r["report_id"],
              finding_ids=sorted(ids if ids is not None else [f["finding_id"] for f in r["findings"] if f["proposal_eligible"]]),
              reviewer=reviewer,reviewed_at=at(900),verdict=verdict,attestations=ATTESTATIONS)
    return dict(body,signature=key.sign(canonical(body)).hex())

class ReplayTests(unittest.TestCase):
    def test_deterministic_and_no_mutation(self):
        b,p=fixture(); original=copy.deepcopy((b,p))
        a=analyze(b,p);self.assertEqual(a,analyze(b,p));self.assertEqual((b,p),original)
        self.assertFalse(a["canPlaceOrders"]);self.assertFalse(a["market_source_independently_verified"])
    def test_late_recorded(self):
        b,p=fixture();self.assertEqual(status(analyze(b,p)),["RECORDED_AFTER_CANDIDATE_DEADLINE"])
    def test_before_deadline(self):
        b,p=fixture(rows=[row(1,"EXECUTION",when=100)])
        self.assertEqual(status(analyze(b,p)),["ENTRY_RECORDED_BY_CANDIDATE_DEADLINE"])
    def test_pre_candidate_is_conflict(self):
        b,p=fixture(rows=[row(1,"EXECUTION",when=30)])
        self.assertEqual(status(analyze(b,p)),["ENTRY_ID_OR_TIMING_CONFLICT"])
    def test_wrong_side_is_conflict(self):
        b,p=fixture();p["journal"]["rows"][0]["side"]="SELL";bind(b,p)
        self.assertEqual(status(analyze(b,p)),["ENTRY_ID_OR_TIMING_CONFLICT"])
    def test_rejected_not_missed(self):
        b,p=fixture(rows=[row(1,"REJECTION",reason="AUTOMATION_PAUSED")])
        self.assertEqual(status(analyze(b,p)),["REJECTION_OR_HOLD_RECORDED_NOT_MISSED"])
    def test_prior_block_not_eligible_late_proposal(self):
        b,p=fixture(synthetic=False,rows=[row(1,"REJECTION",when=90),row(2,"EXECUTION")])
        a=analyze(b,p);self.assertEqual(status(a),["RECORDED_AFTER_DEADLINE_WITH_BLOCK_HISTORY"])
        self.assertFalse(any(f["proposal_eligible"] for f in a["findings"]))
    def test_absence_bounded_not_missed(self):
        b,p=fixture(rows=[],bounded=True)
        a=analyze(b,p);self.assertEqual(status(a),["NO_ENTRY_OBSERVED_BOUNDED_OR_UNVERIFIED_JOURNAL"])
        self.assertFalse(a["findings"][0]["missed_opportunity_verified"])
    def test_attested_absence_not_verified(self):
        b,p=fixture(synthetic=False,rows=[])
        a=analyze(b,p);self.assertEqual(status(a),["QUALIFIED_CANDIDATE_NO_DECISION_IN_ATTESTED_SCOPE"])
        self.assertTrue(a["findings"][0]["proposal_eligible"]);self.assertFalse(a["findings"][0]["verified"])
    def test_es_never_matches_mnq(self):
        b,p=fixture(rows=[row(1,"EXECUTION",instrument="ES")]);a=analyze(b,p)
        self.assertEqual(a["row_count"],0);self.assertNotEqual(status(a),["RECORDED_AFTER_CANDIDATE_DEADLINE"])
    def test_contract_mismatch_rejected(self):
        b,p=fixture();b["bars"][0]["contract"]="MNQM27"
        with self.assertRaises(EvidenceError): analyze(b,p)
    def test_root_only_rejected(self):
        b,p=fixture();b["contract"]="MNQ"
        with self.assertRaises(EvidenceError): analyze(b,p)
    def test_bad_hash_rejected(self):
        b,p=fixture();p["journal"]["rows"][0]["entry"]=101
        with self.assertRaises(EvidenceError): analyze(b,p)
    def test_paper_authority_rejected(self):
        b,p=fixture();p["tradePermission"]=True;bind(b,p)
        with self.assertRaises(EvidenceError): analyze(b,p)
    def test_non_simulated_execution_never_accepted(self):
        b,p=fixture(synthetic=False);p["journal"]["rows"][0]["priceSource"]="LIVE";bind(b,p)
        r=analyze(b,p);self.assertEqual(r["row_count"],0);self.assertFalse(r["journal_complete_as_attested"])
        self.assertFalse(any(f["proposal_eligible"] for f in r["findings"]))
    def test_nonfinite_bar_rejected(self):
        b,p=fixture();b["bars"][0]["high"]=float("inf")
        with self.assertRaises(EvidenceError): analyze(b,p)
    def test_inconsistent_ohlc_rejected(self):
        b,p=fixture();b["bars"][0]["high"]=90
        with self.assertRaises(EvidenceError): analyze(b,p)
    def test_duplicate_bar_rejected(self):
        b,p=fixture();b["bars"].append(b["bars"][0])
        with self.assertRaises(EvidenceError): analyze(b,p)
    def test_duplicate_candidate_rejected(self):
        b,p=fixture();b["candidates"].append(b["candidates"][0])
        with self.assertRaises(EvidenceError): analyze(b,p)
    def test_future_context_refused(self):
        b,p=fixture();b["bars"][0]["available_at"]=at(61)
        with self.assertRaises(EvidenceError): analyze(b,p)
    def test_cursor_hides_late_bar_and_future_candidate(self):
        b,p=fixture();b["bars"][1]["available_at"]=at(150)
        x=state_at(b,at(119));self.assertEqual(len(x["bars"]),1);self.assertEqual(len(x["candidates"]),1)
        y=state_at(b,at(59));self.assertEqual(y["bars"],[]);self.assertEqual(y["candidates"],[])
        z=state_at(b,at(130));self.assertEqual(len(z["bars"]),1);self.assertNotIn("hiddenFutureCount",z)
    def test_timezone_required(self):
        b,p=fixture();b["bars"][0]["close_time"]="2026-12-23T14:01:00"
        with self.assertRaises(EvidenceError): analyze(b,p)
    def test_missing_minute_stops_touch(self):
        b,p=fixture();b["bars"].pop(3);a=analyze(b,p)
        self.assertEqual(status(a,"MARKET_TOUCH_OBSERVATION"),["MARKET_GAP_BEFORE_OBSERVED_TOUCH"])
        self.assertFalse(a["market_minutes_complete"])
    def test_same_bar_both_ambiguous(self):
        b,p=fixture();b["bars"][3]["low"]=94
        self.assertEqual(status(analyze(b,p),"MARKET_TOUCH_OBSERVATION"),["BOTH_LEVELS_SAME_BAR_AMBIGUOUS"])
    def test_skip_partial_first_bar(self):
        b,p=fixture();b["bars"][2]["low"]=94
        self.assertEqual(status(analyze(b,p),"MARKET_TOUCH_OBSERVATION"),["TARGET_LEVEL_OBSERVED"])
    def test_never_look_after_recorded_exit(self):
        b,p=fixture(rows=[row(1,"EXECUTION"),row(2,"EXIT",when=175)])
        self.assertEqual(status(analyze(b,p),"MARKET_TOUCH_OBSERVATION"),["NO_FULL_BAR"])
    def test_conflicting_exit(self):
        b,p=fixture(rows=[row(1,"EXECUTION"),row(2,"EXIT",when=100)])
        self.assertEqual(status(analyze(b,p),"MARKET_TOUCH_OBSERVATION"),["EXIT_TRACE_CONFLICT"])
    def test_multiple_execution_unverified(self):
        b,p=fixture(rows=[row(1,"EXECUTION"),row(2,"EXECUTION")])
        self.assertEqual(status(analyze(b,p)),["MULTIPLE_EXECUTIONS_INVESTIGATE"])
    def test_scope_attestation_not_enough_to_override_bounded(self):
        b,p=fixture(synthetic=False,bounded=True)
        self.assertFalse(any(f["proposal_eligible"] for f in analyze(b,p)["findings"]))
    def test_proxy_not_eligible(self):
        b,p=fixture(synthetic=False,source="DELAYED_PROXY")
        self.assertFalse(any(f["proposal_eligible"] for f in analyze(b,p)["findings"]))
    def test_unknown_instrument_blocks_completeness(self):
        b,p=fixture(synthetic=False,rows=[row(1,"EXECUTION",instrument=None)])
        self.assertFalse(analyze(b,p)["journal_complete_as_attested"])
    def test_synthetic_not_eligible(self):
        b,p=fixture();self.assertFalse(any(f["proposal_eligible"] for f in analyze(b,p)["findings"]))

class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/"memory.db"
        self.b,self.p=fixture(synthetic=False);self.key,self.pins=keys()
    def tearDown(self): self.tmp.cleanup()
    def test_restart_and_idempotence(self):
        with MemoryStore(self.db) as m:
            r,inserted=m.record_replay(self.b,self.p);self.assertTrue(inserted);tip=m.export()["chain_tip"]
        with MemoryStore(self.db) as m:
            _,inserted=m.record_replay(self.b,self.p);self.assertFalse(inserted)
            self.assertEqual(m.export()["chain_tip"],tip);self.assertEqual(m.export()["report_count"],1)
    def test_unreviewed_no_proposals(self):
        with MemoryStore(self.db) as m:
            m.record_replay(self.b,self.p);self.assertEqual(m.export(self.pins)["proposals"],[])
    def test_valid_review_persists_but_never_auto_applies(self):
        with MemoryStore(self.db) as m:
            r,_=m.record_replay(self.b,self.p);rv=review_for(r,self.key)
            self.assertTrue(m.record_review(rv,self.pins));self.assertFalse(m.record_review(rv,self.pins))
        with MemoryStore(self.db) as m:
            x=m.export(self.pins);self.assertEqual(x["chain_events"],2)
            self.assertEqual(len(x["proposals"]),1);self.assertFalse(x["proposals"][0]["autoApply"])
            self.assertTrue(x["proposals"][0]["requiresFounderApproval"])
            self.assertEqual(m.export()["proposals"],[])
    def test_revocation_disputes_and_blocks_proposal(self):
        with MemoryStore(self.db) as m:
            r,_=m.record_replay(self.b,self.p);m.record_review(review_for(r,self.key),self.pins)
            m.record_review(review_for(r,self.key,verdict="REJECT_PROPOSAL"),self.pins)
            x=m.export(self.pins);self.assertEqual(x["proposals"],[]);self.assertEqual(len(x["rejected_or_disputed"]),1)
    def test_unpinned_or_changed_key_rejects(self):
        with MemoryStore(self.db) as m:
            r,_=m.record_replay(self.b,self.p);review=review_for(r,self.key)
            with self.assertRaises(EvidenceError): m.record_review(review,keys()[1])
            m.record_review(review,self.pins)
            self.assertEqual(m.export(keys()[1])["untrusted_reviews"],1)
            self.assertEqual(m.export(keys()[1])["proposals"],[])
    def test_signature_body_edit_rejected(self):
        r=analyze(self.b,self.p);rv=review_for(r,self.key);rv["verdict"]="REJECT_PROPOSAL"
        with self.assertRaises(EvidenceError): validate_review(rv,r,self.pins)
    def test_review_cannot_predate_captured_journal(self):
        r=analyze(self.b,self.p);rv=review_for(r,self.key)
        rv["reviewed_at"]=at(301)
        rv["signature"]=self.key.sign(canonical({k:v for k,v in rv.items() if k!="signature"})).hex()
        with self.assertRaises(EvidenceError):validate_review(rv,r,self.pins)
    def test_same_public_key_cannot_represent_two_reviewers(self):
        r=analyze(self.b,self.p);pins=copy.deepcopy(self.pins)
        pins["reviewers"]["OTHER"]=pins["reviewers"]["A8"].copy()
        with self.assertRaises(EvidenceError):validate_review(review_for(r,self.key),r,pins)
    def test_self_review_rejected(self):
        self.b["author"]="A8";r=analyze(self.b,self.p)
        with self.assertRaises(EvidenceError): validate_review(review_for(r,self.key),r,self.pins)
    def test_signing_ineligible_finding_rejected(self):
        r=analyze(self.b,self.p);fid=next(f["finding_id"] for f in r["findings"] if not f["proposal_eligible"])
        with self.assertRaises(EvidenceError):validate_review(review_for(r,self.key,ids=[fid]),r,self.pins)
    def test_fixture_signature_cannot_promote(self):
        b,p=fixture();r=analyze(b,p)
        with self.assertRaises(EvidenceError):validate_review(review_for(r,self.key,ids=[r["findings"][0]["finding_id"]]),r,self.pins)
    def test_review_must_target_recorded_report(self):
        with MemoryStore(self.db) as m:
            with self.assertRaises(EvidenceError):m.record_review(review_for(analyze(self.b,self.p),self.key),self.pins)
    def test_triggers_prevent_change_delete(self):
        with MemoryStore(self.db) as m:
            m.record_replay(self.b,self.p)
            for sql in ("DELETE FROM memory_events","UPDATE memory_events SET body='{}'"):
                with self.assertRaises(sqlite3.DatabaseError):m.conn.execute(sql)
    def test_tamper_detected_even_after_trigger_removed(self):
        with MemoryStore(self.db) as m:
            m.record_replay(self.b,self.p)
            m.conn.execute("DROP TRIGGER no_memory_update")
            m.conn.execute("UPDATE memory_events SET event_hash=?",("f"*64,))
        with self.assertRaises(EvidenceError):MemoryStore(self.db)
    def test_existing_project_db_refused(self):
        con=sqlite3.connect(self.db);con.execute("CREATE TABLE bridge_journal(id INTEGER)");con.commit();con.close()
        with self.assertRaises(EvidenceError):MemoryStore(self.db)
        con=sqlite3.connect(self.db);self.assertEqual(con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchone()[0],"bridge_journal");con.close()
    def test_output_refuses_overwrite_and_duplicate_json_keys(self):
        path=Path(self.tmp.name)/"x.json";write_json(path,{"a":1})
        with self.assertRaises(FileExistsError):write_json(path,{"a":2})
        path.write_text('{"a":1,"a":2}')
        with self.assertRaises(EvidenceError):load_json(path)
    def test_cli_replay_then_restart_export(self):
        base=Path(self.tmp.name);bundle=base/"bundle.json";packet=base/"packet.json"
        write_json(bundle,self.b);write_json(packet,self.p)
        self.assertEqual(main(["record-replay",str(bundle),str(packet),"--db",str(self.db),"--out",str(base/"report.json")]),0)
        self.assertEqual(main(["export-memory","--db",str(self.db),"--out",str(base/"memory.json")]),0)
        self.assertEqual(load_json(base/"memory.json")["report_count"],1)

if __name__=="__main__": unittest.main()
