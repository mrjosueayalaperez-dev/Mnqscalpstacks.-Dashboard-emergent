"""MNQ Intelligence Agent A8 — Independent Validation Intelligence.

A pure, read-only, INDEPENDENT checker. ``validate_records`` consumes
two plain-dict inputs:

- ``bars`` — the raw source bars behind the claims (the feed data the
  other agents consumed). Bar dicts follow the shared bar block
  (interface contract §1.5): ``{ts, open, high, low, close[, volume]}``
  with ``ts`` an ISO-8601 instant, or the feed shape ``{time, ...}``
  with ``time`` as epoch seconds; an optional ``timeframe`` (default
  ``"1m"``) and ``session_date`` may ride along. A8 is, besides A2,
  the only agent with raw-source access — precisely so its checks are
  independent (eight-agent spec §A4, A8).
- ``records`` — agent evidence records in the shared A3 envelope
  (contract §1.1).

and returns A3-envelope verdict records of its own — one per check
per claim, plus one standing cycle record carrying A8's coverage
(claims checked / claims made), so its silence is never mistaken for
a pass (spec §A4, A8).

Independence rule (spec §A4 A8; §A5 requirement 1): this module
imports NOTHING from the agents it validates. The one shared piece of
mathematics, ESTIMATOR_CLOSE_POSITION_V1, is re-implemented below
from the interface contract's §3.5 text — not imported from the
frontend, the ladder builder, or any other agent's code. A8 never
copies another agent's conclusion as its finding: every CONFIRMED
cites what was re-derived, every DISCREPANCY cites the original
value, the re-derived value, and the difference in numbers, and
UNVERIFIABLE is a first-class verdict with its reason stated.

Verdict vocabulary: the governing spec (§A4, A8) names the verdicts
CONFIRMED | DISCREPANCY | UNVERIFIABLE; the build task's wording
used AGREE | DISAGREE | UNVERIFIABLE. Each verdict record carries
both — ``classification`` in the spec vocabulary (canonical) and
``verdict_alias`` in the task wording (see ``config.py``).

Structural safety: this package performs no I/O, mutates no input,
and imports only the Python standard library and itself. There is no
path from here to a bridge write, an order, a flag, or an approval.

Checks performed per claim record:
  1. envelope_completeness — required §1.1 fields present and legal;
     a record missing data_label / evidence_refs / uncertainty is
     malformed per spec §A3.
  2. provenance — the §1.2/§5 provenance block exists; a record
     claiming split values names its estimator, and the only
     permitted name is ESTIMATOR_CLOSE_POSITION_V1 (§3.5 rule 1).
  3. estimator_rederivation — buy/sell/delta re-derived from the
     SOURCE bar (never from the record's own numbers) and compared.
  4. confidence_caps — §5.3 caps by derivation: bar-derived 0.70,
     ladder-derived 0.60, unmeasurable source 0.50.
  5. label_honesty — ladder-derived data carries "tape ladder —
     estimated" and DELAYED-ESTIMATE (§5.4); a dashboard/Yahoo source
     is never labeled LIVE-CME (§5.1).
  6. timestamp_session — the ET/UTC pair denotes one instant on the
     ET clock (§2.1); session membership by bar start [09:30, 16:00)
     (§2.4); a classification is never stamped before its bar closed
     (§2.3).
  7. source_freshness — stale-as-fresh: the newest supplied source
     bar's close may not lag the record's decision instant beyond
     the source's known-delay tolerance unless the record itself
     discloses staleness (spec §A4 A2 rule; A8 planted-error class).
"""

from __future__ import annotations

import copy
from datetime import datetime, time as dt_time, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from . import config as cfg

ET = ZoneInfo("America/New_York")

_SEVERITY = {"CONFIRMED": 0, "UNVERIFIABLE": 1, "DISCREPANCY": 2}

_CHECKS = ("envelope_completeness", "provenance",
           "estimator_rederivation", "confidence_caps", "label_honesty",
           "timestamp_session", "source_freshness")


# ---------------------------------------------------------------------------
# ESTIMATOR_CLOSE_POSITION_V1 — re-implemented from contract §3.5.
# This is A8's OWN implementation of the contract text. It is not
# imported from OrderFlowChart.js, domLadder.js, or any agent code:
# independence is the entire point (spec §A4, A8).
#
#   range = high − low
#   if range ≤ 0:  buy_fraction = 1 if close ≥ open else 0
#   else:          buy_fraction = (close − low) / range
#   buy_volume  = volume × buy_fraction
#   sell_volume = volume − buy_volume
#   delta       = buy_volume − sell_volume
# ---------------------------------------------------------------------------

