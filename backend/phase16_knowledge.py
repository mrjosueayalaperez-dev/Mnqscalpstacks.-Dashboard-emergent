"""Local Phase XVI coordinator. Integrates Phase XV memory; not a new broker,
Connect transport, key issuer, external agent registration, or strategy engine.
"""
from __future__ import annotations

import argparse
import hashlib
import sqlite3
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from phase15_replay_memory import MemoryStore, EvidenceError, load_json, write_json
from phase16_contract import (
    CoordinationError, require, canonical, digest, is_hash, public_key, founder_key,
    role_public_key, make_plan, validate_plan, make_release, validate_release,
    role_view, verify_ack, ROLES, SIGNING_ROLES, LIMITS, SCOPE, CATEGORIES,
    now_utc, iso,
)

RECEIPT_APP_ID=0x4D513136

def verify_ed25519(key,message,signature):
    try:
        Ed25519PublicKey.from_public_bytes(key).verify(signature,message)
        return True
    except (InvalidSignature,ValueError):
        return False

def approved_review_pins(pins,issued,trusted):
    """Use only locally supplied Phase XV pins that match the existing Connect
    public registry. No arbitrary input/packet key is trusted.
    """
    require(isinstance(pins,dict) and pins.get("schema")=="mnq.phase15.trusted-reviewers.v1" and
            isinstance(pins.get("reviewers"),dict),"Phase XV reviewer pin file required")
    founder_key(issued,trusted)
    mapping={"A8":("validator","A8"),"validator":("validator","A8"),
             "zelator":("zelator","ZELATOR"),"ZELATOR":("zelator","ZELATOR")}
    seen=set(); cleaned={}
    for identity,pin in pins["reviewers"].items():
        require(identity in mapping and isinstance(pin,dict),"reviewer is not a pinned A8 or Zelator identity")
        slug,role=mapping[identity]
        require(slug not in seen and pin.get("role")==role,"duplicate or wrong reviewer role")
        seen.add(slug)
        raw=public_key(issued.get(slug))
        if slug=="zelator":
            require(sum(isinstance(r,dict) and r.get("public_key")==issued[slug]["public_key"] for r in issued.values())==1,
                    "Zelator pin duplicated across Connect identities")
            require(isinstance(trusted.get("reviewers"),dict) and
                    raw==public_key(trusted["reviewers"].get("zelator")),"Zelator trust records disagree")
        elif slug=="validator":
            require(raw==role_public_key(issued,"A8"),"A8 role key mismatch")
        require(raw.hex()==pin.get("public_key_hex"),"Phase XV review key differs from Connect pin")
        cleaned[identity]={"role":role,"public_key_hex":raw.hex()}
    return {"schema":"mnq.phase15.trusted-reviewers.v1","reviewers":cleaned}

def current_plan(memory_path,issued,trusted,review_pins):
    require(Path(memory_path).is_file(),"existing Phase XV memory database required")
    pins=approved_review_pins(review_pins,issued,trusted)
    with MemoryStore(memory_path) as store:
        # Phase XV verifies its hash chain and each review signature on export.
        summary=store.export(pins)
    items=[]
    for p in summary["proposals"]:
        require(p.get("status")=="REVIEWER_ATTESTED_PROPOSAL_ONLY" and
                p.get("requiresFounderApproval") is True and p.get("autoApply") is False and
                p.get("category") in CATEGORIES and is_hash(p.get("report_id")) and is_hash(p.get("finding_id")),
                "Phase XV returned an unexpected proposal")
        review_ids=p.get("review_ids")
        require(isinstance(review_ids,list) and bool(review_ids) and all(is_hash(i) for i in review_ids),
                "missing authenticated review references")
        # Do not copy report IDs/finding IDs, names, instruments, time, prices, review text,
        # account information, or any underlying financial or student data.
        items.append(dict(reference=digest({"report_id":p["report_id"],"finding_id":p["finding_id"]}),
                          category=p["category"],review_reference=digest(sorted(set(review_ids)))))
    return make_plan(summary["chain_tip"],items)

def issue_release(plan,approval,memory_path,issued,trusted,review_pins,now=None):
    now=now or now_utc()
    validate_plan(plan)
    require(plan==current_plan(memory_path,issued,trusted,review_pins),"draft no longer equals current reviewed memory")
    return make_release(plan,approval,issued,trusted,verify_ed25519,now)

def active_release(release,memory_path,issued,trusted,review_pins,now=None):
    now=now or now_utc()
    validate_release(release,issued,trusted,verify_ed25519,now)
    require(release["plan"]==current_plan(memory_path,issued,trusted,review_pins),
            "source memory changed/revoked or keys changed; release is inactive")
    return release

