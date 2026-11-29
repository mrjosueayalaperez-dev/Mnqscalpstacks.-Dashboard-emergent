"""Parser for the frozen Controlled Paper-Testing fixture specification.

The fixture specification (``CONTROLLED-PAPER-TESTING-FIXTURES-v1.2.md``)
is a Markdown document whose scenario inputs and expectations are
written in a disciplined, regular grammar: per-step record sentences
with backticked field values, supplied prices as ``price @ `ISO```,
ticks and restarts named with their ISO instants, and expectations
stated with the implementation's literal vocabulary in backticks.

This module parses that grammar into structured step definitions.
It is the runner's ONLY source of inputs and expectations: no fixture
value is duplicated in code. Where the grammar does not yield a value,
the field stays ``None`` and the coverage report says so — the parser
never guesses a value the document does not state.

Parsing rules worth naming (all derived from the document's own
conventions, Fixtures section F.0):

* Derived record fields follow F.0 verbatim: ``source_event_id`` is
  ``signal_id + "-EVT"``, ``idempotency_key`` is ``signal_id +
  "-IDEM"``, ``received_timestamp`` is ``data_timestamp + 30 s``, and
  ``session`` follows the pipeline mapping stated there (``"RTH"``
  for 09:30-16:00 ET weekday stamps, else ``"ETH"``).
* A record definition inside a step block implies a presentation of
  that record at that textual position, with three positional
  modifiers the document itself uses: ``reset_cooldown()`` (a fixture
  state control applied before the booking it precedes), the
  mirror-interruption injection (Fixtures section F.5, P5-S1: the
  injection sentence follows the record definition in the text but
  arms the step's FIRST presentation, per the design note's mapping),
  and the empty-tape precondition (Fixtures section F.3, P3-S4:
  armed before the step's first scheduler tick).
* Expectations attach to the operation whose textual segment states
  them: the segment of an operation is the text from its cue to the
  next operation's cue. Step-level facts the document states once for
  a whole step (recovery-block event order, the no-price journal
  count, realized/cumulative P&L) are parsed at step level.
* Cumulative-P&L checkpoints are collected from step blocks and from
  the pack preamble (Pack 1's table; the packs' audit sentences),
  keyed by step; a step-block value overrides the preamble's, and
  within the preamble a later checkpoint for the same step overrides
  an earlier one (end-of-step semantics).
"""

import copy
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class RecordSpec:
    signal_id: str
    strategy_id: Optional[str] = None
    strategy_version: Optional[str] = None
    data_timestamp: Optional[str] = None
    direction: Optional[str] = None
    qualification_status: Optional[str] = None
    price: Optional[float] = None
    range_high: Optional[float] = None
    range_low: Optional[float] = None
    vwap_value: Optional[float] = None
    vwap_relationship: Optional[str] = None
    bias_5m: Optional[str] = None
    proposed_entry: Optional[float] = None
    structural_stop: Optional[float] = None
    stop_distance_points: Optional[float] = None

    def missing_fields(self) -> List[str]:
        required = ["strategy_id", "strategy_version", "data_timestamp",
                    "direction", "qualification_status", "price",
                    "vwap_value", "vwap_relationship", "bias_5m",
                    "proposed_entry"]
        return [f for f in required if getattr(self, f) is None]

    def assemble(self, skeleton: dict) -> dict:
        """Build the canonical record: the F.0 skeleton plus this
        step's variable fields, with F.0's derived fields applied."""
        rec = copy.deepcopy(skeleton)
        ts = datetime.fromisoformat(self.data_timestamp)
        received = ts + timedelta(seconds=30)
        rec.update({
            "signal_id": self.signal_id,
            "source_event_id": self.signal_id + "-EVT",
            "idempotency_key": self.signal_id + "-IDEM",
            "strategy_id": self.strategy_id,
            "strategy_version": self.strategy_version,
            "data_timestamp": self.data_timestamp,
            "received_timestamp": received.isoformat(),
            "session": _session_for(ts),
        })
        cls = rec.setdefault("classification", {})
        cls["classification"] = self.direction
        cls["qualification_status"] = self.qualification_status
        rec["market_state"] = {
            "price": self.price,
            "range_high": self.range_high,
            "range_low": self.range_low,
            "vwap": {"value": self.vwap_value,
                     "relationship": self.vwap_relationship},
            "bias_5m": self.bias_5m,
            "candle_closed": True,
            "data_freshness": "FRESH",
        }
        risk = rec.setdefault("risk", {})
        risk["proposed_entry"] = self.proposed_entry
        risk["structural_stop"] = self.structural_stop
        risk["stop_distance_points"] = self.stop_distance_points
        return rec


def _session_for(ts: datetime) -> str:
    """The pipeline's session mapping as stated in Fixtures F.0."""
    minutes = ts.hour * 60 + ts.minute
    if ts.weekday() < 5 and 9 * 60 + 30 <= minutes < 16 * 60:
        return "RTH"
    return "ETH"


@dataclass
class PresentExpectation:
    disposition: Optional[str] = None
    outcome: Optional[str] = None        # EXECUTED | REJECTED | HELD | DUPLICATE
    reason: Optional[str] = None
    risk_outcome: Optional[str] = None   # e.g. NOT_EVALUATED
    planned_total: Optional[float] = None
    planned_stop_ticks: Optional[int] = None
    planned_breakdown: Optional[dict] = None


@dataclass
class CloseExpectation:
    """Expectations for a price/tick operation that may close a
    position (or must not)."""
    expect_no_exit: bool = False
    exit_reason: Optional[str] = None
    mechanism: Optional[str] = None
    price_age_seconds: Optional[float] = None
    price_basis: Optional[str] = None
    staleness_threshold: Optional[str] = None
    no_stale_key: bool = False
    price_stamped_after_deadline: Optional[bool] = None
    recovery_failure_reason: Optional[str] = None
    lateness_seconds: Optional[float] = None
    forbidden_time_exit_key: bool = False
    realized: List[float] = field(default_factory=list)


@dataclass
class PipelineEventSpec:
    """One frozen malformed pipeline event (Fixtures F.5, P5-S4,
    v1.3 section 2.2): the assembled payload and the EXACT exception
    class its presentation must raise. The class is stated exactly,
    never as a family: SignalValidationError subclasses ValueError,
    so a family assertion cannot distinguish the six
    SignalValidationError probes from the two parser-ValueError
    probes (E5, E8)."""
    event_id: str                        # "E1".."E8"
    event: object                        # dict, or a list for E1
    expected_class: str                  # "SignalValidationError" |
                                         # "ValueError"