def _close_position_split(bar: Dict[str, Any]) -> Optional[Dict[str, float]]:
    """Re-derive the buy/sell/delta split for one source bar.
    Returns None when the bar carries no volume — the recognition
    family's bars carry none (contract §3.4 / OI-2), and a split
    cannot be re-derived from a volume that does not exist."""
    volume = bar.get("volume")
    if not isinstance(volume, (int, float)) or isinstance(volume, bool):
        return None
    try:
        o = float(bar["open"]); h = float(bar["high"])
        lo = float(bar["low"]); c = float(bar["close"])
    except (KeyError, TypeError, ValueError):
        return None
    volume = float(volume)
    rng = h - lo
    if rng <= 0:
        buy_fraction = 1.0 if c >= o else 0.0
    else:
        buy_fraction = (c - lo) / rng
    buy_volume = volume * buy_fraction
    sell_volume = volume - buy_volume
    return {"buy_volume": buy_volume, "sell_volume": sell_volume,
            "delta": buy_volume - sell_volume, "volume": volume}


# ---------------------------------------------------------------------------
# Time and identity helpers
# ---------------------------------------------------------------------------

def _parse_aware(value: Any) -> Optional[datetime]:
    """Parse an ISO-8601 instant that carries an offset. Naive or
    unparseable values return None: a time that cannot be placed on
    the ET clock is not silently assumed (contract §2.1)."""
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if dt.tzinfo is None:
        return None
    return dt


def _parse_et(value: Any) -> Optional[datetime]:
    """Parse an ET-stamped instant; a naive value is read as ET wall
    time (the contract's records are ET-stamped by convention, §2.3's
    decision_ts_et)."""
    dt = _parse_aware(value)
    if dt is not None:
        return dt.astimezone(ET)
    if isinstance(value, str):
        try:
            naive = datetime.fromisoformat(value.replace("Z", ""))
        except ValueError:
            return None
        return naive.replace(tzinfo=ET)
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=ET)
    return None


def _bar_start_et(bar: Dict[str, Any]) -> Optional[datetime]:
    """A bar is named by its START (contract §2.2). Feed bars carry
    ``time`` as epoch seconds; engine bars carry ``ts`` as ISO."""
    if "ts" in bar:
        dt = _parse_aware(bar["ts"])
        if dt is not None:
            return dt.astimezone(ET)
        return _parse_et(bar["ts"])
    if "time" in bar:
        try:
            return datetime.fromtimestamp(float(bar["time"]), ET)
        except (TypeError, ValueError, OSError):
            return None
    return None


def _bar_key(bar: Dict[str, Any]) -> Optional[Tuple[str, str, str]]:
    """Bar identity: (session_date, bar_start_et, timeframe) —
    contract §6.1: same bar, same identity, no local variants."""
    start = _bar_start_et(bar)
    if start is None:
        return None
    session_date = bar.get("session_date") or start.date().isoformat()
    timeframe = bar.get("timeframe") or "1m"
    return (str(session_date), start.isoformat(), str(timeframe))


def _index_bars(bars: List[Dict[str, Any]]
                ) -> Tuple[Dict[Tuple[str, str, str], Dict[str, Any]],
                           Optional[datetime]]:
    """Index source bars by identity; also return the newest bar
    CLOSE instant across all supplied bars (for the freshness
    check). The input contract: ``bars`` is the raw source data
    behind the claims under validation (spec §A4, A8 inputs)."""
    index: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    newest_close: Optional[datetime] = None
    for bar in bars or []:
        if not isinstance(bar, dict):
            continue
        key = _bar_key(bar)
        if key is None:
            continue
        index.setdefault(key, bar)
        start = _bar_start_et(bar)
        minutes = cfg.TIMEFRAME_MINUTES.get(key[2])
        if start is not None and minutes:
            close = start + timedelta(minutes=minutes)
            if newest_close is None or close > newest_close:
                newest_close = close
    return index, newest_close


def _record_ref(record: Dict[str, Any], index: int) -> str:
    """The checked record's identity, per contract §6.4: content
    identity, never a per-run uuid where a content key exists."""
    for key in ("event_id", "record_id"):
        if record.get(key):
            return f"{record.get('agent_id', '?')} record {record[key]}"
    obs = record.get("observation") if isinstance(
        record.get("observation"), dict) else {}
    parts = [str(record.get("agent_id", "?")),
             str(obs.get("session_date") or record.get("session_date")
                 or "?"),
             str(obs.get("bar_start_et") or record.get("bar_start_et")
                 or "?"),
             str(record.get("timeframe") or "?"),
             str(record.get("classification") or "?")]
    if parts[2] != "?" or parts[4] != "?":
        return "record (" + ", ".join(parts) + ")"
    return f"record[{index}]"


def _provenance(record: Dict[str, Any]) -> Dict[str, Any]:
    """The record's §1.2 provenance block, merged from the
    ``provenance`` dict and the top-level provenance keys the
    contract also permits (§5.2 names them as record fields)."""
    prov: Dict[str, Any] = {}
    raw = record.get("provenance")
    if isinstance(raw, dict):
        prov.update(raw)
    for key in ("source_feed", "estimator", "engine_version", "spec_id",
                "spec_version", "threshold_table_version",
                "session_basis", "source_kind"):
        if key in record and key not in prov:
            prov[key] = record[key]
    return prov


