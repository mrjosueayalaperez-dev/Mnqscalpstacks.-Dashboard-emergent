"""Signed per-agent reports for M&Q AI CONNECT (founder order Dec 17, 2026).

Each dashboard agent A1-A9 reports under its own Connect role key so an
independent reviewer can attribute who reported what:

  A1 director · A2 market-data · A3 dom · A4 footprint-delta ·
  A5 volume-candle · A6 market-structure · A7 cross-market ·
  A8 validator · A9 sentinel

Signing format is byte-identical to Connect's mqconnect.reports:
  MQCONNECT-REPORT-V1\\n<role>\\n<canonical JSON of report>
signed with Ed25519; the envelope is {role, report, signature (b64),
fingerprint}. Connect's verify_report accepts these envelopes against
its pinned issued_keys.json; verify_signed_report below does the same
against the public keys pinned in agent_report_keys.json (public keys
and SHA-256 fingerprints only — never private material).

Private seeds NEVER enter this repo or chat. A seed is read only from
the runtime environment, by the founder's hand:
  * env MQCONNECT_SEED_<ROLE> (base64 or hex of the 32-byte seed), or
  * file <MQCONNECT_KEYS_DIR>/<role>.ed25519.seed (default
    ~/.mqconnect-keys, the founder's local key store).
When no seed is present the report is returned UNSIGNED with the
reason stated in EN/ES — an unsigned report is never dressed as
signed, and a seed whose public key does not match the pinned
fingerprint is refused (fail closed).

Paper/watch only: every report carries paper_only=True and
trade_permission=False. Signing attests authorship of the status
report; it grants no trading authority to anyone.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

ROLE_BY_AGENT = {
    "A1": "director",
    "A2": "market-data",
    "A3": "dom",
    "A4": "footprint-delta",
    "A5": "volume-candle",
    "A6": "market-structure",
    "A7": "cross-market",
    "A8": "validator",
    "A9": "sentinel",
}

_KEYS_FILE = Path(__file__).with_name("agent_report_keys.json")


def pinned_keys() -> Dict[str, Dict[str, str]]:
    """Public keys + fingerprints pinned from Connect issued_keys.json."""
    try:
        return json.loads(_KEYS_FILE.read_text())
    except Exception:
        return {}


def canonical_bytes(role: str, report: Dict[str, Any]) -> bytes:
    """Byte-identical to mqconnect.reports._canonical."""
    return (b"MQCONNECT-REPORT-V1\n" + role.encode() + b"\n" +
            json.dumps(report, sort_keys=True,
                       separators=(",", ":")).encode())


def _seed_from_env(role: str) -> Optional[bytes]:
    raw = os.environ.get(
        "MQCONNECT_SEED_" + role.upper().replace("-", "_"), "").strip()
    if not raw:
        return None
    for decoder in (lambda s: base64.b64decode(s, validate=True),
                    lambda s: bytes.fromhex(s)):
        try:
            seed = decoder(raw)
        except Exception:
            continue
        if len(seed) == 32:
            return seed
    return None


def _seed_from_file(role: str) -> Optional[bytes]:
    keys_dir = Path(os.environ.get("MQCONNECT_KEYS_DIR",
                                   str(Path.home() / ".mqconnect-keys")))
    path = keys_dir / f"{role}.ed25519.seed"
    try:
        seed = path.read_bytes()
    except Exception:
        return None
    return seed if len(seed) == 32 else None


def _load_seed(role: str) -> Optional[bytes]:
    return _seed_from_env(role) or _seed_from_file(role)


def _private_key(seed: bytes):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey)
    return Ed25519PrivateKey.from_private_bytes(seed)


def _public_bytes(private_key) -> bytes:
    from cryptography.hazmat.primitives import serialization
    return private_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)


# Connect review-packet intake verdicts (mqconnect.review_packet
# ALLOWED_VERDICTS). A clean supporting OK is still only conditional:
# delayed/estimated paper context is never an unconditional PASS, and
# a signed report is not a LIVE_CONNECTED registration.
_VERDICT_BY_STATUS = {
    "OK": "CONDITIONAL_PASS",
    "OK_DELAYED": "CONDITIONAL_PASS",
    "WIRED_ELSEWHERE": "CONDITIONAL_PASS",
    "ATTENTION": "CONDITIONAL_PASS",
    "DISCREPANCY": "CONDITIONAL_PASS",
    "ESTIMATED": "FORMAT_ONLY",
    "UNVERIFIABLE": "UNVERIFIABLE",
    "NOT_BUILT": "NOT_BUILT",
}


def build_report(agent_entry: Dict[str, Any], generated_at: str) -> Dict[str, Any]:
    """The signed payload: one agent's status, honestly labeled.

    Carries the Connect review-packet intake schema
    {agent_id, verdict, summary, evidence[], gaps[]} so a signed
    dashboard report intakes directly (scripts/review_packet.py);
    verdict is derived from the live status, never upgraded.
    """
    agent_id = agent_entry.get("agent_id")
    status = agent_entry.get("status")
    note = str(agent_entry.get("note") or "").strip()
    evidence = [
        f"status={status} record_count={agent_entry.get('record_count')} "
        f"classifications={agent_entry.get('classifications') or {}} "
        f"at {generated_at} (mnq-dashboard /api/agent-context)"]
    if note:
        evidence.append(note)
    gaps = ["Paper/watch only, supporting only, trade_permission=False; "
            "a signed report proves authorship, not a Connect "
            "LIVE_CONNECTED registration (0 live)."]
    if status not in ("OK", "OK_DELAYED"):
        gaps.append(f"Status {status} is not a clean OK this cycle; "
                    "see classifications/evidence.")
    if agent_entry.get("thresholds_status"):
        gaps.append("Thresholds status: "
                    f"{agent_entry['thresholds_status']} — founder "
                    "ratification still owed.")
    if agent_id == "A3":
        gaps.append("ESTIMATED tape only: not true depth, no order "
                    "book / Level 2 feed connected.")
    if agent_id == "A7":
        gaps.append("No NQ second-leg feed connected; divergence "
                    "UNVERIFIABLE until both legs share timestamps.")
    return {
        "agent_id": agent_id,
        "role": ROLE_BY_AGENT.get(agent_id),
        "status": status,
        # An OK wrapper whose only records are UNVERIFIABLE (A7 with
        # no NQ leg) is UNVERIFIABLE, not a conditional pass.
        "verdict": ("UNVERIFIABLE"
                    if set(agent_entry.get("classifications") or {})
                    == {"UNVERIFIABLE"}
                    else _VERDICT_BY_STATUS.get(status, "UNVERIFIABLE")),
        "summary": (f"{agent_id} status {status} this cycle. "
                    f"{note}").strip(),
        "evidence": evidence,
        "gaps": gaps,
        "record_count": agent_entry.get("record_count"),
        "classifications": agent_entry.get("classifications") or {},
        "generated_at": generated_at,
        "paper_only": True,
        "supporting_only": True,
        "trade_permission": False,
        "source": "mnq-dashboard /api/agent-context",
    }


def sign_agent_report(agent_entry: Dict[str, Any],
                      generated_at: str) -> Dict[str, Any]:
    """Sign one agent's report under its role key, or say why not."""
    agent_id = agent_entry.get("agent_id")
    role = ROLE_BY_AGENT.get(agent_id)
    report = build_report(agent_entry, generated_at)
    pinned = pinned_keys().get(role or "", {})
    envelope: Dict[str, Any] = {
        "agent_id": agent_id,
        "role": role,
        "report": report,
        "fingerprint": pinned.get("fingerprint"),
        "signed": False,
        "signature": None,
        "trade_permission": False,
    }
    if role is None or not pinned.get("public_key"):
        envelope["unsigned_reason"] = {
            "en": "No pinned Connect public key for this agent role.",
            "es": "No hay clave pública de Connect fijada para este rol."}
        return envelope
    seed = _load_seed(role)
    if seed is None:
        envelope["unsigned_reason"] = {
            "en": ("No private seed in this runtime (set "
                   f"MQCONNECT_SEED_{role.upper().replace('-', '_')} or "
                   "MQCONNECT_KEYS_DIR by founder hand); report is "
                   "UNSIGNED, not fabricated."),
            "es": ("No hay semilla privada en este entorno (configure "
                   f"MQCONNECT_SEED_{role.upper().replace('-', '_')} o "
                   "MQCONNECT_KEYS_DIR manualmente); el informe va SIN "
                   "FIRMAR, no fabricado.")}
        return envelope
    try:
        private_key = _private_key(seed)
        public = _public_bytes(private_key)
    except Exception:
        envelope["unsigned_reason"] = {
            "en": "Seed present but unusable; report UNSIGNED.",
            "es": "Semilla presente pero inutilizable; informe SIN FIRMAR."}
        return envelope
    if hashlib.sha256(public).hexdigest() != pinned.get("fingerprint"):
        envelope["unsigned_reason"] = {
            "en": ("Seed does not match the pinned public fingerprint; "
                   "refusing to sign (fail closed)."),
            "es": ("La semilla no coincide con la huella pública fijada; "
                   "se rechaza firmar (falla cerrada).")}
        return envelope
    signature = private_key.sign(canonical_bytes(role, report))
    envelope["signed"] = True
    envelope["signature"] = base64.b64encode(signature).decode()
    return envelope