@dataclass
class PipelineProbeSpec:
    """The frozen P5-S4 verification probes (v1.3 section 2): the
    eight malformed events plus the section 2.3 status-construction
    expectations (error present, the three pipeline counts null,
    the Batch 1 validator classifying the payload fresh)."""
    events: List[PipelineEventSpec] = field(default_factory=list)
    error_present: bool = False
    null_fields: List[str] = field(default_factory=list)
    validator_fresh: bool = False


@dataclass
class Op:
    kind: str                            # PRESENT | PRICE | TICK | RESTART |
                                         # PAUSE | RESUME_ACT | COOLDOWN_RESET |
                                         # PIPELINE_EVENTS | PIPELINE_STATUS
    signal_id: Optional[str] = None      # PRESENT
    price: Optional[float] = None        # PRICE
    ts_raw: Optional[str] = None         # PRICE/TICK/RESTART (ISO or raw)
    crash_restart: bool = False          # RESTART without closing (P5-S1)
    present_exp: Optional[PresentExpectation] = None
    close_exp: Optional[CloseExpectation] = None
    status_exp: Dict[str, object] = field(default_factory=dict)


@dataclass
class StepSpec:
    step_id: str                         # e.g. "P1-S1"
    pack_no: int
    title: str
    segment: int = 0                     # 0 = primary, 1 = fresh segment B...
    records: Dict[str, RecordSpec] = field(default_factory=dict)
    ops: List[Op] = field(default_factory=list)
    inject_mirror_crash: bool = False
    inject_tape_clear: bool = False
    pipeline_probe: Optional[PipelineProbeSpec] = None
    recovery_events: List[str] = field(default_factory=list)
    no_price_journal_count: Optional[int] = None
    consistency_journal_expected: bool = False
    consistency_journal_absent: bool = False
    price_time_gap_expected: bool = False
    tape_row_without_source_ts: Optional[float] = None
    realized: List[float] = field(default_factory=list)
    cumulative_after: Optional[float] = None


@dataclass
class PackSpec:
    pack_no: int
    title: str
    steps: List[StepSpec] = field(default_factory=list)
    records: Dict[str, RecordSpec] = field(default_factory=dict)


@dataclass
class FixtureSpec:
    version: Optional[str]
    skeleton: dict
    session_date_iso: str                # e.g. "2026-11-23"
    packs: Dict[int, PackSpec]
    raw_text: str
    # Founder-approved profile constants as stated in F.0 (best
    # effort: a missing constant is simply not checked at Step 0).
    profile: Dict[str, float] = field(default_factory=dict)


class FixtureParseError(Exception):
    """The fixture document does not yield a value the runner cannot
    proceed without. Raised before any provisioning: fail closed."""


# ---------------------------------------------------------------------------
# Lexical helpers
# ---------------------------------------------------------------------------

_ISO = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}-\d{2}:\d{2}"
# The sign class accepts the ASCII hyphen-minus and U+2212 (MINUS
# SIGN): the frozen fixture documents typeset negative money with
# U+2212 (17 occurrences in fixtures v1.2), and an ASCII-only grammar
# is what made CT-1-0001's P1-S3 expectation extract the wrong value.
# U+2013/U+2014 are deliberately NOT accepted: they never appear as a
# money sign in the documents (verified — zero occurrences immediately
# before a "$"); they are punctuation and range marks there.
_MONEY = r"[+\-−]?\$[\d,]+\.\d{2}"


def _money(s: str) -> float:
    return float(s.replace("$", "").replace(",", "")
                 .replace("−", "-"))


_BOLD_TOKEN = re.compile(r"\*\*([^*]+)\*\*")


def _guard_no_skipped_money(span: str, context: str) -> None:
    """Fail loud on a skipped stated value. `span` is the text an
    anchored money scan passed over before reaching the value it
    matched. A money-shaped bold token inside it is a stated value
    the grammar could not parse; sliding past it and returning a
    later field's value is the CT-1-0001 P1-S3 defect. Raise instead:
    an unparseable stated value stops the parse, it is never
    substituted."""
    for bm in _BOLD_TOKEN.finditer(span):
        if "$" in bm.group(1):
            raise FixtureParseError(
                f"{context}: stated money value **{bm.group(1)}** "
                "cannot be parsed; refusing to substitute a later "
                "value")


def _sections(text: str) -> Dict[str, str]:
    """Split a Markdown document into its level-2 sections."""
    parts = re.split(r"(?m)^## ", text)
    out = {}
    for part in parts[1:]:
        title, _, body = part.partition("\n")
        out[title.strip()] = body
    return out


def _step_blocks(pack_body: str):
    """Yield (step_id, title, block_text) per step in a pack section.
    The preamble (text before the first step header) is yielded first
    with step_id None."""
    lines = pack_body.split("\n")
    preamble: List[str] = []
    blocks = []
    current = None
    # A step header is a bold "P<n>-S<m> — <title>" at the start of a
    # line. In some packs the header stands alone on its line; in
    # others (F.3, parts of F.4/F.5) the step's content follows the
    # closing bold on the SAME line — the remainder of the line is
    # the block's first body line.
    header_re = re.compile(r"^\*\*(P\d+-S\d+B?)\s*—\s*(.*?)\*\*\s*(.*)$")
    for line in lines:
        m = header_re.match(line.strip())
        if m:
            if current is not None:
                blocks.append(current)
            current = [m.group(1), m.group(2),
                       [m.group(3)] if m.group(3) else []]
        elif current is None:
            preamble.append(line)
        else:
            current[2].append(line)
    if current is not None:
        blocks.append(current)
    return "\n".join(preamble), [(sid, title, "\n".join(body))
                                 for sid, title, body in blocks]


# ---------------------------------------------------------------------------
# Record parsing
# ---------------------------------------------------------------------------

def _num_or_null(s: Optional[str]):
    if s is None or s == "null":
        return None
    return float(s)


