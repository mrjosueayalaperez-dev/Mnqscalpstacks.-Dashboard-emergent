import base64
import copy
import hashlib
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from phase15_replay_memory import MemoryStore, ATTESTATIONS, canonical as replay_canonical, digest as replay_digest
from phase16_contract import (AUTH_DOMAIN, ACK_DOMAIN, CoordinationError, ROLES, SIGNING_ROLES,
                              canonical,digest,iso,make_plan,make_release,role_view,validate_release,verify_ack)
from phase16_knowledge import (approved_review_pins,current_plan,issue_release,active_release,export_status,
                               record_local_ack,ReceiptStore,verify_ed25519)

UTC=timezone.utc
BASE=datetime(2026,12,23,14,tzinfo=UTC)
NOW=BASE+timedelta(hours=1)
def at(sec):return iso(BASE+timedelta(seconds=sec))
def record(key,identity=None):
    raw=key.public_key().public_bytes_raw()
    r=dict(status="ISSUED",algorithm="Ed25519",public_key=base64.b64encode(raw).decode(),
           fingerprint=hashlib.sha256(raw).hexdigest())
    if identity:r["identity"]=identity
    return r
def keys():
    keys={slug:Ed25519PrivateKey.generate() for slug in set(SIGNING_ROLES.values())|{"founder","zelator","muse","moose"}}
    issued={slug:record(key) for slug,key in keys.items()}
    trusted={"founder":record(keys["founder"],"josue-ayala-perez"),"reviewers":{"zelator":record(keys["zelator"],"zelator")}}
    pins={"schema":"mnq.phase15.trusted-reviewers.v1","reviewers":{"A8":{"role":"A8","public_key_hex":keys["validator"].public_key().public_bytes_raw().hex()}}}
    return keys,issued,trusted,pins

# Test-only constructed data exercises the non-synthetic review eligibility branch.
# It is NOT evidence or a genuine NinjaTrader export.
def fixture(synthetic=False,signal="fixture-signal"):
    row=dict(seq=1,recordId="test-row",kind="EXECUTION",time=at(130),signalId=signal,instrument="MNQ",
             identityConflict=False,side="BUY",entry=100,stop=95,target=105,priceSource="SIMULATED")
    packet=dict(schema="mnq.phase14.evidence.v1",paperOnly=True,tradePermission=False,canPlaceOrders=False,
                captureCompletedAt=at(600),journal=dict(rows=[row],returned=1,total=1,
                invalid=0,duplicates=0,identityConflicts=0,conflictingDuplicates=0,coverage="ALL_ROWS_REPORTED_NOT_INDEPENDENTLY_PROVEN"))
    bars=[dict(instrument="MNQ",contract="MNQH27",open_time=at(i*60),close_time=at((i+1)*60),available_at=at((i+1)*60),
               open=100,high=101,low=99,close=100) for i in range(5)]
    c=dict(signal_id=signal,instrument="MNQ",contract="MNQH27",decision_time=at(60),available_at=at(60),
           entry_deadline=at(120),context_bar_close=at(60),strategy="B",qualification="qualified",side="LONG",
           qualification_evidence_sha256="a"*64)
    bundle=dict(schema="mnq.phase15.replay-input.v1",instrument="MNQ",contract="MNQH27",start=at(0),end=at(300),
                author="FIXTURE_OPERATOR",synthetic=synthetic,
                market_source={"id":"FIXTURE","original_sha256":"b"*64,"class":"SYNTHETIC" if synthetic else "NINJATRADER_PLAYBACK_EXPORT"},
                journal_binding=dict(packet_sha256=replay_digest(packet),instrument="MNQ",contract="MNQH27",complete_scope_attested=True),
                bars=bars,candidates=[c])
    return bundle,packet

def review(report,key,verdict="APPROVE_PROPOSAL_ONLY"):
    body=dict(schema="mnq.phase15.review.v1",report_id=report["report_id"],
              finding_ids=sorted(f["finding_id"] for f in report["findings"] if f["proposal_eligible"]),
              reviewer="A8",reviewed_at=at(800),verdict=verdict,attestations=ATTESTATIONS)
    return {**body,"signature":key.sign(replay_canonical(body)).hex()}

