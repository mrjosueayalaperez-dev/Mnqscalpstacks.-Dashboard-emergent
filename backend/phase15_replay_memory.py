"""Offline evidence replay and append-only proposal memory. No broker/server/strategy imports.

Inputs are operator-supplied historical bars, BEFORE-deadline candidate records
and a Phase XIV JSON export. No algorithm requalification, fills, profit or
production acceptance is inferred. Reviewer keys are pinned out of band.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

UTC = timezone.utc
MINUTE = timedelta(minutes=1)
LIMITS = dict(paperOnly=True, tradePermission=False, canPlaceOrders=False,
              canModifyRisk=False, canModifyStrategy=False, autoApply=False)
APP_ID = 0x4D513135
ZERO = "0" * 64
SOURCE_CLASSES = {"NINJATRADER_PLAYBACK_EXPORT", "LICENSED_EXCHANGE_EXPORT",
                  "DELAYED_PROXY", "SYNTHETIC"}
REVIEW_ROLES = {"A8", "ZELATOR", "INDEPENDENT_REVIEWER"}
ATTESTATIONS = ["SOURCE_PROVENANCE_REVIEWED", "CONTRACT_BINDING_REVIEWED",
                "CANDIDATE_TIMING_AND_QUALIFICATION_REVIEWED",
                "JOURNAL_COVERAGE_REVIEWED"]
PROPOSALS = {
    "RECORDED_AFTER_CANDIDATE_DEADLINE": "INVESTIGATE_ENTRY_TIMING",
    "QUALIFIED_CANDIDATE_NO_DECISION_IN_ATTESTED_SCOPE": "INVESTIGATE_MISSING_DECISION_TRACE",
}
MAX_BARS = 20_000
MAX_CANDIDATES = 5_000
MAX_ROWS = 20_000


class EvidenceError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise EvidenceError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def is_hash(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{64}", value))


def identifier(value, field):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.:@-]{1,160}", value),
            f"{field}: bounded identifier required")
    return value


def dt(value):
    require(isinstance(value, str) and re.search(r"(?:Z|[+-]\d{2}:\d{2})$", value),
            "timezone-aware ISO timestamp required")
    try:
        x = datetime.fromisoformat(value.replace("Z", "+00:00"))
        require(x.tzinfo is not None, "timestamp timezone required")
        return x.astimezone(UTC)
    except (ValueError, OverflowError) as exc:
        raise EvidenceError("invalid timestamp") from exc


def iso(value):
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def price(value):
    require(number(value) and value > 0, "positive finite price required")
    return value


def utcnow():
    return datetime.now(UTC)


def parse_bundle(bundle):
    require(isinstance(bundle, dict) and bundle.get("schema") == "mnq.phase15.replay-input.v1",
            "unsupported replay input schema")
    instrument = bundle.get("instrument")
    require(instrument in ("MNQ", "ES"), "MNQ/ES only; no proxy substitutions")
    contract = identifier(bundle.get("contract"), "contract")
    require(re.fullmatch(instrument + r"[FGHJKMNQUVXZ](?:[0-9]{2}|[0-9]{4})", contract),
            "explicit futures contract required; no continuous or root-only symbols")
    start, end = dt(bundle.get("start")), dt(bundle.get("end"))
    require(start < end and end-start <= timedelta(days=14) and
            start.second == start.microsecond == end.second == end.microsecond == 0,
            "minute-aligned bounded replay window required")
    author = identifier(bundle.get("author"), "author")
    source = bundle.get("market_source")
    require(isinstance(source, dict) and source.get("class") in SOURCE_CLASSES,
            "recognized market source class required")
    require(is_hash(source.get("original_sha256")), "original market export SHA-256 required")
    source_id = identifier(source.get("id"), "market source id")
    synthetic = bundle.get("synthetic")
    require(type(synthetic) is bool, "explicit synthetic boolean required")
    require(source["class"] != "SYNTHETIC" or synthetic, "synthetic source cannot be relabeled")
    binding = bundle.get("journal_binding")
    require(isinstance(binding, dict) and is_hash(binding.get("packet_sha256")) and
            binding.get("instrument") == instrument and binding.get("contract") == contract and
            type(binding.get("complete_scope_attested")) is bool,
            "explicit journal hash/contract binding and scope attestation required")
    bars_raw, cand_raw = bundle.get("bars"), bundle.get("candidates")
    require(isinstance(bars_raw, list) and 0 < len(bars_raw) <= MAX_BARS,
            "bounded nonempty minute-bar list required")
    require(isinstance(cand_raw, list) and len(cand_raw) <= MAX_CANDIDATES,
            "bounded candidate list required")
    bars = {}
    for bar in bars_raw:
        require(isinstance(bar, dict), "invalid bar")
        begin, close, known = dt(bar.get("open_time")), dt(bar.get("close_time")), dt(bar.get("available_at"))
        require(start <= begin < close <= end and close-begin == MINUTE and
                begin.second == begin.microsecond == 0 and known >= close,
                "bar is not a closed, in-scope minute known at or after close")
        require(bar.get("instrument") == instrument and bar.get("contract") == contract,
                "bar instrument/contract mismatch")
        require(begin not in bars, "duplicate minute bar")
        o,h,l,c = (price(bar.get(k)) for k in ("open","high","low","close"))
        require(l <= min(o,c) <= max(o,c) <= h, "inconsistent OHLC")
        bars[begin] = dict(open_time=iso(begin), close_time=iso(close), available_at=iso(known),
                           instrument=instrument, contract=contract, open=o, high=h, low=l, close=c)
    candidates = []
    used = set()
    for item in cand_raw:
        require(isinstance(item, dict), "invalid candidate")
        sid = identifier(item.get("signal_id"), "signal id")
        require(sid not in used, "duplicate candidate signal id")
        used.add(sid)
        decision, available, deadline = (dt(item.get(k)) for k in ("decision_time","available_at","entry_deadline"))
        context = dt(item.get("context_bar_close"))
        require(start <= context <= decision <= available <= deadline <= end,
                "candidate context, availability, deadline or scope inconsistent")
        require(item.get("instrument") == instrument and item.get("contract") == contract,
                "candidate instrument/contract mismatch")
        require(item.get("strategy") == "B" and item.get("qualification") in ("qualified","not_qualified"),
                "explicit pre-decision Strategy B qualification required")
        require(item.get("side") in ("LONG","SHORT"), "candidate direction required")
        require(is_hash(item.get("qualification_evidence_sha256")),
                "original qualification evidence digest required")
        bar = bars.get(context-MINUTE)
        require(bar is not None and dt(bar["available_at"]) <= decision,
                "candidate relies on absent or not-yet-available context bar")
        candidates.append(dict(signal_id=sid,instrument=instrument,contract=contract,
                               decision_time=iso(decision),available_at=iso(available),entry_deadline=iso(deadline),
                               context_bar_close=iso(context),strategy="B", qualification=item["qualification"],
                               side=item["side"],qualification_evidence_sha256=item["qualification_evidence_sha256"]))
    return dict(instrument=instrument,contract=contract,start=iso(start),end=iso(end),
                author=author,source_class=source["class"],source_id=source_id,
                source_sha256=source["original_sha256"],synthetic=synthetic,
                packet_sha256=binding["packet_sha256"],complete_scope_attested=binding["complete_scope_attested"],
                bars=bars,candidates=sorted(candidates,key=lambda x:(x["decision_time"],x["signal_id"])))


def state_at(bundle, instant):
    """No future bars, future candidate records, future counts, or outcomes."""
    replay = parse_bundle(bundle)
    cursor = dt(instant)
    require(dt(replay["start"]) <= cursor <= dt(replay["end"]), "cursor outside replay scope")
    return dict(schema="mnq.phase15.cursor.v1",cursor=iso(cursor),
                instrument=replay["instrument"],contract=replay["contract"],
                bars=[b for _,b in sorted(replay["bars"].items()) if dt(b["close_time"])<=cursor and dt(b["available_at"])<=cursor],
                candidates=[c for c in replay["candidates"] if dt(c["available_at"])<=cursor],
                independentVerification=False, **LIMITS)


def normalize_packet(packet, replay):
    require(isinstance(packet, dict) and packet.get("schema")=="mnq.phase14.evidence.v1" and
            packet.get("paperOnly") is True and packet.get("tradePermission") is False and
            packet.get("canPlaceOrders") is False,
            "Phase XIV paper-only evidence export required")
    require(digest(packet)==replay["packet_sha256"], "journal digest mismatch")
    journal = packet.get("journal")
    require(isinstance(journal, dict) and isinstance(journal.get("rows"),list) and
            len(journal["rows"]) <= MAX_ROWS, "invalid journal rows")
    rows=[]; seen=set(); issues=0
    for row in journal["rows"]:
        if not isinstance(row,dict):
            issues+=1; continue
        if row.get("instrument") != replay["instrument"]:
            # Unknown records may hide a decision; never assume they belong to another instrument.
            if row.get("instrument") not in ("MNQ","ES"): issues+=1
            continue
        try:
            timestamp=dt(row.get("time"))
        except EvidenceError:
            issues+=1; continue
        if not dt(replay["start"])<=timestamp<=dt(replay["end"]): continue
        kind=row.get("kind")
        if kind not in ("EXECUTION","EXIT","REJECTION","HELD","DUPLICATE"): continue
        if kind=="EXECUTION" and row.get("priceSource")!="SIMULATED":
            issues+=1; continue
        try:
            sig=identifier(row.get("signalId"),"journal signal")
            rid=row.get("recordId")
            seq=row.get("seq")
            key=("seq",seq) if type(seq) is int and seq>=0 else ("id",identifier(rid,"journal record"))
        except EvidenceError:
            issues+=1; continue
        if key in seen or row.get("identityConflict") is not False:
            issues+=1; continue
        seen.add(key)
        rows.append(dict(id=str(key[0])+":"+str(key[1]),time=iso(timestamp),signal_id=sig,kind=kind,
                         side=row.get("side") if row.get("side") in ("BUY","SELL","LONG","SHORT") else None,
                         entry=row.get("entry") if number(row.get("entry")) else None,
                         stop=row.get("stop") if number(row.get("stop")) else None,
                         target=row.get("target") if number(row.get("target")) else None,
                         reason=row.get("reason") if isinstance(row.get("reason"),str) and re.fullmatch(r"[A-Z0-9_-]{1,64}",row["reason"]) else None))
    complete = False
    try:
        complete = (replay["complete_scope_attested"] and journal.get("coverage")=="ALL_ROWS_REPORTED_NOT_INDEPENDENTLY_PROVEN"
                    and type(journal.get("returned")) is int and type(journal.get("total")) is int
                    and journal["returned"]==journal["total"]==len(journal["rows"])
                    and all(type(journal.get(k)) is int and journal[k]==0 for k in ("invalid","duplicates","identityConflicts","conflictingDuplicates"))
                    and issues==0 and dt(packet.get("captureCompletedAt"))>=dt(replay["end"]))
    except EvidenceError:
        complete=False
    rows.sort(key=lambda r:(r["time"],r["id"]))
    return rows, complete, issues


def full_market_coverage(replay):
    expected=dt(replay["start"])
    while expected < dt(replay["end"]):
        if expected not in replay["bars"]: return False
        expected+=MINUTE
    return True


def first_touch(execution,replay,exits):
    """Observe first full closed minute after recorded entry: never infer fills.
    Stop/target within one candle are ambiguous; an absent minute stops evaluation.
    """
    ent,stop,target=execution["entry"],execution["stop"],execution["target"]
    if not all(number(x) and x>0 for x in (ent,stop,target)):
        return dict(status="LEVELS_UNVERIFIABLE",actual_fill_verified=False)
    side=execution["side"]
    long=side in ("BUY","LONG")
    if side not in ("BUY","LONG","SELL","SHORT") or not (stop<ent<target if long else target<ent<stop):
        return dict(status="LEVEL_DIRECTION_CONFLICT",actual_fill_verified=False)
    at=dt(execution["time"])
    cursor=at.replace(second=0,microsecond=0)
    if cursor<at: cursor+=MINUTE
    if len(exits)>1 or (exits and dt(exits[0]["time"])<at):
        return dict(status="EXIT_TRACE_CONFLICT",actual_fill_verified=False)
    window_end=min(dt(replay["end"]),dt(exits[0]["time"])) if exits else dt(replay["end"])
    scanned=0
    while cursor+MINUTE<=window_end:
        b=replay["bars"].get(cursor)
        if b is None:return dict(status="MARKET_GAP_BEFORE_OBSERVED_TOUCH",missing_at=iso(cursor),actual_fill_verified=False)
        scanned+=1
        stopped=(b["low"]<=stop) if long else (b["high"]>=stop)
        targeted=(b["high"]>=target) if long else (b["low"]<=target)
        if stopped or targeted:
            return dict(status="BOTH_LEVELS_SAME_BAR_AMBIGUOUS" if stopped and targeted else
                        "STOP_LEVEL_OBSERVED" if stopped else "TARGET_LEVEL_OBSERVED",
                        bar_close=b["close_time"],bar_available_at=b["available_at"],actual_fill_verified=False)
        cursor+=MINUTE
    return dict(status="NO_LEVEL_TOUCH_IN_OBSERVED_WINDOW" if scanned else "NO_FULL_BAR",
                observed_full_bars=scanned, window_end=iso(window_end),actual_fill_verified=False)


def analyze(bundle,packet):
    replay=parse_bundle(bundle)
    rows,complete,issues=normalize_packet(packet,replay)
    market_complete=full_market_coverage(replay)
    eligible_source=replay["source_class"] in {"NINJATRADER_PLAYBACK_EXPORT","LICENSED_EXCHANGE_EXPORT"} and not replay["synthetic"]
    by_signal=defaultdict(list)
    for r in rows: by_signal[r["signal_id"]].append(r)
    findings=[]
    def append(f):
        f=dict(f,verified=False,proposal_eligible=eligible_source and market_complete and complete and f.get("status") in PROPOSALS)
        f["finding_id"]=digest(f)
        findings.append(f)
    for c in replay["candidates"]:
        events=by_signal[c["signal_id"]]; executions=[r for r in events if r["kind"]=="EXECUTION"]
        blocked=[r for r in events if r["kind"] in ("REJECTION","HELD")]
        status="QUALIFICATION_NOT_CONFIRMED"
        matching_side={"LONG":("BUY","LONG"),"SHORT":("SELL","SHORT")}[c["side"]]
        if len(executions)>1: status="MULTIPLE_EXECUTIONS_INVESTIGATE"
        elif executions and (executions[0]["side"] not in matching_side or dt(executions[0]["time"])<dt(c["available_at"])):
            status="ENTRY_ID_OR_TIMING_CONFLICT"
        elif c["qualification"]=="qualified":
            if executions:
                status=(("RECORDED_AFTER_DEADLINE_WITH_BLOCK_HISTORY" if blocked else "RECORDED_AFTER_CANDIDATE_DEADLINE") if dt(executions[0]["time"])>dt(c["entry_deadline"])
                        else "ENTRY_RECORDED_BY_CANDIDATE_DEADLINE")
            elif blocked: status="REJECTION_OR_HOLD_RECORDED_NOT_MISSED"
            elif events: status="OTHER_DECISION_EVIDENCE_INVESTIGATE"
            elif complete: status="QUALIFIED_CANDIDATE_NO_DECISION_IN_ATTESTED_SCOPE"
            else: status="NO_ENTRY_OBSERVED_BOUNDED_OR_UNVERIFIED_JOURNAL"
        append(dict(kind="CANDIDATE_TRACE",signal_id=c["signal_id"],status=status,
                    decision_time=c["decision_time"],available_at=c["available_at"],deadline=c["entry_deadline"],
                    candidate_evidence_sha256=c["qualification_evidence_sha256"],
                    entry_time=executions[0]["time"] if len(executions)==1 else None,
                    journal_row_ids=[r["id"] for r in events], missed_opportunity_verified=False))
    for r in rows:
        if r["kind"]=="EXECUTION":
            append(dict(kind="MARKET_TOUCH_OBSERVATION",signal_id=r["signal_id"],recorded_at=r["time"],
                        entry=r["entry"],stop=r["stop"],target=r["target"],journal_row_ids=[r["id"]],
                        **first_touch(r,replay,[x for x in by_signal[r["signal_id"]] if x["kind"]=="EXIT"])))
    result=dict(schema="mnq.phase15.report.v1",instrument=replay["instrument"],contract=replay["contract"],
                start=replay["start"],end=replay["end"],author=replay["author"],
                source_class=replay["source_class"],source_id=replay["source_id"],source_sha256=replay["source_sha256"],
                synthetic=replay["synthetic"],bundle_sha256=digest(bundle),packet_sha256=digest(packet),
                packet_captured_at=iso(dt(packet["captureCompletedAt"])) if isinstance(packet.get("captureCompletedAt"),str) and complete else None,
                market_minutes_complete=market_complete,journal_complete_as_attested=complete,
                journal_issues=issues,bar_count=len(replay["bars"]),candidate_count=len(replay["candidates"]),
                row_count=len(rows),findings=findings,counts=dict(Counter(f["status"] for f in findings)),
                market_source_independently_verified=False,automatic_learning=False, **LIMITS)
    return {**result,"report_id":digest(result)}


def check_report(report):
    require(isinstance(report,dict) and is_hash(report.get("report_id")), "invalid stored report identity")
    unsigned={k:v for k,v in report.items() if k!="report_id"}
    require(digest(unsigned)==report["report_id"] and report.get("schema")=="mnq.phase15.report.v1",
            "stored report hash mismatch")


def review_body(review):
    allowed={"schema","report_id","finding_ids","reviewer","reviewed_at","verdict","attestations","signature"}
    require(isinstance(review,dict) and set(review)==allowed and review.get("schema")=="mnq.phase15.review.v1",
            "review fields/schema invalid")
    require(is_hash(review.get("report_id")), "review report id invalid")
    identifier(review.get("reviewer"),"reviewer")
    dt(review.get("reviewed_at"))
    ids=review.get("finding_ids")
    require(isinstance(ids,list) and 0<len(ids)<=MAX_CANDIDATES and all(is_hash(x) for x in ids)
            and ids==sorted(set(ids)), "review findings must be unique sorted hashes")
    require(review.get("verdict") in ("APPROVE_PROPOSAL_ONLY","REJECT_PROPOSAL"), "invalid review verdict")
    require(review.get("attestations")==ATTESTATIONS,"all review attestations required")
    require(isinstance(review.get("signature"),str) and re.fullmatch(r"[0-9a-f]{128}",review["signature"]),
            "64-byte Ed25519 signature hex required")
    return {k:v for k,v in review.items() if k!="signature"}


def validate_review(review,report,pins):
    """A valid signature authenticates a pinned reviewer's attestation, not source truth."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    check_report(report)
    body=review_body(review)
    require(review["report_id"]==report["report_id"],"review targets a different report")
    require(review["reviewer"]!=report["author"],"self-review not accepted")
    require(dt(review["reviewed_at"])>=dt(report["end"]),"review predates replay window")
    require(report.get("packet_captured_at") and dt(review["reviewed_at"])>=dt(report["packet_captured_at"]),
            "review predates captured journal evidence")
    require(not report["synthetic"] and report["source_class"] in ("NINJATRADER_PLAYBACK_EXPORT","LICENSED_EXCHANGE_EXPORT"),
            "synthetic/proxy evidence cannot be accepted into review memory")
    require(isinstance(pins,dict) and pins.get("schema")=="mnq.phase15.trusted-reviewers.v1"
            and isinstance(pins.get("reviewers"),dict),"out-of-band pinned reviewers required")
    pin=pins["reviewers"].get(review["reviewer"])
    require(isinstance(pin,dict) and pin.get("role") in REVIEW_ROLES and is_hash(pin.get("public_key_hex")),
            "reviewer public key not pinned for an independent role")
    pin_key=pin["public_key_hex"]
    # One key cannot be represented as two reviewer identities.
    require(sum(isinstance(v,dict) and v.get("public_key_hex")==pin_key for v in pins["reviewers"].values())==1,
            "reviewer key reused under multiple identities")
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(pin_key)).verify(bytes.fromhex(review["signature"]),canonical(body))
    except (InvalidSignature, ValueError) as exc:
        raise EvidenceError("review signature invalid") from exc
    found={f["finding_id"]:f for f in report["findings"]}
    for fid in review["finding_ids"]:
        f=found.get(fid)
        require(f and f["proposal_eligible"] and f["status"] in PROPOSALS,
                "review may only address proposal-eligible replay findings")
    return hashlib.sha256(bytes.fromhex(pin_key)).hexdigest()


