"""Strategy B recognition engine — SHADOW mode (Intelligence Layer Step 2).

Implements §2B of the Intelligence-Layer Build Plan (Dec 5, 2026): the
layer itself identifies Strategy B setups from recorded market bars,
against the governing spec **as data** (:mod:`intelligence_layer.spec`).
Recognition is deterministic code implementing the spec's rules —
testable, reproducible, identical on re-run. No rule constant (cap,
zone, window, session time, fee estimate) is hard-coded here; every
number is read from the spec document at construction.

Semantics mirror the founder-run Pine build
(``SB-STRATEGY-B-TRADINGVIEW.pine``) wherever MQU-SB-001's prose leaves
the mechanism open; each such mechanism is declared in the spec with
``parameter_status: ENGINEERING_DEFAULT`` and its source. Divergences
from the Pine build that are deliberate are listed in the Step 2
evidence file.

Hard boundaries (plan §1.2 / §3 Step 2):

* ``RECOGNITION_SHADOW_ENABLED`` env flag, default OFF. With the flag
  off, the shadow entry point returns no events and constructs no
  store — zero behavior change anywhere.
* The engine executes NOTHING: it calls no order path, writes nothing
  to the paper bridge or its journal, and feeds no gate. Its only
  output is recognition events, written (when the flag is on) to a
  SEPARATE SQLite recognition journal.
* A spec whose status is not active (e.g. the source-faithful
  PLACEHOLDER) is refused at construction — an unapproved strategy
  cannot be recognized by accident.

Events (each carries the spec id/version, a ``RECOGNITION`` origin, and
a full evidence snapshot — range, the bars evaluated, and a rule-by-rule
evaluation list):

* ``SETUP_ARMED`` — boundary + confirmation passed; the structural stop
  is fixed at this moment, before any entry (spec Rule 6).
* ``SETUP_CONFIRMED`` — the entry trigger fired with timeframe
  agreement and the planned risk (computed from the spec's cap block)
  is within the cap. In shadow this confirms a *recognition*, never an
  order.
* ``WAIT`` — a rule failed at a decision point; the event names the
  failed rule's spec rule ID (a disciplined WAIT is successful
  rule-following, spec Rule 7).
* ``NO_SETUP`` — an explicit no-setup determination for a reviewed
  15-minute window, naming the first rule that failed.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, time as dt_time, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from .spec import ACTIVE_STATUSES, SpecError, load_spec, rule_by_kind, rule_id

#: Event kinds the recognizer may emit. Anything else is a defect.
EVENT_KINDS = ("SETUP_ARMED", "SETUP_CONFIRMED", "WAIT", "NO_SETUP")

#: Rule kinds this build of the engine implements. An ACTIVE spec naming
#: any other kind is refused at construction (fail closed); a non-active
#: spec is refused earlier, on status.
IMPLEMENTED_KINDS = (
    "range_establishment",
    "boundary_location",
    "engulfing_confirmation",
    "timeframe_agreement",
    "context_only",
    "risk_gate",
    "exit_and_journal",
)


def recognition_enabled() -> bool:
    """The Step 2 master flag. Default OFF (same parsing as shadow mode)."""
    return os.environ.get("RECOGNITION_SHADOW_ENABLED", "").strip().lower() in (
        "1", "true", "yes", "on")


def default_recognition_db_path() -> str:
    """The recognition journal's home: ``RECOGNITION_JOURNAL_DB`` env
    override, else a file of its own — always distinct from the paper
    bridge DB and from the Stage 1 shadow journal."""
    env = os.environ.get("RECOGNITION_JOURNAL_DB")
    if env:
        return env
    return str(Path("recognition_journal.db"))


# ---------------------------------------------------------------------------
# Bar helpers — recorded bars are plain dicts: {ts, open, high, low, close}.
# ``ts`` may be a datetime or an ISO-8601 string; all arithmetic is done
# in the spec's session timezone.
# ---------------------------------------------------------------------------

def _bar_ts(bar: Dict[str, Any]) -> datetime:
    ts = bar["ts"]
    if isinstance(ts, datetime):
        return ts
    return datetime.fromisoformat(str(ts))


def _aggregate(bars: Sequence[Dict[str, Any]], minutes: int,
               tz: ZoneInfo) -> List[Dict[str, Any]]:
    """Aggregate 1m bars into clock-aligned ``minutes`` buckets (ET wall
    clock, matching TradingView's session bucketing)."""
    buckets: Dict[datetime, Dict[str, Any]] = {}
    order: List[datetime] = []
    for bar in bars:
        ts = _bar_ts(bar).astimezone(tz)
        start = ts.replace(minute=(ts.minute // minutes) * minutes,
                           second=0, microsecond=0)
        b = buckets.get(start)
        if b is None:
            b = {"ts": start, "open": float(bar["open"]),
                 "high": float(bar["high"]), "low": float(bar["low"]),
                 "close": float(bar["close"])}
            buckets[start] = b
            order.append(start)
        else:
            b["high"] = max(b["high"], float(bar["high"]))
            b["low"] = min(b["low"], float(bar["low"]))
            b["close"] = float(bar["close"])
    return [buckets[s] for s in sorted(order)]


def _hhmm(value: Optional[str]) -> Optional[dt_time]:
    if value is None:
        return None
    hh, mm = value.split(":")
    return dt_time(int(hh), int(mm))


def _ema_series(values: Sequence[float], length: int) -> List[float]:
    """EMA with first-value seeding (the Pine ``ta.ema`` convention)."""
    if not values:
        return []
    k = 2.0 / (length + 1)
    out = [float(values[0])]
    for v in values[1:]:
        out.append(out[-1] + k * (float(v) - out[-1]))
    return out


class RecognitionEngine:
    """Deterministic Strategy B recognizer driven entirely by a spec.

    Construct with a loaded spec dict (or anything :func:`load_spec`
    accepts). Construction fails closed (SpecError) when the spec is
    not active or names a rule kind this build does not implement.
    """

    def __init__(self, spec: Any):
        self.spec = load_spec(spec)
        if self.spec["status"] not in ACTIVE_STATUSES:
            raise SpecError(
                f"spec {self.spec['spec_id']} v{self.spec['version']} has "
                f"status {self.spec['status']!r} — not active; the "
                "recognition engine refuses to run it")
        for rule in self.spec["rules"]:
            if rule["kind"] not in IMPLEMENTED_KINDS:
                raise SpecError(
                    f"rule {rule['id']}: kind {rule['kind']!r} is not "
                    "implemented by this build of the recognition engine")

        inst = self.spec["instrument"]
        self.tick_size = float(inst["tick_size"])
        self.tick_value = float(inst.get("tick_value_dollars")
                                or inst["tick_size"] * inst["dollars_per_point"])
        self.qty = inst["qty"]

        sess = self.spec["session"]
        self.tz = ZoneInfo(sess["timezone"])
        self.open_t = _hhmm(sess["open"])
        self.range_complete_t = _hhmm(sess.get("range_complete")) or self.open_t
        self.last_entry_t = _hhmm(sess.get("last_entry"))
        self.time_exit_t = _hhmm(sess.get("time_exit"))

        risk = self.spec["risk"]
        self.risk_cap = risk.get("max_planned_risk_dollars")
        self.est_fees = float(risk.get("est_fees_round_trip_dollars") or 0.0)
        self.est_slippage = float(risk.get("est_slippage_dollars") or 0.0)

        loc = rule_by_kind(self.spec, "boundary_location")["parameters"]
        self.zone_ticks = int(loc.get("zone_ticks", 0))
        conf = rule_by_kind(self.spec, "engulfing_confirmation")["parameters"]
        if conf.get("definition") != "strict_body_engulf":
            raise SpecError(
                "engulfing_confirmation definition "
                f"{conf.get('definition')!r} is not implemented")
        agree = rule_by_kind(self.spec, "timeframe_agreement")["parameters"]
        bias = agree.get("bias", {})
        if bias.get("definition") != "close_vs_ema21":
            raise SpecError(
                f"timeframe_agreement bias definition "
                f"{bias.get('definition')!r} is not implemented")
        self.bias_ema_length = int(bias.get("ema_length", 21))
        trigger = agree.get("trigger", {})
        if trigger.get("definition") != "first_close_back_inside":
            raise SpecError(
                f"timeframe_agreement trigger definition "
                f"{trigger.get('definition')!r} is not implemented")
        self.validity_bars = int(trigger.get("validity_bars_1m", 0))
        risk_rule = rule_by_kind(self.spec, "risk_gate")["parameters"]
        self.buffer_ticks = int(risk_rule.get("buffer_ticks", 0))
        rng = rule_by_kind(self.spec, "range_establishment")["parameters"]
        self.range_methods = list(rng.get("methods", []))

        # Rule IDs are resolved from the spec — never literals in logic.
        self.id_range = rule_id(self.spec, "range_establishment")
        self.id_location = rule_id(self.spec, "boundary_location")
        self.id_confirmation = rule_id(self.spec, "engulfing_confirmation")
        self.id_agreement = rule_id(self.spec, "timeframe_agreement")
        self.id_context = rule_id(self.spec, "context_only")
        self.id_risk = rule_id(self.spec, "risk_gate")
        self.id_exit = rule_id(self.spec, "exit_and_journal")

    # -- evidence plumbing -------------------------------------------------

    def _event(self, kind: str, ts: datetime, session_date: str,
               evaluations: List[Dict[str, Any]], **fields: Any) -> Dict[str, Any]:
        ev = {
            "event_id": uuid.uuid4().hex,
            "kind": kind,
            "origin": "RECOGNITION",
            "ts": ts.astimezone(self.tz).isoformat(),
            "session_date": session_date,
            "spec_id": self.spec["spec_id"],
            "spec_version": self.spec["version"],
            "rule_evaluations": evaluations,
        }
        ev.update(fields)
        return ev

    @staticmethod
    def _eval(rule_id_: str, passed: bool, detail: str) -> Dict[str, Any]:
        return {"rule_id": rule_id_, "passed": bool(passed), "detail": detail}

    @staticmethod
    def _bar_block(bar: Dict[str, Any]) -> Dict[str, Any]:
        return {"ts": bar["ts"].isoformat() if isinstance(bar["ts"], datetime)
                else str(bar["ts"]),
                "open": bar["open"], "high": bar["high"],
                "low": bar["low"], "close": bar["close"]}

    # -- main entry ---------------------------------------------------------

    def run_session(self, bars: Sequence[Dict[str, Any]],
                    supplied_range: Optional[Dict[str, float]] = None,
                    session_date: Optional[str] = None,
                    context: Optional[Dict[str, Any]] = None
                    ) -> List[Dict[str, Any]]:
        """Recognize one session from recorded 1m bars. Pure: no IO, no
        execution, no writes — returns the event list in time order.

        ``context`` (Lines + News step, Dec 5, 2026) is an optional,
        opaque evidence attachment — e.g. a LINES_COMPUTED record from
        :mod:`intelligence_layer.lines` and a NEWS_BRIEF record from
        :mod:`intelligence_layer.news_calendar`. When supplied, it
        rides UNCHANGED inside every emitted event under the
        ``context`` key. It is never read by the recognition logic:
        decisions in this step are identical with or without it."""
        bars = sorted(bars, key=_bar_ts)
        if not bars:
            return []
        bars = [dict(b, ts=_bar_ts(b).astimezone(self.tz)) for b in bars]
        bars = [b for b in bars
                if self.open_t <= b["ts"].time()
                and (self.time_exit_t is None or b["ts"].time() < self.time_exit_t)]
        if not bars:
            return []
        if session_date is None:
            session_date = bars[0]["ts"].date().isoformat()

        # --- Rule 1: range establishment ----------------------------------
        if supplied_range is not None:
            if "supplied" not in self.range_methods:
                raise SpecError("spec does not permit a supplied range")
            range_high = float(supplied_range["high"])
            range_low = float(supplied_range["low"])
            range_method = "supplied"
            # A supplied range pre-exists the session: every completed
            # 15m window is reviewable.
            first_reviewable_start = None
        else:
            if "opening_block" not in self.range_methods:
                raise SpecError(
                    "no supplied range and the spec permits no other "
                    "range method")
            block = [b for b in bars if b["ts"].time() < self.range_complete_t]
            if not block:
                return []
            range_high = max(b["high"] for b in block)
            range_low = min(b["low"] for b in block)
            range_method = "opening_block"
            # The opening block IS the range; it is the engulfing prior
            # for the first reviewed window, never a candidate itself.
            first_reviewable_start = block[-1]["ts"].replace(
                minute=(block[-1]["ts"].minute // 15) * 15,
                second=0, microsecond=0) + timedelta(minutes=15)
        if not range_high > range_low:
            return []
        range_block = {"high": range_high, "low": range_low,
                       "method": range_method}
        zone = self.zone_ticks * self.tick_size

        bars15 = _aggregate(bars, 15, self.tz)
        bars5 = _aggregate(bars, 5, self.tz)
        ema5 = _ema_series([b["close"] for b in bars5], self.bias_ema_length)
        ema5_by_start = {b["ts"]: e for b, e in zip(bars5, ema5)}

        def bias_at(t: datetime) -> Optional[str]:
            """Bias from the last 5m bar completed at or before ``t``
            (the Pine ``[1]`` convention)."""
            done = [b for b in bars5 if b["ts"] + timedelta(minutes=5) <= t]
            if not done:
                return None
            last = done[-1]
            ema = ema5_by_start[last["ts"]]
            if last["close"] > ema:
                return "long"
            if last["close"] < ema:
                return "short"
            return None

        events: List[Dict[str, Any]] = []
        armed: Optional[Dict[str, Any]] = None  # side, stop, arm_ts, arm_index

        def evaluate_trigger(idx: int) -> Optional[Dict[str, Any]]:
            """Evaluate the 1m trigger on bars[idx] while armed. Returns
            an event or None (no trigger shape on this bar)."""
            bar = bars[idx]
            side = armed["side"]
            if side == "long":
                shape = bar["close"] >= range_low and bar["close"] > bar["open"]
            else:
                shape = bar["close"] <= range_high and bar["close"] < bar["open"]
            if not shape:
                return None
            bias = bias_at(bar["ts"])
            evals = [
                self._eval(self.id_range, True,
                           f"range {range_low}–{range_high} ({range_method})"),
                self._eval(self.id_location, True,
                           f"setup armed at the {'lower' if side == 'long' else 'upper'} boundary"),
                self._eval(self.id_confirmation, True,
                           "engulfing confirmation already established at arming"),
            ]
            if bias != side:
                evals.append(self._eval(
                    self.id_agreement, False,
                    f"5m bias is {bias!r}, setup needs {side!r} — conflict = WAIT"))
                return self._event(
                    "WAIT", bar["ts"], session_date, evals,
                    failed_rule_id=self.id_agreement, side=side,
                    range=range_block, trigger_bar=self._bar_block(bar),
                    bias=bias)
            entry = float(bar["close"])
            stop = float(armed["stop"])
            target = range_high if side == "long" else range_low
            stop_ticks = round(abs(entry - stop) / self.tick_size)
            planned_total = round(stop_ticks * self.tick_value
                                  + self.est_fees + self.est_slippage, 2)
            planned = {"stop_ticks": stop_ticks,
                       "stop_dollars": round(stop_ticks * self.tick_value, 2),
                       "est_fees": self.est_fees,
                       "est_slippage": self.est_slippage,
                       "total": planned_total,
                       "cap_dollars": self.risk_cap}
            bracket_ok = (stop < entry < target) if side == "long" \
                else (target < entry < stop)
            if not bracket_ok or (self.risk_cap is not None
                                  and planned_total > self.risk_cap):
                detail = (f"planned risk ${planned_total:.2f} exceeds cap "
                          f"${self.risk_cap:.2f}" if self.risk_cap is not None
                          and planned_total > self.risk_cap
                          else "bracket geometry invalid (stop/target on "
                               "the wrong side of entry)")
                evals.append(self._eval(self.id_agreement, True,
                                        f"5m bias agrees ({side})"))
                evals.append(self._eval(self.id_risk, False, detail))
                return self._event(
                    "WAIT", bar["ts"], session_date, evals,
                    failed_rule_id=self.id_risk, side=side,
                    range=range_block, trigger_bar=self._bar_block(bar),
                    entry=entry, stop=stop, target=target,
                    planned_risk=planned)
            evals.append(self._eval(self.id_agreement, True,
                                    f"5m bias agrees ({side}); 1m trigger fired"))
            evals.append(self._eval(
                self.id_risk, True,
                f"planned risk ${planned_total:.2f} within cap "
                f"${self.risk_cap:.2f}" if self.risk_cap is not None
                else f"planned risk ${planned_total:.2f}; spec sets no cap"))
            evals.append(self._eval(
                self.id_exit, True,
                "exits fixed before entry: structural stop, opposite-"
                "boundary target, session time exit"))
            return self._event(
                "SETUP_CONFIRMED", bar["ts"], session_date, evals,
                side=side, range=range_block,
                trigger_bar=self._bar_block(bar), entry=entry, stop=stop,
                target=target, qty=self.qty, planned_risk=planned)

        # --- Rules 2+3: review each completed 15m window -------------------
        for w, cur in enumerate(bars15):
            window_end = cur["ts"] + timedelta(minutes=15)
            if first_reviewable_start is not None \
                    and cur["ts"] < first_reviewable_start:
                continue
            prior = bars15[w - 1] if w > 0 else None
            if prior is None:
                continue

            bull = (prior["close"] < prior["open"] and cur["close"] > cur["open"]
                    and cur["open"] <= prior["close"]
                    and cur["close"] >= prior["open"])
            bear = (prior["close"] > prior["open"] and cur["close"] < cur["open"]
                    and cur["open"] >= prior["close"]
                    and cur["close"] <= prior["open"])
            reach_long = cur["low"] <= range_low + zone
            reach_short = cur["high"] >= range_high - zone

            arm_side = None
            if bull and reach_long:
                arm_side = "long"
            elif bear and reach_short:
                arm_side = "short"

            if arm_side is not None:
                stop = (cur["low"] - self.buffer_ticks * self.tick_size
                        if arm_side == "long"
                        else cur["high"] + self.buffer_ticks * self.tick_size)
                evals = [
                    self._eval(self.id_range, True,
                               f"range {range_low}–{range_high} ({range_method})"),
                    self._eval(self.id_location, True,
                               f"confirmation bar reached the "
                               f"{'lower' if arm_side == 'long' else 'upper'} boundary"),
                    self._eval(self.id_confirmation, True,
                               f"{'bullish' if arm_side == 'long' else 'bearish'} "
                               "strict body engulf on the completed 15m bar"),
                    self._eval(self.id_risk, True,
                               f"structural stop fixed before entry at {stop}"),
                ]
                events.append(self._event(
                    "SETUP_ARMED", window_end, session_date, evals,
                    side=arm_side, range=range_block,
                    confirmation_bar=self._bar_block(cur),
                    prior_bar=self._bar_block(prior), stop=stop))
                # The arming bar is the first 1m bar of the next window.
                arm_idx = next((i for i, b in enumerate(bars)
                                if b["ts"] >= window_end), None)
                armed = {"side": arm_side, "stop": stop,
                         "arm_index": arm_idx}
                if arm_idx is None:
                    armed = None
                    continue
                # Trigger evaluation over the validity window (mirrors
                # the Pine build: offsets 0..validity_bars from the
                # arming bar; a fresh arm supersedes on the next window).
                idx = arm_idx
                expired = True
                while idx < len(bars) and idx - arm_idx <= self.validity_bars:
                    bar = bars[idx]
                    if self.last_entry_t is not None \
                            and not (bar["ts"].time() < self.last_entry_t):
                        break
                    ev = evaluate_trigger(idx)
                    if ev is not None:
                        events.append(ev)
                        if ev["kind"] == "SETUP_CONFIRMED":
                            expired = False
                            armed = None
                            break
                        if ev["failed_rule_id"] == self.id_risk:
                            expired = False
                            armed = None
                            break
                        # A bias-conflict WAIT leaves the setup armed;
                        # keep scanning the remaining validity window.
                    idx += 1
                if armed is not None and expired:
                    evals = [
                        self._eval(self.id_agreement, False,
                                   "no 1m trigger with timeframe agreement "
                                   "inside the validity window"),
                    ]
                    events.append(self._event(
                        "WAIT", bars[min(idx, len(bars) - 1)]["ts"],
                        session_date, evals,
                        failed_rule_id=self.id_agreement, side=arm_side,
                        range=range_block,
                        detail="trigger_validity_expired"))
                    armed = None
                continue

            if armed is not None:
                # A non-qualifying window while armed changes nothing
                # (a fresh qualifying window would have re-armed above).
                continue

            # NO_SETUP for this reviewed window — name the first failure.
            evals = [self._eval(self.id_range, True,
                                f"range {range_low}–{range_high} ({range_method})")]
            if not (reach_long or reach_short):
                evals.append(self._eval(
                    self.id_location, False,
                    "confirmation bar never reached either boundary — "
                    "mid-range is NO_SETUP"))
                failed = self.id_location
            else:
                evals.append(self._eval(self.id_location, True,
                                        "boundary reached"))
                evals.append(self._eval(
                    self.id_confirmation, False,
                    "no strict body engulf at the boundary on the "
                    "completed 15m bar"))
                failed = self.id_confirmation
            events.append(self._event(
                "NO_SETUP", window_end, session_date, evals,
                failed_rule_id=failed, range=range_block,
                bar_15m=self._bar_block(cur),
                prior_bar_15m=self._bar_block(prior)))

        if context is not None:
            for ev in events:
                ev["context"] = context
        return events


# ---------------------------------------------------------------------------
# Shadow journal — a SEPARATE append-only SQLite store, on the discipline
# of shadow_mode.py: constructed only when the flag is on, a different
# file from every other journal, and a failure here can never reach the
# paper system (this module holds no reference to it).
# ---------------------------------------------------------------------------

class RecognitionShadowStore:
    """Append-only SQLite store for recognition events."""

    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS recognition_events ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " event_id TEXT UNIQUE NOT NULL,"
            " ts TEXT NOT NULL,"
            " kind TEXT NOT NULL,"
            " session_date TEXT,"
            " spec_id TEXT,"
            " spec_version TEXT,"
            " payload TEXT NOT NULL)")
        self._conn.commit()

    def append(self, event: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO recognition_events"
                " (event_id, ts, kind, session_date, spec_id, spec_version,"
                "  payload) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (event["event_id"], event["ts"], event["kind"],
                 event.get("session_date"), event.get("spec_id"),
                 event.get("spec_version"), json.dumps(event, sort_keys=True)))
            self._conn.commit()
        return event

    def events(self, session_date: Optional[str] = None) -> List[Dict[str, Any]]:
        q = "SELECT payload FROM recognition_events"
        args: Tuple[Any, ...] = ()
        if session_date is not None:
            q += " WHERE session_date = ?"
            args = (session_date,)
        q += " ORDER BY id"
        with self._lock:
            rows = self._conn.execute(q, args).fetchall()
        return [json.loads(r[0]) for r in rows]

    def count(self) -> int:
        with self._lock:
            return int(self._conn.execute(
                "SELECT COUNT(*) FROM recognition_events").fetchone()[0])

    def close(self) -> None:
        with self._lock:
            self._conn.close()


def open_shadow_store(path: Optional[str] = None) -> Optional[RecognitionShadowStore]:
    """Construct the shadow store — ONLY when the flag is on. With the
    flag off this returns None and no file is created."""
    if not recognition_enabled():
        return None
    return RecognitionShadowStore(path or default_recognition_db_path())


class ShadowRecognitionRunner:
    """Runs the engine and journals every event to the shadow store."""

    def __init__(self, spec: Any, store: RecognitionShadowStore):
        self.engine = RecognitionEngine(spec)
        self.store = store

    def run_session(self, bars: Sequence[Dict[str, Any]],
                    supplied_range: Optional[Dict[str, float]] = None,
                    session_date: Optional[str] = None,
                    context: Optional[Dict[str, Any]] = None
                    ) -> List[Dict[str, Any]]:
        events = self.engine.run_session(bars, supplied_range,
                                         session_date, context)
        for ev in events:
            self.store.append(ev)
        return events


def run_shadow_session(spec: Any, bars: Sequence[Dict[str, Any]],
                       supplied_range: Optional[Dict[str, float]] = None,
                       session_date: Optional[str] = None,
                       store_path: Optional[str] = None,
                       context: Optional[Dict[str, Any]] = None
                       ) -> List[Dict[str, Any]]:
    """The Step 2 public entry point. Flag OFF (default): returns no
    events, constructs no store, creates no file — zero behavior change.
    Flag ON: recognizes and journals to the shadow store only."""
    store = open_shadow_store(store_path)
    if store is None:
        return []
    try:
        runner = ShadowRecognitionRunner(spec, store)
        return runner.run_session(bars, supplied_range, session_date,
                                  context)
    finally:
        store.close()