class ReceiptStore:
    """Separate local acknowledgment database, not the trading journal.
    Receipts are independently signed; deletion cannot create a valid ACK.
    Does not prove completeness or external delivery.
    """
    def __init__(self,path):
        self.conn=sqlite3.connect(str(path),timeout=10,isolation_level=None)
        try:
            self.conn.execute("BEGIN IMMEDIATE")
            app=self.conn.execute("PRAGMA application_id").fetchone()[0]
            tables=self.conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
            require(app==RECEIPT_APP_ID or (app==0 and not tables),"refusing non-Phase-XVI database")
            if app==0:
                self.conn.execute(f"PRAGMA application_id={RECEIPT_APP_ID}")
                self.conn.execute("CREATE TABLE receipts(release_id TEXT NOT NULL,role TEXT NOT NULL,body TEXT NOT NULL,PRIMARY KEY(release_id,role))")
                self.conn.execute("CREATE TRIGGER receipt_no_update BEFORE UPDATE ON receipts BEGIN SELECT RAISE(ABORT,'append-only'); END")
                self.conn.execute("CREATE TRIGGER receipt_no_delete BEFORE DELETE ON receipts BEGIN SELECT RAISE(ABORT,'append-only'); END")
            require(self.conn.execute("PRAGMA integrity_check").fetchone()[0]=="ok","receipt database integrity failed")
            self.conn.commit()
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=FULL")
        except Exception:
            self.conn.rollback();self.conn.close();raise
    def __enter__(self): return self
    def __exit__(self,*_): self.conn.close()
    def record(self,receipt,release,issued,now):
        # Caller must first verify active release against current source memory.
        verify_ack(receipt,release,issued,verify_ed25519,now)
        body=canonical(receipt).decode("utf-8")
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            old=self.conn.execute("SELECT body FROM receipts WHERE release_id=? AND role=?",
                                  (receipt["release_id"],receipt["role"])).fetchone()
            if old is not None:
                require(old[0]==body,"conflicting receipt for same release and role")
                self.conn.commit();return False
            self.conn.execute("INSERT INTO receipts VALUES(?,?,?)",(receipt["release_id"],receipt["role"],body))
            self.conn.commit();return True
        except Exception:
            self.conn.rollback();raise
    def verified_roles(self,release,issued,now):
        import json
        good=set();bad=set()
        for role,body in self.conn.execute("SELECT role,body FROM receipts WHERE release_id=?",(release["release_id"],)):
            try:
                receipt=json.loads(body)
                require(isinstance(receipt,dict) and receipt.get("role")==role,"receipt storage identity mismatch")
                verify_ack(receipt,release,issued,verify_ed25519,now)
                good.add(role)
            except (ValueError,TypeError):bad.add(role)
        return good,bad

def record_local_ack(receipt,release,memory_path,issued,trusted,review_pins,receipt_db,now=None):
    now=now or now_utc()
    active_release(release,memory_path,issued,trusted,review_pins,now)
    with ReceiptStore(receipt_db) as store:
        return store.record(receipt,release,issued,now)

def export_status(release,memory_path,issued,trusted,review_pins,receipt_db,now=None):
    now=now or now_utc()
    active_release(release,memory_path,issued,trusted,review_pins,now)
    good=set();bad=set()
    if Path(receipt_db).is_file():
        with ReceiptStore(receipt_db) as store:
            good,bad=store.verified_roles(release,issued,now)
    rows=[]
    for role in ROLES:
        try:
            role_public_key(issued,role)
            state="LOCAL_SIGNED_ACK" if role in good else "INVALID_ACK" if role in bad else "AWAITING_LOCAL_ACK"
        except CoordinationError:
            state="LOCAL_VIEW_ONLY_NO_PIN"
        rows.append(dict(role=role,state=state))
    return dict(schema="mnq.phase16.status.v1",scope=SCOPE,release_id=release["release_id"],
                plan_id=release["plan"]["plan_id"],source_chain_tip=release["plan"]["source_chain_tip"],
                checked_at=iso(now),expires_at=release["authorization"]["expires_at"],
                proposal_count=len(release["plan"]["items"]),roles=rows,local_ack_count=sum(r["state"]=="LOCAL_SIGNED_ACK" for r in rows),
                external_delivery_verified=False,live_connection_verified=False,**LIMITS)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    def args(name,output=True):
        x=sub.add_parser(name)
        for opt in ("memory","issued","trusted","review-pins"):x.add_argument("--"+opt,required=True)
        if output:x.add_argument("--out",required=True)
        return x
    args("draft")
    x=args("release");x.add_argument("--plan",required=True);x.add_argument("--approval",required=True)
    x=args("view");x.add_argument("--release",required=True);x.add_argument("--role",required=True,choices=ROLES)
    x=args("record-ack",False);x.add_argument("--release",required=True);x.add_argument("--receipt",required=True);x.add_argument("--receipt-db",required=True)
    x=args("status");x.add_argument("--release",required=True);x.add_argument("--receipt-db",required=True)
    a=p.parse_args(argv)
    try:
        issued,trusted,pins=map(load_json,(a.issued,a.trusted,a.review_pins))
        common=(a.memory,issued,trusted,pins)
        if a.command=="draft":write_json(a.out,current_plan(*common))
        elif a.command=="release":write_json(a.out,issue_release(load_json(a.plan),load_json(a.approval),*common))
        else:
            release=load_json(a.release)
            if a.command=="view":
                active_release(release,*common)
                write_json(a.out,role_view(release,a.role))
            elif a.command=="record-ack":
                inserted=record_local_ack(load_json(a.receipt),release,*common,a.receipt_db)
                print("ACK_RECORDED" if inserted else "ACK_ALREADY_RECORDED")
            else:write_json(a.out,export_status(release,*common,a.receipt_db))
        return 0
    except (CoordinationError,EvidenceError,OSError,sqlite3.Error,ValueError,TypeError) as exc:
        p.exit(2,"Phase XVI refused: "+str(exc)+"\n")

if __name__=="__main__":raise SystemExit(main())