class MemoryStore:
    """Separate SQLite database; never use the bridge or signal journal file.
    Hash chain is tamper-evident under stable tip, not proof against total rewrite.
    """
    def __init__(self,path):
        self.conn=sqlite3.connect(str(path),timeout=10,isolation_level=None)
        self.conn.row_factory=sqlite3.Row
        try:
            self.conn.execute("BEGIN IMMEDIATE")
            app=self.conn.execute("PRAGMA application_id").fetchone()[0]
            tables=self.conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
            require(app==APP_ID or (app==0 and not tables),"refusing to modify non-Phase-XV database")
            if app==0:
                self.conn.execute(f"PRAGMA application_id={APP_ID}")
                self.conn.execute("""CREATE TABLE memory_events(
                    seq INTEGER PRIMARY KEY, event_id TEXT UNIQUE NOT NULL,
                    kind TEXT NOT NULL CHECK(kind IN ('REPLAY','REVIEW')),
                    body TEXT NOT NULL, previous_hash TEXT NOT NULL, event_hash TEXT UNIQUE NOT NULL)""")
                self.conn.execute("""CREATE TRIGGER no_memory_update BEFORE UPDATE ON memory_events
                    BEGIN SELECT RAISE(ABORT,'append-only'); END""")
                self.conn.execute("""CREATE TRIGGER no_memory_delete BEFORE DELETE ON memory_events
                    BEGIN SELECT RAISE(ABORT,'append-only'); END""")
            require(self.conn.execute("PRAGMA integrity_check").fetchone()[0]=="ok","SQLite integrity check failed")
            self._events()
            self.conn.commit()
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=FULL")
        except Exception:
            self.conn.rollback()
            self.conn.close()
            raise

    def __enter__(self): return self
    def __exit__(self,*args): self.conn.close()

    def _events(self):
        rows=self.conn.execute("SELECT * FROM memory_events ORDER BY seq").fetchall()
        out=[]; previous=ZERO
        for n,row in enumerate(rows,1):
            try: body=json.loads(row["body"])
            except json.JSONDecodeError as exc: raise EvidenceError("invalid ledger JSON") from exc
            if row["kind"]=="REPLAY":
                check_report(body)
                identity_ok=body["report_id"]==row["event_id"]
            elif row["kind"]=="REVIEW":
                review_body(body)
                identity_ok=digest(body)==row["event_id"]
            else: identity_ok=False
            computed=digest(dict(seq=n,event_id=row["event_id"],kind=row["kind"],body=body,previous_hash=previous))
            require(row["seq"]==n and row["previous_hash"]==previous and row["event_hash"]==computed and identity_ok,
                    "memory chain verification failed")
            previous=computed
            out.append(dict(seq=n,event_id=row["event_id"],kind=row["kind"],body=body,event_hash=computed))
        return out

    def _append_locked(self,events,event_id,kind,body):
        existing=next((e for e in events if e["event_id"]==event_id),None)
        if existing:
            require(existing["body"]==body and existing["kind"]==kind,"event identity collision")
            return False
        seq=len(events)+1
        previous=events[-1]["event_hash"] if events else ZERO
        event_hash=digest(dict(seq=seq,event_id=event_id,kind=kind,body=body,previous_hash=previous))
        self.conn.execute("INSERT INTO memory_events VALUES(?,?,?,?,?,?)",
                          (seq,event_id,kind,canonical(body).decode("utf-8"),previous,event_hash))
        return True

    def record_replay(self,bundle,packet):
        report=analyze(bundle,packet)
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            inserted=self._append_locked(self._events(),report["report_id"],"REPLAY",report)
            self.conn.commit()
            return report,inserted
        except Exception:
            self.conn.rollback();raise

    def record_review(self,review,pins):
        require(isinstance(review,dict),"invalid review")
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            events=self._events()
            report=next((e["body"] for e in events if e["kind"]=="REPLAY" and
                         e["event_id"]==review.get("report_id")),None)
            require(report is not None,"review must reference a previously recorded replay")
            validate_review(review,report,pins)
            inserted=self._append_locked(events,digest(review),"REVIEW",review)
            self.conn.commit()
            return inserted
        except Exception:
            self.conn.rollback();raise

    def export(self,pins=None):
        events=self._events()
        reports={e["event_id"]:e["body"] for e in events if e["kind"]=="REPLAY"}
        accepted=defaultdict(list); untrusted=0
        for e in events:
            if e["kind"]!="REVIEW": continue
            review=e["body"]; report=reports.get(review["report_id"])
            try:
                require(report is not None,"orphan review")
                fingerprint=validate_review(review,report,pins)
            except EvidenceError:
                untrusted+=1;continue
            for fid in review["finding_ids"]:
                accepted[(review["report_id"],fid)].append((review,fingerprint))
        proposals=[]; disputes=[]
        for (rid,fid), reviews in sorted(accepted.items()):
            # Any authenticated rejection blocks acceptance, including later revocation.
            verdicts={r["verdict"] for r,_ in reviews}
            if "REJECT_PROPOSAL" in verdicts:
                disputes.append(dict(report_id=rid,finding_id=fid,status="REJECTED_OR_DISPUTED"))
                continue
            report=reports[rid];finding=next(f for f in report["findings"] if f["finding_id"]==fid)
            proposals.append(dict(report_id=rid,finding_id=fid,instrument=report["instrument"],
                                  contract=report["contract"],category=PROPOSALS[finding["status"]],
                                  status="REVIEWER_ATTESTED_PROPOSAL_ONLY",reviewers=sorted({r["reviewer"] for r,_ in reviews}),
                                  reviewer_key_fingerprints=sorted({fp for _,fp in reviews}),
                                  review_ids=sorted({digest(r) for r,_ in reviews}),
                                  requiresFounderApproval=True,autoApply=False))
        # Export metadata only: no trust pins, secrets, raw prices/bars or other files.
        summary=[dict(report_id=r["report_id"],instrument=r["instrument"],contract=r["contract"],start=r["start"],
                      end=r["end"],source_class=r["source_class"],synthetic=r["synthetic"],counts=r["counts"],
                      market_minutes_complete=r["market_minutes_complete"],journal_complete_as_attested=r["journal_complete_as_attested"],
                      finding_count=len(r["findings"]),proposal_eligible=sum(f["proposal_eligible"] for f in r["findings"]))
                 for r in reports.values()]
        return dict(schema="mnq.phase15.memory-export.v1",chain_events=len(events),
                    chain_tip=events[-1]["event_hash"] if events else ZERO,
                    report_count=len(reports),report_summaries=summary,proposals=proposals,
                    rejected_or_disputed=disputes,untrusted_reviews=untrusted,
                    integrity="LOCAL_CHAIN_VERIFIED_AT_EXPORT_NOT_EXTERNALLY_ANCHORED", **LIMITS)