def _observation(record: Dict[str, Any]) -> Dict[str, Any]:
    obs = record.get("observation")
    return obs if isinstance(obs, dict) else {}


def _numeric(value: Any) -> Optional[float]:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _split_claims(record: Dict[str, Any]) -> Dict[str, float]:
    """The split values a record claims, in numbers. Accepts both the
    contract spelling (buy_volume / sell_volume) and the frontend
    spelling (buy / sell) the as-built footprint computation uses
    (contract §1.4)."""
    obs = _observation(record)
    claims: Dict[str, float] = {}
    for canonical, keys in (("buy_volume", ("buy_volume", "buy")),
                            ("sell_volume", ("sell_volume", "sell")),
                            ("delta", ("delta",)),
                            ("volume", ("volume",))):
        for key in keys:
            value = _numeric(obs.get(key))
            if value is not None:
                claims[canonical] = value
                break
    return claims


def _record_bar_key(record: Dict[str, Any]
                    ) -> Optional[Tuple[str, str, str]]:
    """The identity of the bar a record rests on, from its own
    fields: observation.bar_start_et, a top-level bar_start_et, or an
    embedded bar block's ts (contract §1.5)."""
    obs = _observation(record)
    start_raw = obs.get("bar_start_et") or record.get("bar_start_et")
    if start_raw is None and isinstance(obs.get("bar"), dict):
        start_raw = obs["bar"].get("ts")
    start = _parse_et(start_raw) if start_raw is not None else None
    if start is None:
        return None
    session_date = obs.get("session_date") or record.get("session_date") \
        or start.date().isoformat()
    timeframe = record.get("timeframe") or "1m"
    return (str(session_date), start.isoformat(), str(timeframe))


def _is_ladder_derived(record: Dict[str, Any]) -> bool:
    """Whether a record consumes DOM tape-ladder data (contract
    §5.4): authored by A3, self-labeled in uncertainty, or its
    provenance/observation names the ladder as its source."""
    agent = str(record.get("agent_id") or "")
    if agent.startswith("A3"):
        return True
    if "tape ladder" in str(record.get("uncertainty") or "").lower():
        return True
    prov = _provenance(record)
    obs = _observation(record)
    for value in (prov.get("source_kind"), prov.get("source_feed"),
                  obs.get("derived_from"), obs.get("source_kind")):
        if isinstance(value, str) and "ladder" in value.lower():
            return True
    return False


def _applicable_cap(record: Dict[str, Any]
                    ) -> Optional[Tuple[float, str]]:
    """The tightest §5.3 confidence cap that applies to a record,
    with the basis. None when no cap governs the record."""
    caps: List[Tuple[float, str]] = []
    if _is_ladder_derived(record):
        caps.append((cfg.CAP_LADDER_DERIVED,
                     "ladder-derived (contract §5.4)"))
    agent = str(record.get("agent_id") or "")
    if agent.startswith("A4"):
        caps.append((cfg.CAP_BAR_DERIVED,
                     "A4 bar-derived estimates (spec §A4)"))
    if _provenance(record).get("estimator") == cfg.ESTIMATOR_NAME:
        caps.append((cfg.CAP_BAR_DERIVED,
                     "bar-derived split under ESTIMATOR_CLOSE_POSITION_V1 "
                     "(contract §5.3)"))
    if "unmeasurable" in str(record.get("uncertainty") or "").lower():
        caps.append((cfg.CAP_UNMEASURABLE_SOURCE,
                     "classification resting on an unmeasurable source "
                     "(spec §A2 rule)"))
    if not caps:
        return None
    return min(caps, key=lambda item: item[0])


# ---------------------------------------------------------------------------
# Verdict record construction (A3 envelope, spec §A3 + A8 fields)
# ---------------------------------------------------------------------------