def _parse_record_at(text: str, start: int, common: dict) -> RecordSpec:
    """Parse one record spec; ``start`` is the offset of its
    ``signal_id`` match. Fields are the first occurrence of each
    field pattern in the window that follows."""
    m = re.compile(r"`signal_id \"([^\"]+)\"`").match(text, start)
    signal_id = m.group(1)
    window = text[start:start + 1600]
    spec = RecordSpec(signal_id=signal_id)

    sm = re.search(r"`(STRATEGY_[AB])`\s*/\s*\**\s*`\"([^\"]+)\"`\**", window)
    if sm:
        spec.strategy_id, spec.strategy_version = sm.group(1), sm.group(2)
    tm = re.search(r"data_timestamp\s+(" + _ISO + r")", window)
    if tm:
        spec.data_timestamp = tm.group(1)
    dm = re.search(r"(LONG|SHORT)\s*/\s*\**\s*`\"([^\"]+)\"`\**", window)
    if dm:
        spec.direction, spec.qualification_status = dm.group(1), dm.group(2)

    if re.search(r"market_state:\s*price\s", window):
        # F.1 / F.2 grammar: market_state fields + risk fields.
        # (Number patterns use \d+(?:\.\d+)?, never [\d.]+: a
        # sentence-final value like "stop_distance_points 75.25."
        # would otherwise capture the trailing period.)
        pm = re.search(r"market_state:\s*price\s+(\d+(?:\.\d+)?)", window)
        if pm:
            spec.price = float(pm.group(1))
        for fname, attr in (("range_high", "range_high"),
                            ("range_low", "range_low")):
            fm = re.search(fname + r"\s*\*{0,2}\s*(\d+(?:\.\d+)?|null)",
                           window)
            if fm:
                setattr(spec, attr, _num_or_null(fm.group(1)))
        rm = re.search(
            r"proposed_entry\s+(\d+(?:\.\d+)?),\s*structural_stop\s+"
            r"(\d+(?:\.\d+)?|null)"
            r"(?:,\s*stop_distance_points\s+(\d+(?:\.\d+)?))?", window)
        if rm:
            spec.proposed_entry = float(rm.group(1))
            spec.structural_stop = _num_or_null(rm.group(2))
            if rm.group(3):
                spec.stop_distance_points = float(rm.group(3))
    else:
        # F.3 / F.4 / F.5 grammar: entry / stop / range shorthand.
        em = re.search(r"entry\s+(\d+(?:\.\d+)?),\s*stop\s+"
                       r"(\d+(?:\.\d+)?),\s*range\s+"
                       r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)", window)
        if em:
            entry, stop = float(em.group(1)), float(em.group(2))
            spec.price = entry
            spec.proposed_entry = entry
            spec.structural_stop = stop
            spec.range_low = float(em.group(3))
            spec.range_high = float(em.group(4))
            spec.stop_distance_points = round(abs(entry - stop), 2)

    vm = re.search(r"vwap\s*\{(\d+(?:\.\d+)?),\s*`\"([^\"]+)\"`\}", window)
    if vm:
        spec.vwap_value = float(vm.group(1))
        spec.vwap_relationship = vm.group(2)
    bm = re.search(r"bias_5m\s*\**\s*`\"([^\"]+)\"`\**", window)
    if bm:
        spec.bias_5m = bm.group(1)

    # Pack common shape (Fixtures F.3): strategy/direction/status and
    # a vwap stated as an offset from the entry fill any field the
    # step's own sentence left unstated.
    if common:
        for attr in ("strategy_id", "strategy_version", "direction",
                     "qualification_status", "bias_5m",
                     "vwap_relationship"):
            if getattr(spec, attr) is None and common.get(attr) is not None:
                setattr(spec, attr, common[attr])
        if spec.vwap_value is None and common.get("vwap_entry_offset") \
                is not None and spec.proposed_entry is not None:
            spec.vwap_value = round(
                spec.proposed_entry - common["vwap_entry_offset"], 2)
    return spec


def _parse_common_shape(preamble: str) -> dict:
    m = re.search(r"\*\*Common shape for [^*]+\*\*(.*?)(?:\n\n|\Z)",
                  preamble, re.S)
    if not m:
        return {}
    text = m.group(1)
    common: dict = {}
    sm = re.search(r"`(STRATEGY_[AB])`\s*/\s*`\"([^\"]+)\"`", text)
    if sm:
        common["strategy_id"], common["strategy_version"] = \
            sm.group(1), sm.group(2)
    dm = re.search(r"(LONG|SHORT)\s*/\s*`\"([^\"]+)\"`", text)
    if dm:
        common["direction"], common["qualification_status"] = \
            dm.group(1), dm.group(2)
    vm = re.search(r"vwap\s*\{entry\s*−\s*([\d.]+),\s*`\"([^\"]+)\"`\}", text)
    if vm:
        common["vwap_entry_offset"] = float(vm.group(1))
        common["vwap_relationship"] = vm.group(2)
    bm = re.search(r"bias_5m\s*`\"([^\"]+)\"`", text)
    if bm:
        common["bias_5m"] = bm.group(1)
    return common


# ---------------------------------------------------------------------------
# Operation-cue scanning
# ---------------------------------------------------------------------------

def _scan_cues(block: str):
    """Return a position-ordered list of (pos, kind, payload) cues."""
    cues = []

    def add(pattern, kind, fn, flags=0):
        for m in re.finditer(pattern, block, flags):
            cues.append((m.start(), kind, fn(m)))

    add(r"`signal_id \"([^\"]+)\"`", "DEFINE", lambda m: m.group(1))
    add(r"(\d+\.\d+)\s*@\s*`(" + _ISO + r")`", "PRICE",
        lambda m: (float(m.group(1)), m.group(2)))
    add(r"price\s+(\d+\.\d+)\s+and timestamp\s*\**\s*`\"([^\"]+)\"`\**",
        "PRICE_RAW", lambda m: (float(m.group(1)), m.group(2)))
    add(r"tick_time_exit\((" + _ISO + r")\)", "TICK", lambda m: m.group(1))
    add(r"[Tt]icks?\s*:\s*`(" + _ISO + r")`", "TICK", lambda m: m.group(1))
    add(r"[Tt]ick\s+`(" + _ISO + r")`", "TICK", lambda m: m.group(1))
    add(r",\s*then\s+`(" + _ISO + r")`", "TICK", lambda m: m.group(1))
    add(r"now_fn`?\s*=\s*`(" + _ISO + r")`", "RESTART", lambda m: m.group(1))
    add(r"\*\*Restart\.\*\*", "RESTART_BARE", lambda m: None)
    add(r"\*\*Restart\*\*\s+over", "RESTART_BARE", lambda m: None)
    add(r"set_automation_paused\(True\)", "PAUSE", lambda m: None)
    add(r"set_automation_paused\(False\)", "RESUME_ACT", lambda m: None)
    add(r"reset_cooldown\(\)", "COOLDOWN_RESET", lambda m: None)
    # Re-presentations: by signal_id, by step-local name, or bare.
    add(r"[Rr]e-present\s+`?(CT-FX-[A-Z0-9-]+)`?", "REPRESENT",
        lambda m: m.group(1))
    add(r"[Rr]e-present\s+the\s+(P\d+-S\d+)\s+record", "REPRESENT_STEP",
        lambda m: m.group(1))
    add(r"[Rr]e-present\s+(?:the record|verbatim)", "REPRESENT_LAST",
        lambda m: None)
    cues.sort(key=lambda c: c[0])
    return cues