def load_json(path):
    with open(path,"rb") as f:
        raw=f.read(20_000_001)
    require(len(raw)<=20_000_000,"input file exceeds 20 MB")
    def bad_constant(value): raise EvidenceError("nonfinite JSON constant: "+value)
    def unique(pairs):
        out={}
        for k,v in pairs:
            require(k not in out,"duplicate JSON key")
            out[k]=v
        return out
    return json.loads(raw,parse_constant=bad_constant,object_pairs_hook=unique)


def write_json(path,value):
    # Exclusive creation: never silently overwrite audit evidence.
    with open(path,"x",encoding="utf-8") as f:
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write("\n")


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    h=sub.add_parser("hash-packet");h.add_argument("packet")
    c=sub.add_parser("cursor");c.add_argument("bundle");c.add_argument("--at",required=True);c.add_argument("--out",required=True)
    a=sub.add_parser("record-replay");a.add_argument("bundle");a.add_argument("packet");a.add_argument("--db",required=True);a.add_argument("--out",required=True)
    r=sub.add_parser("record-review");r.add_argument("review");r.add_argument("--db",required=True);r.add_argument("--pins",required=True)
    x=sub.add_parser("export-memory");x.add_argument("--db",required=True);x.add_argument("--pins");x.add_argument("--out",required=True)
    args=p.parse_args(argv)
    try:
        if args.cmd=="hash-packet": print(digest(load_json(args.packet)));return 0
        if args.cmd=="cursor": write_json(args.out,state_at(load_json(args.bundle),args.at));return 0
        if args.cmd in ("record-review","export-memory"):
            require(Path(args.db).is_file(),"existing Phase XV memory file required")
        with MemoryStore(args.db) as store:
            if args.cmd=="record-replay":
                require(not Path(args.out).exists(),"output exists; choose a new file")
                report,inserted=store.record_replay(load_json(args.bundle),load_json(args.packet))
                write_json(args.out,report)
                print("REPLAY_RECORDED" if inserted else "REPLAY_ALREADY_RECORDED",report["report_id"])
            elif args.cmd=="record-review":
                inserted=store.record_review(load_json(args.review),load_json(args.pins))
                print("REVIEW_RECORDED" if inserted else "REVIEW_ALREADY_RECORDED")
            else:
                write_json(args.out,store.export(load_json(args.pins) if args.pins else None))
        return 0
    except (EvidenceError, OSError, sqlite3.Error, ValueError) as exc:
        p.exit(2,"Phase XV refused: "+str(exc)+"\n")


if __name__=="__main__":
    raise SystemExit(main())