def _verdict(*, now: datetime, claim: Dict[str, Any], ref: str,
             check: str, verdict: str, observation: str,
             evidence_refs: List[str],
             claimed_value: Any = None, rederived_value: Any = None,
             uncertainty: str = "") -> Dict[str, Any]:
    """One A8 verdict record. ``claimed_value`` and
    ``rederived_value`` are ALWAYS present as keys: a DISCREPANCY
    cites the original value and the re-derived value in numbers
    (spec §A4, A8 evidence requirements); for checks where a value
    does not apply the key is present and honestly None."""
    label = claim.get("data_label")
    if label not in cfg.DATA_LABELS:
        label = "DELAYED-ESTIMATE"
    if verdict == "UNVERIFIABLE":
        confidence, basis = 0.0, ("the check could not be performed; "
                                  "the reason is stated in uncertainty")
    else:
        confidence, basis = 1.0, ("deterministic re-check by this "
                                  "package's own code against the "
                                  "governing documents and the "
                                  "supplied source data")
    return {
        "agent_id": "A8",
        "timestamp_et": now.astimezone(ET).isoformat(),
        "timestamp_utc": now.astimezone(timezone.utc).isoformat(),
        "instrument": claim.get("instrument") or "MNQ",
        "timeframe": claim.get("timeframe") or "session",
        "data_source": "raw source bars supplied for independent "
                       "re-derivation (spec §A4, A8 inputs)",
        "data_label": label,
        "observation": observation,
        "classification": verdict,
        "evidence_refs": list(evidence_refs),
        "confidence": confidence,
        "confidence_basis": basis,
        "uncertainty": uncertainty,
        "disagreements": [ref] if verdict == "DISCREPANCY" else [],
        "status_rung": "BUILT",
        # A8-specific fields:
        "verdict_alias": cfg.VERDICT_ALIASES[verdict],
        "checked_record_ref": ref,
        "checked_agent_id": claim.get("agent_id"),
        "check": check,
        "claimed_value": claimed_value,
        "rederived_value": rederived_value,
    }


# ---------------------------------------------------------------------------
# The checks. Each returns one verdict record, or None when the check
# does not apply to the claim. None is never a silent pass: the cycle
# record's coverage states what was and was not determinable.
# ---------------------------------------------------------------------------

def _check_envelope(record, ref, now):
    problems: List[str] = []
    for field in cfg.REQUIRED_ENVELOPE_FIELDS:
        value = record.get(field)
        if value is None or (isinstance(value, str)
                             and not value.strip()):
            problems.append(f"missing required field: {field}")
    refs = record.get("evidence_refs")
    if refs is not None and (not isinstance(refs, list) or not refs):
        problems.append("evidence_refs is empty or not a list — a "
                        "record with no evidence cannot be re-derived "
                        "(spec §A3)")
    if record.get("data_label") is not None \
            and record.get("data_label") not in cfg.DATA_LABELS:
        problems.append(f"data_label {record.get('data_label')!r} is "
                        "not a legal label (contract §1.1)")
    if record.get("timeframe") is not None \
            and record.get("timeframe") not in cfg.TIMEFRAMES:
        problems.append(f"timeframe {record.get('timeframe')!r} is "
                        "not a legal timeframe (contract §1.1)")
    if record.get("status_rung") is not None \
            and record.get("status_rung") not in cfg.STATUS_RUNGS:
        problems.append(f"status_rung {record.get('status_rung')!r} "
                        "is not on the ladder (contract §1.1)")
    confidence = record.get("confidence")
    if confidence is not None and (_numeric(confidence) is None
                                   or not 0.0 <= float(confidence) <= 1.0):
        problems.append(f"confidence {confidence!r} is not a number "
                        "in [0.00, 1.00]")
    if record.get("observation") is not None \
            and not isinstance(record.get("observation"), dict):
        problems.append("observation is not an object of measured "
                        "values (contract §1.1)")
    if problems:
        return _verdict(
            now=now, claim=record, ref=ref,
            check="envelope_completeness", verdict="DISCREPANCY",
            observation=("malformed envelope against contract §1.1 / "
                         "spec §A3: " + "; ".join(problems)),
            evidence_refs=[ref],
            uncertainty="a malformed record's market claims are not "
                        "reached by the remaining checks' CONFIRMED "
                        "verdicts; the format failure stands on its own")
    return _verdict(
        now=now, claim=record, ref=ref, check="envelope_completeness",
        verdict="CONFIRMED",
        observation=("envelope complete: all required §1.1 fields "
                     "present, data_label / timeframe / status_rung "
                     "legal, confidence a number in [0.00, 1.00]"),
        evidence_refs=[ref])