def approval(plan,key,issued,when=NOW,ttl=timedelta(minutes=30)):
    body=dict(schema="mnq.phase16.authorization.v1",plan_id=plan["plan_id"],decision="AUTHORIZE_LOCAL_KNOWLEDGE_REVIEW_ONLY",
              issued_at=iso(when),expires_at=iso(when+ttl),founder_key_fingerprint=issued["founder"]["fingerprint"])
    return {**body,"signature":key.sign(AUTH_DOMAIN+canonical(body)).hex()}

def ack(release,role,key,issued,when=NOW):
    body=dict(schema="mnq.phase16.ack.v1",release_id=release["release_id"],view_id=role_view(release,role)["view_id"],role=role,
              received_at=iso(when),disposition="ACKNOWLEDGED_READ_ONLY",key_fingerprint=issued[SIGNING_ROLES[role]]["fingerprint"])
    return {**body,"signature":key.sign(ACK_DOMAIN+canonical(body)).hex()}

class TestCoordination(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/"replay.db";self.receipt_db=Path(self.tmp.name)/"ack.db"
        self.keys,self.issued,self.trusted,self.pins=keys()
        self.common=(self.db,self.issued,self.trusted,self.pins)
        with MemoryStore(self.db) as m:
            self.report,_=m.record_replay(*fixture())
    def tearDown(self):self.tmp.cleanup()
    def approve_proposal(self):
        with MemoryStore(self.db) as m:m.record_review(review(self.report,self.keys["validator"]),self.pins)
        return current_plan(*self.common)
    def released(self):
        plan=self.approve_proposal()
        return issue_release(plan,approval(plan,self.keys["founder"],self.issued),*self.common,now=NOW)
    def test_unreviewed_plan_empty(self):
        p=current_plan(*self.common);self.assertEqual(p["items"],[]);self.assertEqual(len(p["recipients"]),15)
    def test_empty_release_refused_even_with_founder_signature(self):
        p=current_plan(*self.common)
        with self.assertRaises(CoordinationError):issue_release(p,approval(p,self.keys["founder"],self.issued),*self.common,now=NOW)
    def test_reviewed_plan_minimal_and_deterministic(self):
        p=self.approve_proposal();self.assertEqual(p,current_plan(*self.common));self.assertEqual(len(p["items"]),1)
        self.assertEqual(set(p["items"][0]),{"reference","category","review_reference"})
        text=json.dumps(p)
        for private in ("MNQH27","fixture-signal","test-row","FIXTURE_OPERATOR","entry_price","daily_pnl",self.report["report_id"]):
            self.assertNotIn(private,text)
    def test_signed_founder_authorization_and_all_roles(self):
        r=self.released();self.assertFalse(r["tradePermission"]);self.assertFalse(r["autoApply"])
        views=[role_view(r,x) for x in ROLES]
        self.assertEqual(len({v["task_code"] for v in views}),15)
        self.assertTrue(all(not v["canPlaceOrders"] and not v["liveRegistrationAuthorized"] for v in views))
    def test_key_mismatch_reviews_denied(self):
        pins=copy.deepcopy(self.pins);pins["reviewers"]["A8"]["public_key_hex"]="a"*64
        with self.assertRaises(CoordinationError):approved_review_pins(pins,self.issued,self.trusted)
    def test_review_alias_same_key_denied(self):
        pins=copy.deepcopy(self.pins);pins["reviewers"]["validator"]=pins["reviewers"]["A8"]
        with self.assertRaises(CoordinationError):approved_review_pins(pins,self.issued,self.trusted)
    def test_founder_anchor_inconsistent_refused(self):
        t=copy.deepcopy(self.trusted);t["founder"]=record(self.keys["muse"],"josue-ayala-perez")
        with self.assertRaises(CoordinationError):approved_review_pins(self.pins,self.issued,t)
    def test_duplicate_founder_key_refused(self):
        issued=copy.deepcopy(self.issued);issued["director"]=issued["founder"]
        with self.assertRaises(CoordinationError):approved_review_pins(self.pins,issued,self.trusted)
    def test_duplicate_zelator_key_refused(self):
        issued=copy.deepcopy(self.issued);issued["director"]=issued["zelator"]
        pins=copy.deepcopy(self.pins);pins["reviewers"]["zelator"]={"role":"ZELATOR","public_key_hex":self.keys["zelator"].public_key().public_bytes_raw().hex()}
        with self.assertRaises(CoordinationError):approved_review_pins(pins,issued,self.trusted)
    def test_no_unknown_role_views(self):
        r=self.released()
        with self.assertRaises(CoordinationError):role_view(r,"BROKER")
    def test_approval_scope_changed_refused(self):
        p=self.approve_proposal();a=approval(p,self.keys["founder"],self.issued);a["decision"]="AUTHORIZE_TRADING"
        with self.assertRaises(CoordinationError):issue_release(p,a,*self.common,now=NOW)
    def test_wrong_founder_signature_refused(self):
        p=self.approve_proposal();a=approval(p,self.keys["muse"],self.issued)
        with self.assertRaises(CoordinationError):issue_release(p,a,*self.common,now=NOW)
    def test_approval_expires_and_future_refused(self):
        p=self.approve_proposal()
        for when in (NOW-timedelta(hours=1),NOW+timedelta(minutes=1)):
            with self.assertRaises(CoordinationError):issue_release(p,approval(p,self.keys["founder"],self.issued,when=when),*self.common,now=NOW)
    def test_approval_max_ttl(self):
        p=self.approve_proposal();a=approval(p,self.keys["founder"],self.issued,ttl=timedelta(hours=3))
        with self.assertRaises(CoordinationError):issue_release(p,a,*self.common,now=NOW)
    def test_plan_injected_field_refused(self):
        p=self.approve_proposal();a=approval(p,self.keys["founder"],self.issued);p["items"][0]["price"]=99
        with self.assertRaises(CoordinationError):issue_release(p,a,*self.common,now=NOW)
    def test_plan_must_match_current_memory_even_if_signed(self):
        p=self.approve_proposal();forged=make_plan(p["source_chain_tip"],[{"reference":"a"*64,"category":"INVESTIGATE_ENTRY_TIMING","review_reference":"b"*64}])
        with self.assertRaises(CoordinationError):issue_release(forged,approval(forged,self.keys["founder"],self.issued),*self.common,now=NOW)
    def test_new_memory_invalidates_earlier_release(self):
        r=self.released()
        with MemoryStore(self.db) as m:m.record_replay(*fixture(signal="another"))
        with self.assertRaises(CoordinationError):active_release(r,*self.common,now=NOW)
    def test_review_rejection_invalidates_earlier_release(self):
        r=self.released()
        with MemoryStore(self.db) as m:m.record_review(review(self.report,self.keys["validator"],"REJECT_PROPOSAL"),self.pins)
        self.assertEqual(current_plan(*self.common)["items"],[])
        with self.assertRaises(CoordinationError):active_release(r,*self.common,now=NOW)
    def test_key_pin_rotation_invalidates_current_release(self):
        r=self.released();pins=copy.deepcopy(self.pins);pins["reviewers"]={}
        with self.assertRaises(CoordinationError):active_release(r,self.db,self.issued,self.trusted,pins,now=NOW)
    def test_release_tampering_refused(self):
        r=self.released();r["tradePermission"]=True
        with self.assertRaises(CoordinationError):active_release(r,*self.common,now=NOW)
    def test_local_ack_persists_and_duplicate_idempotent(self):
        r=self.released();a=ack(r,"A9",self.keys["sentinel"],self.issued)
        self.assertTrue(record_local_ack(a,r,*self.common,self.receipt_db,now=NOW))
        self.assertFalse(record_local_ack(a,r,*self.common,self.receipt_db,now=NOW))
        status=export_status(r,*self.common,self.receipt_db,now=NOW)
        self.assertEqual(status["local_ack_count"],1);self.assertFalse(status["live_connection_verified"])
        self.assertEqual(next(x["state"] for x in status["roles"] if x["role"]=="A9"),"LOCAL_SIGNED_ACK")
    def test_unissued_roles_are_local_views_only(self):
        status=export_status(self.released(),*self.common,self.receipt_db,now=NOW)
        self.assertEqual({x["role"] for x in status["roles"] if x["state"]=="LOCAL_VIEW_ONLY_NO_PIN"},{"SCOUT","GUARDIAN","ENFORCER","TEACHER"})
        self.assertEqual(status["local_ack_count"],0)
    def test_wrong_role_key_rejected(self):
        r=self.released();a=ack(r,"A9",self.keys["director"],self.issued)
        with self.assertRaises(CoordinationError):record_local_ack(a,r,*self.common,self.receipt_db,now=NOW)
    def test_wrong_view_digest_refused_even_when_signed(self):
        r=self.released();a=ack(r,"A1",self.keys["director"],self.issued)
        a["view_id"]="b"*64;a["signature"]=self.keys["director"].sign(ACK_DOMAIN+canonical({k:v for k,v in a.items() if k!="signature"})).hex()
        with self.assertRaises(CoordinationError):record_local_ack(a,r,*self.common,self.receipt_db,now=NOW)
    def test_outside_release_window_ack_refused(self):
        r=self.released();a=ack(r,"A1",self.keys["director"],self.issued,when=NOW-timedelta(seconds=1))
        with self.assertRaises(CoordinationError):record_local_ack(a,r,*self.common,self.receipt_db,now=NOW)
    def test_ack_after_expiry_refused(self):
        r=self.released()
        with self.assertRaises(CoordinationError):record_local_ack(ack(r,"A1",self.keys["director"],self.issued),r,*self.common,self.receipt_db,now=NOW+timedelta(minutes=31))
    def test_ack_conflicting_duplicate_refused(self):
        r=self.released();a=ack(r,"A1",self.keys["director"],self.issued)
        record_local_ack(a,r,*self.common,self.receipt_db,now=NOW)
        b=ack(r,"A1",self.keys["director"],self.issued,when=NOW+timedelta(seconds=1))
        with self.assertRaises(CoordinationError):record_local_ack(b,r,*self.common,self.receipt_db,now=NOW+timedelta(seconds=2))
    def test_same_key_for_multiple_roles_refused(self):
        r=self.released();issued=copy.deepcopy(self.issued);issued["sentinel"]=issued["director"]
        a=ack(r,"A9",self.keys["director"],issued)
        with self.assertRaises(CoordinationError):verify_ack(a,r,issued,verify_ed25519,NOW)
    def test_wrong_database_is_never_modified(self):
        with self.assertRaises(CoordinationError):ReceiptStore(self.db)
        with MemoryStore(self.db) as m:self.assertEqual(m.export(self.pins)["report_count"],1)
    def test_receipt_changes_blocked(self):
        r=self.released();record_local_ack(ack(r,"A1",self.keys["director"],self.issued),r,*self.common,self.receipt_db,now=NOW)
        with ReceiptStore(self.receipt_db) as s:
            with self.assertRaises(sqlite3.DatabaseError):s.conn.execute("DELETE FROM receipts")
    def test_synthetic_cannot_promote_into_plan(self):
        with MemoryStore(self.db) as m:m.record_replay(*fixture(synthetic=True,signal="synthetic"))
        self.assertEqual(current_plan(*self.common)["items"],[])
    def test_missing_memory_not_created(self):
        missing=Path(self.tmp.name)/"missing.db"
        with self.assertRaises(CoordinationError):current_plan(missing,self.issued,self.trusted,self.pins)
        self.assertFalse(missing.exists())

if __name__=="__main__":unittest.main()