_DISPOSITIONS = ("CONSISTENT", "QUALIFIED_WITH_CONCERNS",
                 "CONTRADICTION_DETECTED", "INSUFFICIENT_DATA")


def _parse_present_exp(segment: str) -> PresentExpectation:
    exp = PresentExpectation()
    dm = re.search(r"disposition:?\s*\**\s*`\"(" + "|".join(_DISPOSITIONS)
                   + r")\"`", segment)
    if dm:
        exp.disposition = dm.group(1)
    rm = re.search(r"rejection reason\s*\**\s*`([A-Z_]+)`\**", segment)
    if rm:
        exp.outcome = "REJECTED"
        exp.reason = rm.group(1)
    if re.search(r"outcome status\s*\**\s*`DUPLICATE`", segment):
        exp.outcome = "DUPLICATE"
        exp.reason = "DUPLICATE"
    if "HELD_ATTENDED_ONLY" in segment and exp.outcome is None:
        exp.outcome = "HELD"
        exp.reason = "HELD_ATTENDED_ONLY"
    nm = re.search(r"risk outcome\s*`([A-Z_]+)`", segment)
    if nm:
        exp.risk_outcome = nm.group(1)
    bd = re.search(
        r"stop_ticks\s+(\d+),\s*stop_dollars\s+([\d.]+),\s*est_fees\s+"
        r"([\d.]+),\s*est_slippage\s+([\d.]+),\s*total\s+([\d.]+),\s*"
        r"cap_dollars\s+([\d.]+),\s*within_cap:\s*(true|false)", segment)
    if bd:
        exp.planned_breakdown = {
            "stop_ticks": int(bd.group(1)),
            "stop_dollars": float(bd.group(2)),
            "est_fees": float(bd.group(3)),
            "est_slippage": float(bd.group(4)),
            "total": float(bd.group(5)),
            "cap_dollars": float(bd.group(6)),
            "within_cap": bd.group(7) == "true",
        }
        exp.planned_total = exp.planned_breakdown["total"]
        exp.planned_stop_ticks = exp.planned_breakdown["stop_ticks"]
    else:
        tm = re.search(r"(\d+)\s*ticks[^\n]{0,80}?=\s*\*\*\$([\d.]+)\*\*",
                       segment)
        if tm:
            exp.planned_stop_ticks = int(tm.group(1))
            exp.planned_total = float(tm.group(2))
        else:
            tm = re.search(r"planned risk\s*\*\*\$([\d.]+)\*\*", segment)
            if tm:
                exp.planned_total = float(tm.group(1))
            tm = re.search(r"planned total[^\n]{0,60}?=\s*\*\*\$([\d.]+)\*\*",
                           segment)
            if tm:
                exp.planned_total = float(tm.group(1))
    if exp.outcome is None and re.search(r"\*\*executes\*\*|evaluates on "
                                         r"its merits and \*\*executes\*\*",
                                         segment):
        exp.outcome = "EXECUTED"
    return exp


def _parse_close_exp(segment: str) -> CloseExpectation:
    exp = CloseExpectation()
    if re.search(r"no exit\b|expect: no exit", segment):
        exp.expect_no_exit = True
    if "LATE_EXIT_EXCEPTION" in segment:
        exp.exit_reason = "LATE_EXIT_EXCEPTION"
    elif re.search(r"`TIME_EXIT`", segment):
        exp.exit_reason = "TIME_EXIT"
    elif re.search(r"bracket take-profit", segment):
        exp.exit_reason = "TAKE_PROFIT"
    elif re.search(r"bracket stop-loss", segment):
        exp.exit_reason = "STOP_LOSS"
    mm = re.search(r"mechanism:\s*\"(\w+)\"", segment)
    if mm:
        exp.mechanism = mm.group(1)
    am = re.search(r"price_age_seconds:\s*(-?\d+(?:\.\d+)?)", segment)
    if am:
        exp.price_age_seconds = float(am.group(1))
    bm = re.search(r"price_basis:\s*\"(\w+)\"", segment)
    if bm:
        exp.price_basis = bm.group(1)
    if re.search(r"staleness_threshold:\s*\"NOT_SET\"", segment):
        exp.staleness_threshold = "NOT_SET"
        exp.no_stale_key = True
    if re.search(r"price_stamped_after_deadline:\s*true", segment):
        exp.price_stamped_after_deadline = True
    fm = re.search(r"recovery_failure_reason:\s*\"([A-Z_]+)\"", segment)
    if fm:
        exp.recovery_failure_reason = fm.group(1)
    lm = re.search(r"lateness\s*\*\*(\d+)\s*s\*\*", segment)
    if lm:
        exp.lateness_seconds = float(lm.group(1))
    if re.search(r"no\s+`time_exit`\s+evidence", segment) or \
            re.search(r"\*\*no\*\*\s+`time_exit`\s+evidence", segment):
        exp.forbidden_time_exit_key = True
    exp.realized = _realized_in(segment)
    return exp


def _realized_in(text: str) -> List[float]:
    out = []
    pattern = re.compile(r"realized[^\n]{0,80}?\*\*(" + _MONEY +
                         r")\*\*")
    consumed = []
    for m in pattern.finditer(text):
        _guard_no_skipped_money(text[m.start():m.start(1) - 2],
                                "realized")
        out.append(_money(m.group(1)))
        consumed.append((m.start(), m.end()))
    # An anchor the pattern did not consume has no parseable value
    # within its window. If a money-shaped bold token sits in that
    # window, a value was stated that cannot be parsed: fail loud
    # rather than silently dropping the expectation. (An anchor with
    # no money token at all states no value — absent, not
    # unparseable — and contributes nothing, as before.)
    for am in re.finditer(r"realized", text):
        if any(s <= am.start() < e for s, e in consumed):
            continue
        line_end = text.find("\n", am.end())
        if line_end == -1:
            line_end = len(text)
        window = text[am.end():line_end]
        for bm in _BOLD_TOKEN.finditer(window):
            if bm.start() >= 80:
                break
            if "$" in bm.group(1):
                raise FixtureParseError(
                    "realized: stated money value "
                    f"**{bm.group(1)}** cannot be parsed and no "
                    "parseable value follows it; refusing to drop "
                    "the expectation silently")
    return out


