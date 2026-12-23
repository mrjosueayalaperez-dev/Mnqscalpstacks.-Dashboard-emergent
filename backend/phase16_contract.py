"""Phase XVI shared, transport-neutral engineering-only contract.

No private data, raw trades, signals, price, PnL, account information,
student records, free-text instructions, credentials, or order authority
are admitted. Copied identically to the dashboard and Connect repos.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

UTC=timezone.utc
SCOPE="MNQ_ENGINEERING_PAPER_ONLY"
POLICY="PHASE16_FIXED_ROLE_ROUTING_V1"
AUTH_DOMAIN=b"MNQ-PHASE16-FOUNDER-AUTH-V1\n"
ACK_DOMAIN=b"MNQ-PHASE16-LOCAL-ACK-V1\n"
MAX_TTL=timedelta(hours=2)
MAX_ITEMS=100
CATEGORIES=("INVESTIGATE_ENTRY_TIMING","INVESTIGATE_MISSING_DECISION_TRACE")
ROLES=("A1","A2","A3","A4","A5","A6","A7","A8","A9",
       "SCOUT","ANALYST","GUARDIAN","ENFORCER","TEACHER","CONNECT")
SIGNING_ROLES={"A1":"director","A2":"market-data","A3":"dom","A4":"footprint-delta",
               "A5":"volume-candle","A6":"market-structure","A7":"cross-market",
               "A8":"validator","A9":"sentinel","ANALYST":"analyst","CONNECT":"supervisor"}
TASKS={
    "A1":"COORDINATE_REVIEW_QUEUE",
    "A2":"REVIEW_SOURCE_TIMESTAMPS_AND_PROVENANCE",
    "A3":"REVIEW_ORDERFLOW_EVIDENCE_AVAILABILITY",
    "A4":"REVIEW_FOOTPRINT_EVIDENCE_AVAILABILITY",
    "A5":"REVIEW_CLOSED_CANDLE_EVIDENCE_AVAILABILITY",
    "A6":"REVIEW_STRUCTURE_EVIDENCE_AVAILABILITY",
    "A7":"REVIEW_CROSS_MARKET_CONTEXT_BOUNDARIES",
    "A8":"REVIEW_INDEPENDENT_EVIDENCE_AND_CONFLICTS",
    "A9":"WATCH_AND_REPORT_UNAUTHORIZED_ADOPTION",
    "SCOUT":"REVIEW_OBSERVATION_COVERAGE",
    "ANALYST":"INVESTIGATE_RECORDED_PROCESS_GAPS",
    "GUARDIAN":"REVIEW_SAFETY_BOUNDARIES",
    "ENFORCER":"EXPLAIN_REVIEW_STATUS_WITHOUT_ACTION",
    "TEACHER":"REVIEW_EDUCATION_ELIGIBILITY_ONLY",
    "CONNECT":"OVERSEE_REVIEW_METADATA_AND_RELAY",
}
LIMITS=dict(paperOnly=True,tradePermission=False,canPlaceOrders=False,
            canModifyRisk=False,canModifyStrategy=False,autoApply=False,
            liveRegistrationAuthorized=False,requiresFounderApproval=True)

class CoordinationError(ValueError): pass

def require(ok,msg):
    if not ok: raise CoordinationError(msg)

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf-8")

def digest(x): return hashlib.sha256(canonical(x)).hexdigest()

def is_hash(x): return isinstance(x,str) and re.fullmatch(r"[a-f0-9]{64}",x) is not None

def is_hex_signature(x): return isinstance(x,str) and re.fullmatch(r"[a-f0-9]{128}",x) is not None

def stamp(x):
    require(isinstance(x,str) and len(x)<=40 and re.search(r"(?:Z|[+-]\d{2}:\d{2})$",x),"invalid time")
    try:
        return datetime.fromisoformat(x.replace("Z","+00:00")).astimezone(UTC)
    except (ValueError,OverflowError) as exc: raise CoordinationError("invalid time") from exc

def iso(x): return x.astimezone(UTC).isoformat().replace("+00:00","Z")

def now_utc(): return datetime.now(UTC)

def exact_dict(x,keys,msg):
    require(isinstance(x,dict) and set(x)==set(keys),msg)

def check_limits(x):
    require(all(k in x and type(x[k]) is bool and x[k] is v for k,v in LIMITS.items()),"permission boundary mismatch")

def public_key(record):
    require(isinstance(record,dict) and record.get("status")=="ISSUED" and record.get("algorithm")=="Ed25519",
            "Connect role is not an issued Ed25519 pin")
    try: raw=base64.b64decode(record["public_key"],validate=True)
    except (KeyError,ValueError,TypeError) as exc: raise CoordinationError("invalid public pin") from exc
    require(len(raw)==32 and base64.b64encode(raw).decode("ascii")==record["public_key"] and record.get("fingerprint")==hashlib.sha256(raw).hexdigest(),"public pin fingerprint mismatch")
    return raw

def verify_signature(public, message, signature_hex, verifier):
    require(is_hex_signature(signature_hex),"invalid signature encoding")
    require(verifier(public,message,bytes.fromhex(signature_hex)) is True,"signature not verified")

def founder_key(issued,trusted):
    require(isinstance(issued,dict) and isinstance(trusted,dict),"trusted Connect public records required")
    anchor=trusted.get("founder")
    require(isinstance(anchor,dict) and anchor.get("identity")=="josue-ayala-perez","unexpected founder trust identity")
    key=public_key(anchor)
    require(key==public_key(issued.get("founder")),"founder pin records disagree")
    require(sum(isinstance(r,dict) and r.get("public_key")==anchor["public_key"] for r in issued.values())==1,
            "founder pin duplicated across Connect identities")
    return key

def make_plan(chain_tip,items):
    require(is_hash(chain_tip),"invalid source chain tip")
    require(isinstance(items,list) and len(items)<=MAX_ITEMS,"too many proposal items")
    body=dict(schema="mnq.phase16.plan.v1",scope=SCOPE,route_policy=POLICY,source_chain_tip=chain_tip,
              items=sorted(items,key=lambda i:i["reference"]),recipients=list(ROLES),**LIMITS)
    plan={**body,"plan_id":digest(body)}
    validate_plan(plan)
    return plan

def validate_plan(plan):
    exact_dict(plan,{"schema","scope","route_policy","source_chain_tip","items","recipients","plan_id",*LIMITS},"unexpected plan fields")
    check_limits(plan)
    require(plan["schema"]=="mnq.phase16.plan.v1" and plan["scope"]==SCOPE and plan["route_policy"]==POLICY,
            "unsupported plan scope or policy")
    require(is_hash(plan["source_chain_tip"]) and plan["recipients"]==list(ROLES),"invalid chain or role scope")
    items=plan["items"]
    require(isinstance(items,list) and len(items)<=MAX_ITEMS,"invalid proposal list")
    refs=[]
    for item in items:
        exact_dict(item,{"reference","category","review_reference"},"unexpected proposal metadata")
        require(is_hash(item["reference"]) and is_hash(item["review_reference"]) and item["category"] in CATEGORIES,
                "invalid proposal metadata")
        refs.append(item["reference"])
    require(refs==sorted(set(refs)),"proposal references must be sorted and unique")
    require(is_hash(plan["plan_id"]) and digest({k:v for k,v in plan.items() if k!="plan_id"})==plan["plan_id"],
            "plan digest mismatch")
    return plan

def approval_body(approval):
    exact_dict(approval,{"schema","plan_id","decision","issued_at","expires_at","founder_key_fingerprint","signature"},"unexpected approval fields")
    require(approval["schema"]=="mnq.phase16.authorization.v1" and approval["decision"]=="AUTHORIZE_LOCAL_KNOWLEDGE_REVIEW_ONLY",
            "founder authorization is not for local proposal review")
    require(is_hash(approval["plan_id"]) and is_hash(approval["founder_key_fingerprint"]),"invalid approval IDs")
    issued,expires=stamp(approval["issued_at"]),stamp(approval["expires_at"])
    require(issued<expires<=issued+MAX_TTL,"approval expiration exceeds two hours or is invalid")
    require(is_hex_signature(approval["signature"]),"invalid authorization signature")
    return {k:v for k,v in approval.items() if k!="signature"}

def verify_approval(plan,approval,issued,trusted,verifier,now):
    validate_plan(plan)
    require(bool(plan["items"]),"no reviewer-attested proposals to release")
    body=approval_body(approval)
    require(approval["plan_id"]==plan["plan_id"],"approval does not bind exact plan")
    require(stamp(approval["issued_at"])<=now<stamp(approval["expires_at"]),"authorization is future-dated or expired")
    key=founder_key(issued,trusted)
    require(hashlib.sha256(key).hexdigest()==approval["founder_key_fingerprint"],"authorization names wrong founder key")
    verify_signature(key,AUTH_DOMAIN+canonical(body),approval["signature"],verifier)

def make_release(plan,approval,issued,trusted,verifier,now):
    verify_approval(plan,approval,issued,trusted,verifier,now)
    body=dict(schema="mnq.phase16.release.v1",plan=plan,authorization=approval,**LIMITS)
    return {**body,"release_id":digest(body)}

def validate_release(release,issued,trusted,verifier,now):
    exact_dict(release,{"schema","plan","authorization","release_id",*LIMITS},"unexpected release fields")
    check_limits(release)
    require(release["schema"]=="mnq.phase16.release.v1" and is_hash(release["release_id"]) and
            digest({k:v for k,v in release.items() if k!="release_id"})==release["release_id"],"release digest mismatch")
    verify_approval(release["plan"],release["authorization"],issued,trusted,verifier,now)
    return release

def role_view(release,role):
    """Caller must verify release AND current source chain first."""
    require(role in ROLES and role in release["plan"]["recipients"],"role not in approved plan")
    body=dict(schema="mnq.phase16.role-view.v1",release_id=release["release_id"],role=role,
              task_code=TASKS[role],expires_at=release["authorization"]["expires_at"],
              items=[dict(item) for item in release["plan"]["items"]],**LIMITS)
    return {**body,"view_id":digest(body)}

def ack_body(receipt):
    exact_dict(receipt,{"schema","release_id","view_id","role","received_at","disposition","key_fingerprint","signature"},
               "unexpected acknowledgment fields")
    require(receipt["schema"]=="mnq.phase16.ack.v1" and receipt["disposition"]=="ACKNOWLEDGED_READ_ONLY",
            "invalid acknowledgment disposition")
    require(all(is_hash(receipt[k]) for k in ("release_id","view_id","key_fingerprint")) and receipt["role"] in SIGNING_ROLES,
            "invalid acknowledgment role or digest")
    stamp(receipt["received_at"])
    require(is_hex_signature(receipt["signature"]),"invalid acknowledgment signature")
    return {k:v for k,v in receipt.items() if k!="signature"}

def role_public_key(issued,role):
    require(isinstance(issued,dict) and role in SIGNING_ROLES,"role has no pinned Connect identity")
    raw=public_key(issued.get(SIGNING_ROLES[role]))
    # Refuse aliases sharing the same identity with another known roster role
    # or the founder; no single key can acknowledge several distinct roles.
    same=0
    for slug,record in issued.items():
        if isinstance(record,dict) and record.get("public_key")==issued[SIGNING_ROLES[role]].get("public_key"):
            same+=1
    require(same==1,"role key duplicated across Connect identities")
    return raw

def verify_ack(receipt,release,issued,verifier,now):
    body=ack_body(receipt)
    view=role_view(release,receipt["role"])
    require(receipt["release_id"]==release["release_id"] and receipt["view_id"]==view["view_id"],
            "acknowledgment bound to different release or view")
    received=stamp(receipt["received_at"])
    require(stamp(release["authorization"]["issued_at"])<=received<=now and received<stamp(release["authorization"]["expires_at"]),
            "acknowledgment outside release window")
    key=role_public_key(issued,receipt["role"])
    require(hashlib.sha256(key).hexdigest()==receipt["key_fingerprint"],"acknowledgment key fingerprint mismatch")
    verify_signature(key,ACK_DOMAIN+canonical(body),receipt["signature"],verifier)
    return True