def _check_provenance(record, ref, now):
    prov = _provenance(record)
    splits = _split_claims(record)
    split_values = {k: v for k, v in splits.items() if k != "volume"}
    if split_values:
        estimator = prov.get("estimator")
        if estimator is None:
            return _verdict(
                now=now, claim=record, ref=ref, check="provenance",
                verdict="UNVERIFIABLE",
                observation=("record claims split values "
                             f"{split_values} but its provenance names "
                             "no estimator; which method produced the "
                             "split cannot be established (contract "
                             "§3.5, §5.2)"),
                evidence_refs=[ref], claimed_value=split_values,
                uncertainty="estimator unnamed in provenance")
        if estimator != cfg.ESTIMATOR_NAME:
            return _verdict(
                now=now, claim=record, ref=ref, check="provenance",
                verdict="DISCREPANCY",
                observation=(f"provenance names estimator "
                             f"{estimator!r}; the only permitted "
                             f"bar-derived estimator is "
                             f"{cfg.ESTIMATOR_NAME} (contract §3.5 "
                             "rule 1)"),
                evidence_refs=[ref], claimed_value=estimator,
                rederived_value=cfg.ESTIMATOR_NAME,
                uncertainty="the split was produced by an unnamed-in-"
                            "contract method; its values are separately "
                            "re-derived under V1 by the "
                            "estimator_rederivation check")
        return _verdict(
            now=now, claim=record, ref=ref, check="provenance",
            verdict="CONFIRMED",
            observation=(f"provenance names estimator "
                         f"{cfg.ESTIMATOR_NAME} and source feed "
                         f"{prov.get('source_feed')!r} (contract §5)"),
            evidence_refs=[ref])
    if not prov:
        return _verdict(
            now=now, claim=record, ref=ref, check="provenance",
            verdict="UNVERIFIABLE",
            observation=("record carries no provenance block "
                         "(contract §1.2 / §5): source feed and "
                         "engine/estimator version are unnamed, so "
                         "the claim's origin cannot be established"),
            evidence_refs=[ref],
            uncertainty="no provenance block on the record")
    return _verdict(
        now=now, claim=record, ref=ref, check="provenance",
        verdict="CONFIRMED",
        observation=("provenance block present: "
                     + ", ".join(f"{k}={v!r}" for k, v in
                                 sorted(prov.items()))),
        evidence_refs=[ref])


def _check_estimator(record, ref, bar_index, now):
    splits = _split_claims(record)
    split_values = {k: v for k, v in splits.items() if k != "volume"}
    if not split_values:
        return None
    prov = _provenance(record)
    if prov.get("estimator") is None:
        return _verdict(
            now=now, claim=record, ref=ref,
            check="estimator_rederivation", verdict="UNVERIFIABLE",
            observation=("split values claimed but no estimator is "
                         "named in provenance; there is no stated "
                         "method to re-derive against (contract "
                         "§3.5)"),
            evidence_refs=[ref], claimed_value=split_values,
            uncertainty="estimator unnamed in provenance")
    key = _record_bar_key(record)
    if key is None:
        return _verdict(
            now=now, claim=record, ref=ref,
            check="estimator_rederivation", verdict="UNVERIFIABLE",
            observation=("split values claimed but the bar they rest "
                         "on is not identified (no bar_start_et and "
                         "no embedded bar block); the claim cannot "
                         "be re-derived (contract §5.5)"),
            evidence_refs=[ref], claimed_value=split_values,
            uncertainty="bar identity absent from the record")
    bar = bar_index.get(key)
    if bar is None:
        return _verdict(
            now=now, claim=record, ref=ref,
            check="estimator_rederivation", verdict="UNVERIFIABLE",
            observation=(f"source bar (session {key[0]}, start "
                         f"{key[1]}, {key[2]}) is not among the "
                         "supplied source bars; re-derivation "
                         "impossible from the evidence supplied"),
            evidence_refs=[ref], claimed_value=split_values,
            uncertainty="source bar not supplied")
    derived = _close_position_split(bar)
    if derived is None:
        return _verdict(
            now=now, claim=record, ref=ref,
            check="estimator_rederivation", verdict="UNVERIFIABLE",
            observation=(f"source bar (session {key[0]}, start "
                         f"{key[1]}) carries no volume; a buy/sell "
                         "split cannot be re-derived from a bar "
                         "without volume (contract §3.4)"),
            evidence_refs=[ref, f"bar {key[1]}"],
            claimed_value=split_values,
            uncertainty="source bar carries no volume")
    mismatches: List[str] = []
    for name in ("buy_volume", "sell_volume", "delta"):
        if name in split_values:
            claimed = split_values[name]
            if abs(claimed - derived[name]) > cfg.VALUE_TOLERANCE:
                mismatches.append(
                    f"{name}: claimed {claimed} vs re-derived "
                    f"{derived[name]:.4f} (difference "
                    f"{claimed - derived[name]:+.4f}, tolerance "
                    f"{cfg.VALUE_TOLERANCE})")
    if "buy_volume" in split_values and "sell_volume" in split_values:
        # Conservation (spec §A4, A3 evidence standard): allocated
        # buy + sell must reconcile exactly to the bar's volume. A
        # boundary-allocation error — the Dec 6, 2026 bug class —
        # breaks this even when each side looks plausible alone.
        allocated = split_values["buy_volume"] + split_values["sell_volume"]
        if abs(allocated - derived["volume"]) > cfg.VALUE_TOLERANCE:
            mismatches.append(
                f"conservation: claimed buy + sell = {allocated} "
                f"vs source bar volume {derived['volume']} "
                f"(difference {allocated - derived['volume']:+.4f})")
    if "volume" in splits \
            and abs(splits["volume"] - derived["volume"]) \
            > cfg.VALUE_TOLERANCE:
        mismatches.append(
            f"volume: claimed {splits['volume']} vs source bar "
            f"volume {derived['volume']} (difference "
            f"{splits['volume'] - derived['volume']:+.4f})")
    bar_ref = f"bar {key[1]} ({key[2]}, session {key[0]})"
    if mismatches:
        return _verdict(
            now=now, claim=record, ref=ref,
            check="estimator_rederivation", verdict="DISCREPANCY",
            observation=("split re-derived from the SOURCE bar "
                         "under ESTIMATOR_CLOSE_POSITION_V1 "
                         "(re-implemented in this package from "
                         "contract §3.5) disagrees with the record: "
                         + "; ".join(mismatches)),
            evidence_refs=[ref, bar_ref], claimed_value=split_values,
            rederived_value={k: derived[k] for k in
                             ("buy_volume", "sell_volume", "delta",
                              "volume")},
            uncertainty="re-derivation rests on the supplied source "
                        "bar's OHLCV; if the supplied bars are not "
                        "the bars the agent consumed, this verdict "
                        "indicts the evidence chain, not the agent")
    return _verdict(
        now=now, claim=record, ref=ref,
        check="estimator_rederivation", verdict="CONFIRMED",
        observation=("split re-derived from the SOURCE bar under "
                     "ESTIMATOR_CLOSE_POSITION_V1 (re-implemented "
                     "in this package): buy_volume "
                     f"{derived['buy_volume']:.4f}, sell_volume "
                     f"{derived['sell_volume']:.4f}, delta "
                     f"{derived['delta']:.4f} — matches the record "
                     f"within tolerance {cfg.VALUE_TOLERANCE}"),
        evidence_refs=[ref, bar_ref], claimed_value=split_values,
        rederived_value={k: derived[k] for k in
                         ("buy_volume", "sell_volume", "delta",
                          "volume")})