def _parse_status_exp(segment: str) -> Dict[str, object]:
    exp: Dict[str, object] = {}
    am = re.search(r"automated_entries:\s*\"([^\"]+)\"", segment)
    if am:
        exp["automated_entries"] = am.group(1)
    if re.search(r"`automation_paused: true`", segment):
        exp["automation_paused"] = True
    if re.search(r"position remains \*\*OPEN\*\*|position rehydrated OPEN|"
                 r"position OPEN;", segment):
        exp["position_open"] = True
    if re.search(r"zero recovery journal entries", segment):
        exp["no_recovery_entries"] = True
    return exp


def _build_ops(block: str, step: StepSpec,
               step_records: Dict[str, RecordSpec],
               step_name_to_signal: Dict[str, str],
               defined_ids=frozenset()):
    cues = _scan_cues(block)
    # Segments: text between consecutive cue positions.
    positions = [c[0] for c in cues] + [len(block)]

    def segment(i: int) -> str:
        return block[positions[i]:positions[i + 1]]

    ops: List[Op] = []
    last_defined: Optional[str] = None
    # Expectations severed from their presentation op by cue
    # segmentation: a bare-reference DEFINE cue skipped inside this
    # step can carry the step's stated outcome in its segment (the
    # expectation sentence follows the parenthetical signal_id —
    # Fixtures F.2 P2-S8's shape). They are kept and merged into a
    # still-expectation-less re-presentation op below, instead of
    # being discarded with the skipped cue.
    severed_exps: List[PresentExpectation] = []
    represent_ops: List[Op] = []
    for i, (_pos, kind, payload) in enumerate(cues):
        seg = segment(i)
        if kind == "DEFINE":
            if payload in defined_ids:
                here = step_records.get(payload)
                if here is None or here.data_timestamp is None:
                    # A bare reference to a record defined in an
                    # earlier step (e.g. Fixtures F.2 P2-S8 names
                    # the P2-S1 record it re-presents) — not a new
                    # definition or presentation.
                    sev = _parse_present_exp(seg)
                    if any(getattr(sev, f) is not None for f in (
                            "disposition", "outcome", "reason",
                            "risk_outcome", "planned_total",
                            "planned_stop_ticks",
                            "planned_breakdown")):
                        severed_exps.append(sev)
                    continue
            last_defined = payload
            op = Op(kind="PRESENT", signal_id=payload,
                    present_exp=_parse_present_exp(seg),
                    close_exp=_parse_close_exp(seg))
            if op.present_exp.outcome is None and not ops:
                op.present_exp.outcome = "EXECUTED"
            ops.append(op)
        elif kind == "REPRESENT":
            op = Op(kind="PRESENT", signal_id=payload,
                    present_exp=_parse_present_exp(seg))
            ops.append(op)
            represent_ops.append(op)
        elif kind == "REPRESENT_STEP":
            op = Op(kind="PRESENT",
                    signal_id=step_name_to_signal.get(payload),
                    present_exp=_parse_present_exp(seg))
            ops.append(op)
            represent_ops.append(op)
        elif kind == "REPRESENT_LAST":
            op = Op(kind="PRESENT", signal_id=last_defined,
                    present_exp=_parse_present_exp(seg))
            ops.append(op)
            represent_ops.append(op)
        elif kind == "PRICE":
            price, ts = payload
            ops.append(Op(kind="PRICE", price=price, ts_raw=ts,
                          close_exp=_parse_close_exp(seg),
                          status_exp=_parse_status_exp(seg)))
        elif kind == "PRICE_RAW":
            price, raw = payload
            ops.append(Op(kind="PRICE", price=price, ts_raw=raw,
                          close_exp=_parse_close_exp(seg),
                          status_exp=_parse_status_exp(seg)))
        elif kind == "TICK":
            ops.append(Op(kind="TICK", ts_raw=payload,
                          close_exp=_parse_close_exp(seg),
                          status_exp=_parse_status_exp(seg)))
        elif kind == "RESTART":
            ops.append(Op(kind="RESTART", ts_raw=payload,
                          status_exp=_parse_status_exp(seg)))
        elif kind == "RESTART_BARE":
            ops.append(Op(kind="RESTART", ts_raw=None,
                          status_exp=_parse_status_exp(seg)))
        elif kind in ("PAUSE", "RESUME_ACT", "COOLDOWN_RESET"):
            ops.append(Op(kind=kind, status_exp=_parse_status_exp(seg)))

    # Re-presentation expectations: merge a severed expectation
    # (above) into a re-presentation op whose own segment stated
    # none, then fail loud on any that still cannot bind. A
    # re-presentation outcome is never defaulted silently — the
    # P1-S3 round's principle: an extraction shortfall stops the
    # parse instead of manufacturing an expectation.
    for op in represent_ops:
        if op.present_exp.outcome is not None:
            continue
        for sev in severed_exps:
            if sev.outcome is None:
                continue
            for f in ("disposition", "outcome", "reason",
                      "risk_outcome", "planned_total",
                      "planned_stop_ticks", "planned_breakdown"):
                if getattr(op.present_exp, f) is None:
                    setattr(op.present_exp, f, getattr(sev, f))
            severed_exps.remove(sev)
            break
    for op in represent_ops:
        if op.present_exp.outcome is None:
            raise FixtureParseError(
                f"{step.step_id}: re-presentation of "
                f"{op.signal_id} states no outcome the parser can "
                "bind — neither its own segment nor any severed "
                "bare-reference segment carries one; refusing to "
                "default to EXECUTED silently")

    # Closure expectations are sometimes stated in the step's
    # record paragraph (ahead of the price cues); they belong to
    # the step's last price/tick operation.
    closers = [o for o in ops if o.kind in ("PRICE", "TICK")]
    if closers:
        last = closers[-1]
        if last.close_exp is None or (
                last.close_exp.exit_reason is None
                and not last.close_exp.realized
                and not last.close_exp.expect_no_exit):
            for o in ops:
                if o.kind == "PRESENT" and o.close_exp is not None \
                        and (o.close_exp.exit_reason is not None
                             or o.close_exp.realized):
                    last.close_exp = o.close_exp
                    break

    # The mirror-interruption injection arms the step's FIRST
    # presentation (Fixtures F.5, P5-S1): mark the restart that
    # follows it as a crash restart (construction without close).
    if step.inject_mirror_crash:
        for op in ops:
            if op.kind == "RESTART":
                op.crash_restart = True
                break
    return ops