def sign_agent_reports(context: Dict[str, Any]) -> Dict[str, Any]:
    """Signed (or honestly unsigned) report envelope per agent A1-A9."""
    generated_at = str(context.get("generated_at") or "")
    reports = [sign_agent_report(entry, generated_at)
               for entry in context.get("agents", [])]
    return {
        "status": "OK",
        "generated_at": generated_at,
        "paper_only": True,
        "trade_permission": False,
        "signed_count": sum(1 for r in reports if r["signed"]),
        "unsigned_count": sum(1 for r in reports if not r["signed"]),
        "reports": reports,
        "note": ("Each report is signed by its own Connect role key "
                 "when the founder has placed that seed in this "
                 "runtime; otherwise it is labeled UNSIGNED with the "
                 "reason. Verify against Connect issued_keys.json."),
        "note_es": ("Cada informe se firma con la clave Connect de su "
                    "rol cuando el fundador ha colocado esa semilla en "
                    "este entorno; si no, se etiqueta SIN FIRMAR con "
                    "el motivo. Verifique contra issued_keys.json de "
                    "Connect."),
    }


def verify_signed_report(envelope: Dict[str, Any]) -> bool:
    """Fail-closed verification against the pinned public keys.

    Mirrors mqconnect.reports.verify_report: unknown role, unpinned
    fingerprint, tampered report or bad signature all return False.
    """
    try:
        if not envelope.get("signed") or not envelope.get("signature"):
            return False
        role = envelope["role"]
        pinned = pinned_keys()[role]
        public = base64.b64decode(pinned["public_key"])
        if hashlib.sha256(public).hexdigest() != pinned["fingerprint"]:
            return False
        if envelope.get("fingerprint") != pinned["fingerprint"]:
            return False
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PublicKey)
        Ed25519PublicKey.from_public_bytes(public).verify(
            base64.b64decode(envelope["signature"]),
            canonical_bytes(role, envelope["report"]))
        return True
    except Exception:
        return False