def _check_confidence_cap(record, ref, now):
    confidence = _numeric(record.get("confidence"))
    if confidence is None:
        return None
    cap_info = _applicable_cap(record)
    if cap_info is None:
        return None
    cap, basis = cap_info
    if confidence > cap + 1e-9:
        return _verdict(
            now=now, claim=record, ref=ref, check="confidence_caps",
            verdict="DISCREPANCY",
            observation=(f"confidence {confidence} exceeds the "
                         f"§5.3 cap of {cap} for {basis} "
                         f"({cfg.CAPS_SOURCE})"),
            evidence_refs=[ref], claimed_value=confidence,
            rederived_value=cap)
    return _verdict(
        now=now, claim=record, ref=ref, check="confidence_caps",
        verdict="CONFIRMED",
        observation=(f"confidence {confidence} is within the §5.3 "
                     f"cap of {cap} for {basis}"),
        evidence_refs=[ref], claimed_value=confidence,
        rederived_value=cap)


def _check_label_honesty(record, ref, now):
    if record.get("data_label") is None:
        return None
    problems: List[str] = []
    if _is_ladder_derived(record):
        if "tape ladder" not in str(
                record.get("uncertainty") or "").lower():
            problems.append(
                "ladder-derived record does not carry the words "
                "'tape ladder — estimated' in its uncertainty field "
                "(contract §5.4) — an estimate presented without its "
                "estimated label")
        if record.get("data_label") != "DELAYED-ESTIMATE":
            problems.append(
                f"ladder-derived record is labeled "
                f"{record.get('data_label')!r}; ladder data is "
                "DELAYED-ESTIMATE on every use (contract §5.4)")
    source = str(record.get("data_source") or "").lower()
    if ("yahoo" in source or "dashboard" in source) \
            and record.get("data_label") == "LIVE-CME":
        problems.append(
            "label upgraded beyond its source: the dashboard feed "
            "(Yahoo NQ=F) is DELAYED-ESTIMATE on every use (spec §A2 "
            "/ contract §5.1); the record claims LIVE-CME")
    if problems:
        return _verdict(
            now=now, claim=record, ref=ref, check="label_honesty",
            verdict="DISCREPANCY",
            observation="; ".join(problems), evidence_refs=[ref],
            claimed_value=record.get("data_label"))
    return _verdict(
        now=now, claim=record, ref=ref, check="label_honesty",
        verdict="CONFIRMED",
        observation=(f"data_label {record.get('data_label')!r} is "
                     "honest for its named source and derivation "
                     "(contract §5.1, §5.4)"),
        evidence_refs=[ref], claimed_value=record.get("data_label"))