# ---------------------------------------------------------------------------
# Step / pack assembly
# ---------------------------------------------------------------------------

def _json_value(raw: str, context: str):
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise FixtureParseError(
            f"{context}: value {raw!r} is not valid JSON: {exc}")


def _parse_pipeline_probe(block: str, step_id: str) -> PipelineProbeSpec:
    """Parse the v1.3 section 2 freeze in a P5-S4 step block: the
    two event skeletons (section 2.1), the eight malformed events
    with their exact expected exception classes (section 2.2), and
    the status-construction expectations (section 2.3). Fail loud
    on every shortfall — invalid JSON, a missing event, an unknown
    mutation, or an unrecognized class raises FixtureParseError,
    never a defaulted expectation (the P1-S3 principle, applied to
    the Step-4 grammar the Nov 22 draft's section 4 scopes)."""
    ctx = f"{step_id} (v1.3 section 2)"

    # -- 2.1 skeletons -------------------------------------------------
    skel_split = block.split("**2.1 Event skeletons.**", 1)
    if len(skel_split) < 2:
        raise FixtureParseError(f"{ctx}: section 2.1 heading not found")
    skeletons = {}
    for label, key in (("Strategy A skeleton:", "A"),
                       ("Strategy B skeleton:", "B")):
        seg = skel_split[1].split(label, 1)
        if len(seg) < 2:
            raise FixtureParseError(f"{ctx}: {label} not found")
        jm = re.search(r"```json\s*(\{.*?\})\s*```", seg[1], re.S)
        if not jm:
            raise FixtureParseError(
                f"{ctx}: {label} JSON fence not found")
        try:
            skeletons[key] = json.loads(jm.group(1))
        except json.JSONDecodeError as exc:
            raise FixtureParseError(
                f"{ctx}: {label} is not valid JSON: {exc}")

    # -- 2.2 the eight malformed events --------------------------------
    ev_split = block.split("**2.2 The eight malformed events.**", 1)
    if len(ev_split) < 2:
        raise FixtureParseError(f"{ctx}: section 2.2 heading not found")
    ev_region = ev_split[1].split("**Exception-class discipline", 1)[0]
    bullets = []
    current = None
    for line in ev_region.split("\n"):
        m = re.match(r"- \*\*(E\d+) —", line)
        if m:
            current = [m.group(1), line]
            bullets.append(current)
        elif current is not None:
            current[1] += "\n" + line
    found_ids = [b[0] for b in bullets]
    if found_ids != [f"E{i}" for i in range(1, 9)]:
        raise FixtureParseError(
            f"{ctx}: expected the eight events E1..E8 in order, "
            f"found {found_ids}")

    events: List[PipelineEventSpec] = []
    for event_id, text in bullets:
        ectx = f"{ctx} {event_id}"
        if "parser `ValueError`" in text:
            expected = "ValueError"
        elif "`SignalValidationError`" in text:
            expected = "SignalValidationError"
        else:
            raise FixtureParseError(
                f"{ectx}: no recognized expected exception class "
                "is stated")
        consumed: List[str] = []
        lit = re.search(r"The event is the JSON array `(\[.*?\])`",
                        text)
        if lit:
            event = _json_value(lit.group(1), ectx)
            consumed.append(lit.group(1))
        else:
            if "Strategy A skeleton" in text:
                event = copy.deepcopy(skeletons["A"])
            elif "Strategy B skeleton" in text:
                event = copy.deepcopy(skeletons["B"])
            else:
                raise FixtureParseError(
                    f"{ectx}: no skeleton or literal event is stated")
            for m in re.finditer(
                    r"the `(\w+)` field \*\*absent\*\*", text):
                fname = m.group(1)
                if fname not in event:
                    raise FixtureParseError(
                        f"{ectx}: field {fname} declared absent is "
                        "not in the skeleton")
                del event[fname]
                consumed.append(fname)
            for m in re.finditer(
                    r"`bars_1m` = one (?:valid )?bar `(\{.*?\})`",
                    text):
                event["bars_1m"] = [_json_value(m.group(1), ectx)]
                consumed.append(m.group(1))
            for m in re.finditer(
                    r"`([\w.]+) = (\"[^\"]*\"|null|true|false|"
                    r"-?\d+(?:\.\d+)?|\[\])`", text):
                path, raw = m.group(1), m.group(2)
                target = event
                parts = path.split(".")
                for part in parts[:-1]:
                    if not isinstance(target, dict) \
                            or part not in target:
                        raise FixtureParseError(
                            f"{ectx}: mutation path {path} does not "
                            "resolve in the skeleton")
                    target = target[part]
                target[parts[-1]] = _json_value(raw, ectx)
                consumed.append(m.group(0).strip("`"))
            for m in re.finditer(
                    r'`"(\w+)":\s*("[^"]*"|-?\d+(?:\.\d+)?|'
                    r'true|false|null)`', text):
                event[m.group(1)] = _json_value(m.group(2), ectx)
                consumed.append(m.group(0).strip("`"))
        # Strictness: a mutation-shaped backticked span the grammar
        # did not consume is an unknown mutation — fail loud rather
        # than presenting an event that differs from the document.
        for span in re.findall(r"`([^`]+)`", text):
            if span in consumed:
                continue
            if " = " in span or re.match(r'^"[^"]+"\s*:', span) \
                    or span.startswith("{") or span == "[]":
                raise FixtureParseError(
                    f"{ectx}: stated mutation `{span}` is not "
                    "recognized by the Step-4 grammar; refusing to "
                    "default it")
        events.append(PipelineEventSpec(
            event_id=event_id, event=event, expected_class=expected))

    # -- 2.3 status-construction expectations ---------------------------
    probe = PipelineProbeSpec(events=events)
    if not re.search(r"`pipeline\.error` \*\*present", block):
        raise FixtureParseError(
            f"{ctx}: the status cue does not state pipeline.error "
            "present")
    probe.error_present = True
    null_fields = re.findall(r"`pipeline\.(\w+)` \*\*null\*\*", block)
    if set(null_fields) != {"records_journaled",
                            "rejections_journaled",
                            "latest_signal_id"}:
        raise FixtureParseError(
            f"{ctx}: the status cue's null-count fields are "
            f"{null_fields}, not the frozen three")
    probe.null_fields = list(dict.fromkeys(null_fields))
    if not re.search(
            r"validator classifies the (?:captured )?payload "
            r"\*\*fresh\*\*", block):
        raise FixtureParseError(
            f"{ctx}: the status cue does not state the validator "
            "classifies the payload fresh")
    probe.validator_fresh = True
    return probe


