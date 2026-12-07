"""Strategy spec-as-data: loader + structural validator.

A strategy spec is a versioned JSON document expressing a strategy's
rules as DATA — every rule carries a stable rule ID and a ``kind`` (the
mechanism the rule needs), and every number the rules use (risk cap,
zone width, session times, fee estimates) lives in the document, never
as a constant in recognition logic. The same loader therefore carries
materially different strategies (see the two specs shipped in
``specs/``) with zero code changes.

Validation is STRUCTURAL and kind-agnostic: required top-level fields,
per-rule required fields, unique rule IDs, sane instrument/session
shapes. It deliberately does NOT whitelist rule kinds — a new strategy
may name mechanisms this build does not implement. Implementability is
checked separately, by the recognition engine at construction time,
and only for a spec whose status marks it active.

Fail-closed discipline: any structural defect raises :class:`SpecError`;
there is no partial or defaulted spec.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Union

SPECS_DIR = Path(__file__).resolve().parent / "specs"

#: Spec filename (in SPECS_DIR) for the governing Strategy B spec.
STRATEGY_B_SPEC_FILE = "strategy_b_mqu_sb_001_v1_0.json"
#: Spec filename for the source-faithful PLACEHOLDER variant (not active,
#: not founder-approved — format proof only).
SOURCE_FAITHFUL_PLACEHOLDER_FILE = "strategy_b_source_faithful_placeholder_v0_1.json"

#: Statuses under which a spec may be handed to the recognition engine.
#: Anything else (notably PLACEHOLDER_NOT_ACTIVE) loads and validates,
#: but the engine refuses to run it.
ACTIVE_STATUSES = ("FOUNDER_APPROVED",)


class SpecError(Exception):
    """A spec is structurally invalid, or not runnable. Fail closed."""


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise SpecError(msg)


def _is_number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def validate_spec(raw: Any) -> Dict[str, Any]:
    """Validate a parsed spec document structurally. Returns it unchanged
    on success; raises SpecError on the first defect found."""
    _require(isinstance(raw, dict), "spec must be a JSON object")
    for key in ("spec_id", "version", "name", "status", "instrument",
                "session", "risk", "rules"):
        _require(key in raw, f"spec missing required field: {key}")
    for key in ("spec_id", "version", "name", "status"):
        _require(isinstance(raw[key], str) and raw[key].strip(),
                 f"spec field {key} must be a non-empty string")

    inst = raw["instrument"]
    _require(isinstance(inst, dict), "instrument must be an object")
    for key in ("symbol", "tick_size", "dollars_per_point", "qty"):
        _require(key in inst, f"instrument missing required field: {key}")
    _require(_is_number(inst["tick_size"]) and inst["tick_size"] > 0,
             "instrument.tick_size must be a positive number")
    _require(_is_number(inst["dollars_per_point"]) and inst["dollars_per_point"] > 0,
             "instrument.dollars_per_point must be a positive number")
    _require(_is_number(inst["qty"]) and inst["qty"] > 0,
             "instrument.qty must be a positive number")
    if "tick_value_dollars" in inst and inst["tick_value_dollars"] is not None:
        expect = round(inst["tick_size"] * inst["dollars_per_point"], 6)
        _require(abs(float(inst["tick_value_dollars"]) - expect) < 1e-6,
                 "instrument.tick_value_dollars inconsistent with "
                 "tick_size * dollars_per_point")

    sess = raw["session"]
    _require(isinstance(sess, dict), "session must be an object")
    _require(isinstance(sess.get("timezone"), str) and sess["timezone"].strip(),
             "session.timezone must be a non-empty string")
    for key in ("open", "range_complete", "last_entry", "time_exit"):
        v = sess.get(key)
        _require(v is None or (isinstance(v, str) and len(v) == 5 and v[2] == ":"),
                 f"session.{key} must be 'HH:MM' or null")
    _require(sess.get("open") is not None, "session.open is required")

    risk = raw["risk"]
    _require(isinstance(risk, dict), "risk must be an object")
    for key in ("max_planned_risk_dollars", "est_fees_round_trip_dollars",
                "est_slippage_dollars"):
        v = risk.get(key)
        _require(v is None or (_is_number(v) and v >= 0),
                 f"risk.{key} must be a non-negative number or null")

    rules = raw["rules"]
    _require(isinstance(rules, list) and rules,
             "rules must be a non-empty list")
    seen_ids = set()
    for i, rule in enumerate(rules):
        _require(isinstance(rule, dict), f"rules[{i}] must be an object")
        for key in ("id", "kind", "name", "parameters"):
            _require(key in rule, f"rules[{i}] missing required field: {key}")
        _require(isinstance(rule["id"], str) and rule["id"].strip(),
                 f"rules[{i}].id must be a non-empty string")
        _require(rule["id"] not in seen_ids,
                 f"duplicate rule id: {rule['id']}")
        seen_ids.add(rule["id"])
        _require(isinstance(rule["kind"], str) and rule["kind"].strip(),
                 f"rule {rule['id']}: kind must be a non-empty string")
        _require(isinstance(rule["parameters"], dict),
                 f"rule {rule['id']}: parameters must be an object")
    return raw


def load_spec(source: Union[str, Path, Dict[str, Any]]) -> Dict[str, Any]:
    """Load and validate a spec from a dict, a path, or a bare filename
    resolved against the shipped ``specs/`` directory. Fail closed."""
    if isinstance(source, dict):
        return validate_spec(source)
    path = Path(source)
    if not path.exists():
        candidate = SPECS_DIR / str(source)
        if candidate.exists():
            path = candidate
        else:
            raise SpecError(f"spec file not found: {source}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SpecError(f"spec file unreadable or not JSON: {path}: {exc}") from exc
    return validate_spec(raw)


def rule_by_kind(spec: Dict[str, Any], kind: str) -> Dict[str, Any]:
    """The rule of the given mechanism kind. Raises SpecError if absent —
    an active spec the engine cannot fully implement must not run."""
    for rule in spec["rules"]:
        if rule["kind"] == kind:
            return rule
    raise SpecError(
        f"spec {spec.get('spec_id')} v{spec.get('version')} has no rule "
        f"of kind {kind!r}")


def rule_id(spec: Dict[str, Any], kind: str) -> str:
    return rule_by_kind(spec, kind)["id"]


def rules_in_order(spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    return sorted(spec["rules"], key=lambda r: r.get("order", 0))