def _check_timestamp_session(record, ref, now):
    if "timestamp_et" not in record or "timestamp_utc" not in record:
        return _verdict(
            now=now, claim=record, ref=ref,
            check="timestamp_session", verdict="UNVERIFIABLE",
            observation=("timestamp_et / timestamp_utc absent; the "
                         "pair cannot be checked (the envelope check "
                         "files the malformation)"),
            evidence_refs=[ref],
            uncertainty="timestamps absent from the record")
    problems: List[str] = []
    et_dt = _parse_aware(record.get("timestamp_et"))
    utc_dt = _parse_aware(record.get("timestamp_utc"))
    if et_dt is None or utc_dt is None:
        problems.append(
            "timestamp_et / timestamp_utc is naive or unparseable — "
            "the record's times cannot be placed on the ET clock "
            "(contract §2.1)")
    else:
        delta_seconds = abs((et_dt - utc_dt).total_seconds())
        if delta_seconds > 1:
            problems.append(
                f"timestamp_et and timestamp_utc denote different "
                f"instants ({delta_seconds:.0f}s apart); the §A3 "
                "pair must be one instant in two zones")
        et_wall = et_dt.replace(tzinfo=None)
        if et_dt.astimezone(ET).replace(tzinfo=None) != et_wall:
            problems.append(
                "timestamp_et's offset is not America/New_York — "
                "the field is not stamped on the ET clock "
                "(contract §2.1)")
    key = _record_bar_key(record)
    timeframe = record.get("timeframe")
    if key is not None and timeframe in cfg.TIMEFRAME_MINUTES:
        start = _parse_et(key[1])
        if start is not None:
            t = start.time()
            in_day = (dt_time(*cfg.SESSION_START_ET) <= t
                      < dt_time(*cfg.SESSION_END_ET))
            in_evening = (t >= dt_time(*cfg.EVENING_START_ET)
                          or t < dt_time(*cfg.EVENING_END_ET))
            if not (in_day or in_evening):
                problems.append(
                    f"bar start {t.strftime('%H:%M')} ET is outside "
                    "the sessions [09:30, 16:00) and evening "
                    "[18:00, 04:00) — session membership is by bar "
                    "start (contract §2.4; founder Dec 16, 2026 "
                    "evening ruling)")
            obs = _observation(record)
            decision_raw = obs.get("decision_ts_et") \
                or record.get("decision_ts_et")
            decision = _parse_et(decision_raw) \
                if decision_raw is not None else None
            if decision is not None:
                close_instant = start + timedelta(
                    minutes=cfg.TIMEFRAME_MINUTES[timeframe])
                if decision < close_instant:
                    problems.append(
                        f"decision_ts_et {decision.isoformat()} "
                        f"precedes the bar's close instant "
                        f"{close_instant.isoformat()} — the "
                        "classification was stamped before it was "
                        "knowable (contract §2.3)")
    if problems:
        return _verdict(
            now=now, claim=record, ref=ref,
            check="timestamp_session", verdict="DISCREPANCY",
            observation="; ".join(problems), evidence_refs=[ref])
    return _verdict(
        now=now, claim=record, ref=ref, check="timestamp_session",
        verdict="CONFIRMED",
        observation=("timestamp pair denotes one instant on the ET "
                     "clock; bar identity, where carried, sits "
                     "inside a session ([09:30, 16:00) or evening "
                     "[18:00, 04:00)) by bar "
                     "start, and no decision stamp precedes its "
                     "bar's close (contract §2)"),
        evidence_refs=[ref])


def _check_freshness(record, ref, newest_close, now):
    label = record.get("data_label")
    if label not in cfg.STALE_TOLERANCE_SECONDS or newest_close is None:
        return None
    if "stale" in str(record.get("uncertainty") or "").lower():
        return None  # staleness disclosed by the record itself
    obs = _observation(record)
    decision = None
    for raw in (obs.get("decision_ts_et"), record.get("decision_ts_et"),
                record.get("timestamp_et")):
        if raw is not None:
            decision = _parse_aware(raw) or _parse_et(raw)
            if decision is not None:
                break
    if decision is None:
        return None
    lag = (decision - newest_close).total_seconds()
    tolerance = cfg.STALE_TOLERANCE_SECONDS[label]
    if lag > tolerance:
        return _verdict(
            now=now, claim=record, ref=ref, check="source_freshness",
            verdict="DISCREPANCY",
            observation=(
                f"stale-as-fresh: the newest supplied source bar "
                f"closed at {newest_close.isoformat()}, "
                f"{lag:.0f}s before this record's decision instant "
                f"{decision.isoformat()} — beyond the {tolerance}s "
                f"tolerance for a {label} source — and the record "
                f"does not disclose staleness in its uncertainty "
                f"field ({cfg.STALE_SOURCE})"),
            evidence_refs=[ref], claimed_value=label,
            rederived_value={"newest_source_bar_close":
                             newest_close.isoformat(),
                             "lag_seconds": lag,
                             "tolerance_seconds": tolerance})
    return _verdict(
        now=now, claim=record, ref=ref, check="source_freshness",
        verdict="CONFIRMED",
        observation=(f"newest supplied source bar closed "
                     f"{lag:.0f}s before the record's decision "
                     f"instant — within the {tolerance}s tolerance "
                     f"for a {label} source"),
        evidence_refs=[ref], claimed_value=label,
        rederived_value={"newest_source_bar_close":
                         newest_close.isoformat(),
                         "lag_seconds": lag,
                         "tolerance_seconds": tolerance})