def _parse_step(step_id: str, title: str, block: str, pack_no: int,
                common: dict, segment: int,
                step_name_to_signal: Dict[str, str],
                defined_ids=frozenset()) -> StepSpec:
    step = StepSpec(step_id=step_id, pack_no=pack_no, title=title,
                    segment=segment)
    if re.search(r"mirror interrupted at the execution-row save", block):
        step.inject_mirror_crash = True
    if re.search(r"price tape is empty", block):
        step.inject_tape_clear = True
    step.recovery_events = re.findall(
        r"`RECOVERY_BLOCK`\s+event\s+`(RAISED|LIFTED)`", block)
    if re.search(r"`SCHEDULED_EXIT_NO_PRICE`\*\*\s+journaled\s+\*\*once\*\*",
                 block):
        step.no_price_journal_count = 1
    # The expectation sentence bolds the journal kind ("consistency
    # check journals **`ENGINE_BRIDGE_INCONSISTENCY`**"). The bolded
    # form is required: fixtures v1.3 section 2.3 mentions the same
    # journaling in explanatory prose ("the consistency check
    # journals an `ENGINE_BRIDGE_INCONSISTENCY` entry") inside the
    # P5-S4 block, where the expectation does not belong — matching
    # the bare phrase set the flag there and failed every v1.3
    # Pack 5 session on a journal entry Step 4 never produces.
    if re.search(r"consistency check journals "
                 r"\*\*`ENGINE_BRIDGE_INCONSISTENCY`\*\*", block):
        step.consistency_journal_expected = True
    if "`PRICE_TIME_UNPARSEABLE`" in block:
        step.price_time_gap_expected = True
    tw = re.search(r"price\s+(\d+\.\d+)\s+and timestamp", block)
    if tw and re.search(r"taped\s+\*\*without\*\*\s+a source timestamp",
                         block):
        step.tape_row_without_source_ts = float(tw.group(1))
    step.realized = _realized_in(block)
    cm = []
    for m in re.finditer(r"cumulative[^\n]{0,100}?\*\*(" + _MONEY +
                         r")\*\*", block):
        _guard_no_skipped_money(block[m.start():m.start(1) - 2],
                                "cumulative")
        cm.append(m.group(1))
    if cm:
        step.cumulative_after = _money(cm[-1])
    else:
        cm = re.search(r"cumulative unchanged\s*\((" + _MONEY + r")\)",
                       block)
        if cm:
            step.cumulative_after = _money(cm.group(1))
        else:
            um = re.search(r"cumulative unchanged\s*\(([^)]*)\)",
                           block)
            if um and "$" in um.group(1):
                raise FixtureParseError(
                    "cumulative: stated money value "
                    f"({um.group(1)}) cannot be parsed; refusing "
                    "to treat the expectation as absent")
    if re.search(r"\*\*no\*\*\s+`ENGINE_BRIDGE_INCONSISTENCY`\s+entry",
                 block):
        step.consistency_journal_absent = True

    # Records defined in this block.
    for m in re.finditer(r"`signal_id \"([^\"]+)\"`", block):
        spec = _parse_record_at(block, m.start(), common)
        step.records[spec.signal_id] = spec
    step.ops = _build_ops(block, step, step.records,
                          step_name_to_signal, defined_ids)
    if "inputs frozen in v1.3" in title:
        # The v1.3 P5-S4 freeze: the step's operations are the
        # section 2 verification probes, parsed from the frozen
        # text itself. A document whose title claims the freeze
        # but whose block does not yield it stops the parse here.
        step.pipeline_probe = _parse_pipeline_probe(block, step_id)
        step.ops = [Op(kind="PIPELINE_EVENTS"),
                    Op(kind="PIPELINE_STATUS")]
    return step


def _preamble_cumulative(preamble: str, pack: PackSpec) -> None:
    """Merge cumulative-P&L checkpoints stated in the pack preamble
    (Pack 1's table; the audit sentences) into the steps that do not
    state their own. Later checkpoints for a step override earlier
    ones; a step's own block always wins."""
    by_step: Dict[str, float] = {}
    # Table rows keyed by full step id (Pack 1).
    for m in re.finditer(r"\|\s*(P\d+-S\d+)\b[^|]*\|[^|]*\|\s*"
                         r"(?:[+\-−]?\$[\d.]+)\s*\|\s*\*\*(" + _MONEY +
                         r")\*\*", preamble):
        by_step[m.group(1)] = _money(m.group(2))
    # Audit checkpoints: "(step ref) ... **+$X**" pairs, accepted
    # only near the word "cumulative" (the packs' audit sentences).
    # Refs are iterated one at a time and each takes the first bold
    # money within 60 chars — unless another step ref intervenes
    # (in "…except P3-S5 ($0.00). Cumulative P&L: after S1
    # **+$20.00**", the money belongs to S1, not to P3-S5).
    ref_re = re.compile(r"(P\d+-S\d+B?|S\d+B?|final)\b")
    money_re = re.compile(r"\*\*(" + _MONEY + r")\*\*")
    for m in ref_re.finditer(preamble):
        if "umulative" not in preamble[max(0, m.start() - 160):m.start()]:
            continue
        ahead = preamble[m.end():m.end() + 60]
        mm = money_re.search(ahead)
        if not mm or ref_re.search(ahead[:mm.start()]):
            continue
        _guard_no_skipped_money(ahead[:mm.start()],
                                "cumulative (preamble)")
        ref, val = m.group(1), _money(mm.group(1))
        if ref == "final":
            if pack.steps:
                by_step[pack.steps[-1].step_id] = val
        elif ref.startswith("P"):
            by_step[re.sub(r"B$", "", ref)] = val
        else:
            mm = re.fullmatch(r"S(\d+)B?", ref)
            if mm:
                by_step[f"P{pack.pack_no}-S{mm.group(1)}"] = val
    for step in pack.steps:
        if step.cumulative_after is None and step.step_id in by_step:
            step.cumulative_after = by_step[step.step_id]