# ---------------------------------------------------------------------------
# The validation cycle
# ---------------------------------------------------------------------------

def validate_records(bars: List[Dict[str, Any]],
                     records: List[Dict[str, Any]], *,
                     now: Optional[datetime] = None) -> Dict[str, Any]:
    """Validate one cycle of agent records against source bars.

    Returns ``{"cycle_status": ..., "coverage": {...},
    "records": [...]}`` — one verdict record per check per claim,
    plus exactly one standing cycle record carrying the coverage
    (spec §A4, A8: A8 reports claims checked / claims made so its
    silence is never mistaken for a pass; a cycle with no claims is
    labeled UNVALIDATED). Inputs are never mutated.
    """
    now = now or datetime.now(timezone.utc)
    bar_index, newest_close = _index_bars(bars or [])
    claims = [r for r in (records or []) if isinstance(r, dict)]

    verdicts: List[Dict[str, Any]] = []
    rollups: List[str] = []
    determinate: List[bool] = []
    for i, claim in enumerate(claims):
        ref = _record_ref(claim, i)
        claim_verdicts = [
            _check_envelope(claim, ref, now),
            _check_provenance(claim, ref, now),
            _check_estimator(claim, ref, bar_index, now),
            _check_confidence_cap(claim, ref, now),
            _check_label_honesty(claim, ref, now),
            _check_timestamp_session(claim, ref, now),
            _check_freshness(claim, ref, newest_close, now),
        ]
        claim_verdicts = [v for v in claim_verdicts if v is not None]
        verdicts.extend(claim_verdicts)
        rollup = "CONFIRMED"
        for v in claim_verdicts:
            if _SEVERITY[v["classification"]] > _SEVERITY[rollup]:
                rollup = v["classification"]
        rollups.append(rollup)
        # A claim counts as CHECKED when at least one check reached a
        # determinate verdict (CONFIRMED or DISCREPANCY) on it. A
        # claim whose every applicable check is UNVERIFIABLE was
        # examined but not checked — the distinction the coverage
        # exists to make (spec §A4, A8).
        determinate.append(any(
            v["classification"] in ("CONFIRMED", "DISCREPANCY")
            for v in claim_verdicts))

    coverage = {
        "claims_made": len(claims),
        "claims_checked": sum(determinate),
        "claims_confirmed": rollups.count("CONFIRMED"),
        "claims_discrepancy": rollups.count("DISCREPANCY"),
        "claims_unverifiable": rollups.count("UNVERIFIABLE"),
        "checks_run": sorted({v["check"] for v in verdicts}),
    }

    if not claims:
        cycle_status = "UNVALIDATED"
        cycle_verdict = "UNVERIFIABLE"
        observation = (
            "no claims were supplied for validation: this cycle is "
            "UNVALIDATED (spec §A4, A8 — a cycle without validation "
            "is labeled UNVALIDATED, never passed by silence)")
        uncertainty = "no records and no source claims to check"
    else:
        cycle_status = "CONFIRMED"
        for rollup in rollups:
            if _SEVERITY[rollup] > _SEVERITY[cycle_status]:
                cycle_status = rollup
        cycle_verdict = cycle_status
        observation = (
            f"validation cycle complete: claims checked "
            f"{coverage['claims_checked']} / claims made "
            f"{coverage['claims_made']} — confirmed "
            f"{coverage['claims_confirmed']}, discrepancy "
            f"{coverage['claims_discrepancy']}, unverifiable "
            f"{coverage['claims_unverifiable']}; checks run: "
            + ", ".join(coverage["checks_run"]))
        uncertainty = (
            "UNVERIFIABLE claims were examined but could not be "
            "determined from the evidence supplied; they are counted "
            "above and are never passes"
            if coverage["claims_unverifiable"] else "")

    cycle_record = _verdict(
        now=now, claim={}, ref="validation cycle (all claims)",
        check="cycle_coverage", verdict=cycle_verdict,
        observation=observation,
        evidence_refs=["supplied source bars",
                       "supplied agent records"],
        claimed_value=coverage["claims_made"],
        rederived_value=coverage["claims_checked"],
        uncertainty=uncertainty)
    cycle_record["checked_record_ref"] = "validation cycle"
    cycle_record["checked_agent_id"] = None

    return {"cycle_status": cycle_status, "coverage": coverage,
            "records": verdicts + [cycle_record]}


def validate_records_copy(bars: List[Dict[str, Any]],
                          records: List[Dict[str, Any]], **kwargs
                          ) -> Dict[str, Any]:
    """Convenience wrapper: validates deep copies, so callers can
    prove (and tests do prove) the validator never mutates the
    records or bars it was given."""
    return validate_records(copy.deepcopy(bars),
                            copy.deepcopy(records), **kwargs)