def _segment_map(preamble: str, step_ids: List[str]) -> Dict[str, int]:
    """Fixtures F.5 discipline: 'Steps 2-4 run in a fresh segment'.
    Returns step_id -> segment index (0-based)."""
    out = {sid: 0 for sid in step_ids}
    m = re.search(r"Steps\s+(\d+)[–-](\d+)\s+run in a\s+\*\*fresh segment\*\*",
                  preamble)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        for sid in step_ids:
            n = int(re.search(r"-S(\d+)", sid).group(1))
            if lo <= n <= hi:
                out[sid] = 1
    return out


def parse_fixtures(text: str) -> FixtureSpec:
    """Parse the frozen fixture specification. Raises
    FixtureParseError for the values the runner cannot proceed
    without (the record skeleton; the declared session date)."""
    sections = _sections(text)
    f0_title = next((t for t in sections if t.startswith("F.0")), None)
    if f0_title is None:
        raise FixtureParseError("no F.0 section in the fixture document")
    f0 = sections[f0_title]

    jm = re.search(r"```json\s*(\{.*?\})\s*```", f0, re.S)
    if not jm:
        raise FixtureParseError("F.0 record skeleton JSON not found")
    try:
        skeleton = json.loads(jm.group(1))
    except json.JSONDecodeError as exc:
        raise FixtureParseError(f"F.0 skeleton is not valid JSON: {exc}")

    dm = re.search(r"Declared simulated session date\s*\|\s*\*\*\w+,\s+"
                   r"(\w+)\s+(\d+),\s+(\d{4})\*\*", f0)
    if not dm:
        raise FixtureParseError("declared simulated session date not "
                                "found in F.0")
    months = {name: i + 1 for i, name in enumerate(
        ["January", "February", "March", "April", "May", "June", "July",
         "August", "September", "October", "November", "December"])}
    session_date = datetime(int(dm.group(3)), months[dm.group(1)],
                            int(dm.group(2))).date().isoformat()

    vm = re.search(r"FIXTURE SPECIFICATION v([\d.]+)", text)
    version = vm.group(1) if vm else None

    profile: Dict[str, float] = {}
    cap = re.search(r"B paper risk cap\s*\|\s*\$([\d.]+)", f0)
    if cap:
        profile["risk_cap_dollars"] = float(cap.group(1))
    fees = re.search(r"\+\s*\$([\d.]+)\s*est\. fees", f0)
    if fees:
        profile["est_fees_round_trip_dollars"] = float(fees.group(1))
    slip = re.search(r"\+\s*\$([\d.]+)\s*est\. slippage", f0)
    if slip:
        profile["est_slippage_dollars"] = float(slip.group(1))

    packs: Dict[int, PackSpec] = {}
    for title, body in sections.items():
        pm = re.match(r"F\.(\d+)\s+Pack\s+(\d+)\s*—\s*(.*)", title)
        if not pm:
            continue
        pack_no = int(pm.group(2))
        pack = PackSpec(pack_no=pack_no, title=pm.group(3).strip())
        preamble, blocks = _step_blocks(body)
        common = _parse_common_shape(preamble)
        seg_map = _segment_map(preamble, [b[0] for b in blocks])
        # First pass: step-name -> first signal_id, for re-present
        # cues that name a step ("Re-present the P2-S1 record").
        name_to_signal: Dict[str, str] = {}
        for sid, _t, block in blocks:
            m = re.search(r"`signal_id \"([^\"]+)\"`", block)
            if m:
                name_to_signal[sid] = m.group(1)
        defined_ids = set()
        for sid, stitle, block in blocks:
            step = _parse_step(sid, stitle, block, pack_no, common,
                               seg_map.get(sid, 0), name_to_signal,
                               frozenset(defined_ids))
            pack.steps.append(step)
            for rid, rspec in step.records.items():
                existing = pack.records.get(rid)
                # A bare reference mention in a later step parses
                # to an empty spec; it must never clobber the real
                # definition recorded earlier.
                if existing is None or len(rspec.missing_fields()) \
                        < len(existing.missing_fields()):
                    pack.records[rid] = rspec
                if rspec.data_timestamp is not None:
                    defined_ids.add(rid)
        # Cooldown discipline stated once for a step range in the
        # preamble (Fixtures F.3: "reset_cooldown() precedes the
        # S2-S5 presentations"): insert the reset before the first
        # presentation of each named step that does not state its
        # own in-block reset.
        rm = re.search(r"reset_cooldown\(\)`?\s+precedes the\s+"
                       r"S(\d+)[–-]S(\d+)\s+presentations", preamble)
        if rm:
            lo, hi = int(rm.group(1)), int(rm.group(2))
            for step in pack.steps:
                n = int(re.search(r"-S(\d+)", step.step_id).group(1))
                if lo <= n <= hi and not any(
                        op.kind == "COOLDOWN_RESET" for op in step.ops):
                    step.ops.insert(0, Op(kind="COOLDOWN_RESET"))
        _preamble_cumulative(preamble, pack)
        packs[pack_no] = pack
    if not packs:
        raise FixtureParseError("no pack sections parsed")
    return FixtureSpec(version=version, skeleton=skeleton,
                       session_date_iso=session_date, packs=packs,
                       raw_text=text, profile=profile)


def parse_protocol_extracts(text: str) -> Dict[str, Optional[str]]:
    """Extract the texts the evidence pack must quote from the
    protocol document itself (never from a copy in code): the
    section 7.5 banner and the section 4.5 J6 exclusion."""
    out: Dict[str, Optional[str]] = {"banner": None, "j6_exclusion": None}
    m = re.search(r"## 7\.5 The banner.*?>\s*(.+?)\n\s*\n", text, re.S)
    if m:
        out["banner"] = re.sub(r"\s+", " ", m.group(1)).strip()
        out["banner"] = re.sub(r">\s*", "", out["banner"]).strip()
    m = re.search(r"\*\*EXPLICIT EXCLUSION \(J6\)\.\*\*\s*(.*?)(?:\n\n|\n\d\.)",
                  text, re.S)
    if m:
        out["j6_exclusion"] = re.sub(r"\s+", " ", m.group(1)).strip()
    return out
