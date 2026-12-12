"""Option 3 three-scenario hypothetical tracker (Intelligence Layer
Stage 4 — founder decision Dec 8, 2026: Option 3).

The founder chose Option 3 for the BigTrades three-scenario question:
**track all three scenarios hypothetically and learn** — Conservative,
Standard, and Early are evaluated in parallel against the same
session, each producing its own hypothetical record. No scenario is
chosen, none is preferred, and **no scenario executes**: this module
is structurally incapable of reaching the paper bridge or any
execution path. It imports only the spec loader and the recognition
engine's pure bar helpers; it opens no store, writes no journal, and
places no order. Its only output is hypothetical A3-envelope records,
returned to the caller.

Scenario definitions — provenance stated plainly: the three scenarios
come from Zelator's BigTrades proposal (relayed, not adopted spec).
The adopted documents name the scenarios and the Option 1/2/3 choice
(eight-agent spec A7.1; 9+9 D3.3) but pin no mechanics. The mechanics
below are the proposal's one-line definitions as recorded in the
project record, implemented as PROPOSED interpretations and labeled
as such in every record:

* **CONSERVATIVE** — full Strategy B v1.0 confirmation. Anchor: the
  recognition engine's ``SETUP_CONFIRMED`` event (range + boundary +
  engulfing + timeframe agreement + risk gate all passed). Entry,
  stop, and target are the event's own; the target is the opposite
  15m range boundary, as v1.0 fixes it. The hypothetical outcome is
  what the confirmed setup would have done on the subsequent bars.
* **STANDARD** — engulfing close + 5m bias + 1m trigger, WITHOUT the
  risk gate. Anchor: the engine's ``SETUP_ARMED`` event; the tracker
  then scans the spec's validity window for the first 1m bar with the
  trigger shape whose 5m bias agrees (a bias conflict keeps the scan
  going, exactly as the engine's trigger path does). Standard can
  therefore record a hypothetical entry where Conservative records
  none — e.g. where the engine WAITed on the risk cap. That
  difference is the learning signal Option 3 exists to collect.
* **EARLY** — bubble + level rejection, exit on failure. Anchor: an
  A5 bubble record (any size class) on a 15m bar whose candle record
  shows a boundary rejection (reach + close back inside). Entry is
  the 15m bar's close; the stop sits one buffer tick beyond the
  rejection extreme (mirroring the engine's structural-stop
  convention — PROPOSED for this scenario); the target is the
  opposite range boundary; and the position exits on failure — the
  first subsequent 1m close back outside the rejected boundary — if
  that comes before stop or target. **Early departs from Strategy B
  v1.0 by design** (v1.0 requires engulfing confirmation; Early
  enters without it). Every Early record is labeled, in its
  observation block and its uncertainty field, with the label held
  in ``EARLY_LABEL``: HYPOTHETICAL — NOT STRATEGY B v1.0.

Outcome walking (all scenarios, PROPOSED conventions, labeled in
every record): bars after the entry bar are walked in order; a bar
that touches both stop and target resolves to the STOP (the
conservative reading); the failure exit is a close-based check made
after the touch checks on the same bar; if neither stop nor target
is reached, the position exits at the session's last bar close
(TIME_EXIT, mirroring the paper profile's 16:00 ET time exit).
Outcomes are reported gross and net of the spec's estimated fees and
slippage, so hypothetical results are comparable with the engine's
planned-risk math. They are hypothetical arithmetic on recorded
bars — not trades, not performance claims.

Data gaps, stated not smoothed: Early's bubble input is the A5
classifier's bar-volume proxy under PROPOSED thresholds — not the
BigTrades study's prints (no study ingestion path exists, contract
OI-11) — and its level is the recognition range block, the only
named range object the session carries (contract 6.2).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence
from zoneinfo import ZoneInfo

from . import recognition as rec
from .spec import load_spec, rule_by_kind

TRACKER_VERSION = "scenario-tracker-0.1"
AGENT_ID = "A5"
EARLY_LABEL = "HYPOTHETICAL \u2014 NOT STRATEGY B v1.0"
SCENARIOS = ("CONSERVATIVE", "STANDARD", "EARLY")

_ET = ZoneInfo("America/New_York")


def _bar_ts(bar: Dict[str, Any]) -> datetime:
    ts = bar["ts"]
    if isinstance(ts, datetime):
        return ts
    return datetime.fromisoformat(str(ts))


def _parse_ts(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


class ScenarioTracker:
    """Pure hypothetical tracker: (recognition events, A5 records,
    session bars, spec) -> hypothetical records. No IO, no store,
    no execution surface of any kind."""

    def __init__(self, spec: Any):
        self.spec = load_spec(spec)
        inst = self.spec["instrument"]
        self.tick_size = float(inst["tick_size"])
        self.dollars_per_point = float(inst["dollars_per_point"])
        self.qty = inst["qty"]
        sess = self.spec["session"]
        self.tz = ZoneInfo(sess["timezone"])
        from datetime import time as dt_time

        def _hhmm(v):
            if v is None:
                return None
            hh, mm = v.split(":")
            return dt_time(int(hh), int(mm))

        self.last_entry_t = _hhmm(sess.get("last_entry"))
        risk = self.spec["risk"]
        self.est_fees = float(risk.get("est_fees_round_trip_dollars") or 0.0)
        self.est_slippage = float(risk.get("est_slippage_dollars") or 0.0)
        agree = rule_by_kind(self.spec, "timeframe_agreement")["parameters"]
        self.bias_ema_length = int(agree.get("bias", {}).get("ema_length", 21))
        self.validity_bars = int(agree.get("trigger", {})
                                 .get("validity_bars_1m", 0))
        risk_rule = rule_by_kind(self.spec, "risk_gate")["parameters"]
        self.buffer_ticks = int(risk_rule.get("buffer_ticks", 0))

    # -- shared helpers -------------------------------------------------------

    def _bias_fn(self, bars1m):
        """The engine's 5m EMA21 bias, recomputed identically
        (recognition.run_session's bias_at): the last 5m bar
        completed at or before the instant. Lowercase side names, as
        the engine uses them."""
        bars5 = rec._aggregate(bars1m, 5, self.tz)
        ema = rec._ema_series([b["close"] for b in bars5],
                              self.bias_ema_length)
        ema_by_start = {b["ts"]: e for b, e in zip(bars5, ema)}

        def bias_at(t: datetime) -> Optional[str]:
            done = [b for b in bars5
                    if b["ts"] + timedelta(minutes=5) <= t]
            if not done:
                return None
            last = done[-1]
            e = ema_by_start[last["ts"]]
            if last["close"] > e:
                return "long"
            if last["close"] < e:
                return "short"
            return None

        return bias_at

    def _walk(self, bars, start_idx, side, entry, stop, target,
              failure_boundary=None):
        """Walk bars[start_idx:] for the hypothetical exit. Returns
        (exit_price, exit_reason, exit_bar_start). Same-bar
        stop+target resolves to the stop (PROPOSED conservative
        convention); the failure exit is close-based and checked
        after the touch checks on the same bar."""
        for j in range(start_idx, len(bars)):
            bar = bars[j]
            if side == "long":
                stop_hit = bar["low"] <= stop
                target_hit = bar["high"] >= target
            else:
                stop_hit = bar["high"] >= stop
                target_hit = bar["low"] <= target
            if stop_hit:
                return stop, "STOP", bar["ts"]
            if target_hit:
                return target, "TARGET", bar["ts"]
            if failure_boundary is not None:
                if side == "long" and bar["close"] < failure_boundary:
                    return bar["close"], "FAILURE_EXIT", bar["ts"]
                if side == "short" and bar["close"] > failure_boundary:
                    return bar["close"], "FAILURE_EXIT", bar["ts"]
        last_close = bars[-1]["close"] if bars else entry
        last_ts = bars[-1]["ts"] if bars else None
        return last_close, "TIME_EXIT", last_ts

    def _outcome(self, side, entry, exit_price):
        direction = 1 if side == "long" else -1
        points = round((exit_price - entry) * direction, 4)
        gross = round(points * self.dollars_per_point * self.qty, 2)
        net = round(gross - self.est_fees - self.est_slippage, 2)
        return {"points": points, "gross_dollars": gross,
                "est_fees": self.est_fees,
                "est_slippage": self.est_slippage,
                "net_dollars": net}

    def _record(self, *, scenario, classification, session_date,
                anchor_bar_start, decision_ts, observation, evidence_refs,
                confidence, confidence_basis, uncertainty,
                instrument="MNQ",
                data_source="dashboard feed (Yahoo NQ=F)",
                data_label="DELAYED-ESTIMATE"):
        unc = ["hypothetical paper tracking only (founder Option 3, "
               "Dec 8, 2026) — no order was placed, no bridge or "
               "execution path was touched, and this record grants "
               "no trade permission",
               "scenario mechanics are PROPOSED interpretations of "
               "the relayed BigTrades proposal; the adopted spec "
               "names the scenarios but pins no mechanics"]
        unc.extend(uncertainty)
        return {
            "agent_id": AGENT_ID,
            "component": "scenario_tracker",
            "scenario": scenario,
            "timestamp_et": decision_ts.astimezone(_ET).isoformat()
            if decision_ts else None,
            "timestamp_utc": decision_ts.astimezone(timezone.utc).isoformat()
            if decision_ts else None,
            "bar_start_et": anchor_bar_start.astimezone(_ET).isoformat()
            if anchor_bar_start else None,
            "decision_ts_et": decision_ts.astimezone(_ET).isoformat()
            if decision_ts else None,
            "session_date": session_date,
            "instrument": instrument,
            "timeframe": "1m",
            "data_source": data_source,
            "data_label": data_label,
            "observation": observation,
            "classification": classification,
            "evidence_refs": evidence_refs,
            "confidence": confidence,
            "confidence_basis": confidence_basis,
            "uncertainty": unc,
            "disagreements": [],
            "status_rung": "BUILT",
            "provenance": {
                "source_feed": data_source,
                "engine_version": {"tracker": TRACKER_VERSION,
                                   "spec_id": self.spec["spec_id"],
                                   "spec_version": self.spec["version"]},
                "session_basis": "SPEC_SESSION",
            },
        }

    # -- scenarios --------------------------------------------------------------

    def _conservative(self, events, bars, index_by_ts, session_date):
        records = []
        for ev in events:
            if ev.get("kind") != "SETUP_CONFIRMED":
                continue
            side = ev["side"]
            entry = float(ev["entry"])
            trig_ts = _parse_ts(ev["trigger_bar"]["ts"])
            idx = index_by_ts.get(trig_ts)
            start = (idx + 1) if idx is not None else len(bars)
            exit_price, reason, exit_ts = self._walk(
                bars, start, side, entry, float(ev["stop"]),
                float(ev["target"]))
            obs = {"scenario": "CONSERVATIVE",
                   "anchor_event_kind": "SETUP_CONFIRMED",
                   "side": side, "entry": entry,
                   "stop": float(ev["stop"]), "target": float(ev["target"]),
                   "exit": exit_price, "exit_reason": reason,
                   "exit_bar_start_et": exit_ts.astimezone(_ET).isoformat()
                   if exit_ts else None}
            obs.update(self._outcome(side, entry, exit_price))
            records.append(self._record(
                scenario="CONSERVATIVE",
                classification="HYPOTHETICAL_CONSERVATIVE",
                session_date=session_date, anchor_bar_start=trig_ts,
                decision_ts=trig_ts + timedelta(minutes=1),
                observation=obs,
                evidence_refs=[{"event_kind": "SETUP_CONFIRMED",
                                "event_ts": ev.get("ts"),
                                "trigger_bar": ev.get("trigger_bar")}],
                confidence=0.70,
                confidence_basis=(
                    "hypothetical outcome arithmetic on the recorded "
                    "bars from the engine's own confirmed setup; no "
                    "execution occurred"),
                uncertainty=[]))
        return records

    def _standard(self, events, bars, index_by_ts, bias_at, session_date):
        records = []
        for ev in events:
            if ev.get("kind") != "SETUP_ARMED":
                continue
            side = ev["side"]
            stop = float(ev["stop"])
            rng = ev["range"]
            target = float(rng["high"]) if side == "long" \
                else float(rng["low"])
            arm_ts = _parse_ts(ev["ts"])  # armed events stamp window end
            arm_idx = next((i for i, b in enumerate(bars)
                            if b["ts"] >= arm_ts), None)
            entry = None
            entry_idx = None
            if arm_idx is not None:
                idx = arm_idx
                while idx < len(bars) and idx - arm_idx <= self.validity_bars:
                    bar = bars[idx]
                    if self.last_entry_t is not None \
                            and not (bar["ts"].time() < self.last_entry_t):
                        break
                    if side == "long":
                        shape = bar["close"] >= float(rng["low"]) \
                            and bar["close"] > bar["open"]
                    else:
                        shape = bar["close"] <= float(rng["high"]) \
                            and bar["close"] < bar["open"]
                    if shape and bias_at(bar["ts"]) == side:
                        entry = float(bar["close"])
                        entry_idx = idx
                        break
                    idx += 1
            if entry is None:
                obs = {"scenario": "STANDARD",
                       "anchor_event_kind": "SETUP_ARMED",
                       "side": side, "entry": None, "stop": stop,
                       "target": target, "exit": None,
                       "exit_reason": "NO_TRIGGER",
                       "points": None, "gross_dollars": None,
                       "net_dollars": None,
                       "risk_gate_applied": False}
                records.append(self._record(
                    scenario="STANDARD",
                    classification="HYPOTHETICAL_STANDARD",
                    session_date=session_date, anchor_bar_start=arm_ts,
                    decision_ts=arm_ts, observation=obs,
                    evidence_refs=[{"event_kind": "SETUP_ARMED",
                                    "event_ts": ev.get("ts")}],
                    confidence=0.70,
                    confidence_basis=(
                        "factual non-entry: no 1m trigger with 5m bias "
                        "agreement inside the spec validity window"),
                    uncertainty=[]))
                continue
            exit_price, reason, exit_ts = self._walk(
                bars, entry_idx + 1, side, entry, stop, target)
            obs = {"scenario": "STANDARD",
                   "anchor_event_kind": "SETUP_ARMED",
                   "side": side, "entry": entry, "stop": stop,
                   "target": target, "exit": exit_price,
                   "exit_reason": reason,
                   "exit_bar_start_et": exit_ts.astimezone(_ET).isoformat()
                   if exit_ts else None,
                   "risk_gate_applied": False}
            obs.update(self._outcome(side, entry, exit_price))
            records.append(self._record(
                scenario="STANDARD",
                classification="HYPOTHETICAL_STANDARD",
                session_date=session_date,
                anchor_bar_start=bars[entry_idx]["ts"],
                decision_ts=bars[entry_idx]["ts"] + timedelta(minutes=1),
                observation=obs,
                evidence_refs=[{"event_kind": "SETUP_ARMED",
                                "event_ts": ev.get("ts"),
                                "trigger_bar_start_et":
                                    bars[entry_idx]["ts"]
                                    .astimezone(_ET).isoformat()}],
                confidence=0.70,
                confidence_basis=(
                    "hypothetical outcome arithmetic on the recorded "
                    "bars; entry reconstructed from the armed setup "
                    "without the risk gate, by the scenario's "
                    "definition; no execution occurred"),
                uncertainty=[]))
        return records

    def _early(self, bubble_records, candle_records, bars, session_date):
        records = []
        candles = {}
        for r in candle_records:
            if r.get("timeframe") == "15m":
                candles[r["bar_start_et"]] = r
        for b in bubble_records:
            if b.get("timeframe") != "15m":
                continue
            candle = candles.get(b["bar_start_et"])
            if candle is None:
                continue
            rejection = candle["observation"].get("rejection")
            range_block = candle["observation"].get("range")
            if not rejection or not range_block:
                continue
            host = candle["observation"]["bar"]
            host_start = _parse_ts(host["bar_start_et"])
            if self.last_entry_t is not None \
                    and not (host_start.time() < self.last_entry_t):
                continue
            side = rejection["side"]
            entry = float(host["close"])
            buffer_pts = self.buffer_ticks * self.tick_size
            if side == "long":
                stop = float(host["low"]) - buffer_pts
                target = float(range_block["high"])
            else:
                stop = float(host["high"]) + buffer_pts
                target = float(range_block["low"])
            entry_instant = host_start + timedelta(minutes=15)
            start = next((i for i, bar in enumerate(bars)
                          if bar["ts"] >= entry_instant), len(bars))
            exit_price, reason, exit_ts = self._walk(
                bars, start, side, entry, stop, target,
                failure_boundary=float(rejection["level"]))
            obs = {"scenario": "EARLY",
                   "label": EARLY_LABEL,
                   "strategy_b_v1_0": False,
                   "anchor": "bubble + level rejection (15m)",
                   "bubble_size_class":
                       b["observation"].get("size_class"),
                   "bubble_side": b["observation"].get("side"),
                   "rejection_level": rejection["level"],
                   "rejection_level_identity":
                       rejection["level_identity"],
                   "side": side, "entry": entry, "stop": stop,
                   "target": target, "exit": exit_price,
                   "exit_reason": reason,
                   "exit_bar_start_et": exit_ts.astimezone(_ET).isoformat()
                   if exit_ts else None}
            obs.update(self._outcome(side, entry, exit_price))
            records.append(self._record(
                scenario="EARLY",
                classification="HYPOTHETICAL_EARLY",
                session_date=session_date, anchor_bar_start=host_start,
                decision_ts=entry_instant, observation=obs,
                evidence_refs=[
                    {"bubble_bar_start_et": b["bar_start_et"],
                     "bubble_classification": b["classification"]},
                    {"candle_bar_start_et": candle["bar_start_et"],
                     "candle_classification": candle["classification"]}],
                confidence=0.50,
                confidence_basis=(
                    "hypothetical outcome arithmetic resting on the "
                    "A5 bar-volume bubble proxy under PROPOSED "
                    "thresholds — capped at 0.50 per contract 5.3"),
                uncertainty=[
                    EARLY_LABEL,
                    "Early's bubble input is the classifier's "
                    "bar-volume proxy, not the BigTrades study's "
                    "prints (no study ingestion path exists — "
                    "contract OI-11); its level is the recognition "
                    "range block",
                ]))
        return records

    # -- main entry -----------------------------------------------------------

    def track_session(self, events: Sequence[Dict[str, Any]],
                      bars: Sequence[Dict[str, Any]],
                      a5_records: Sequence[Dict[str, Any]] = (),
                      session_date: Optional[str] = None
                      ) -> List[Dict[str, Any]]:
        """Track all three scenarios over one session, in parallel.
        ``events``: recognition engine events. ``bars``: the session's
        recorded 1m bars. ``a5_records``: A5 classifier records (bubble
        + candle) for the same session — Early anchors from them.
        Returns Conservative records, then Standard, then Early —
        one independent hypothetical record per anchor per scenario.
        Pure: writes nothing, executes nothing."""
        bars = sorted((dict(b, ts=_bar_ts(b).astimezone(self.tz))
                       for b in bars), key=lambda b: b["ts"])
        if session_date is None:
            if events:
                session_date = events[0].get("session_date")
            elif bars:
                session_date = bars[0]["ts"].date().isoformat()
        index_by_ts = {b["ts"]: i for i, b in enumerate(bars)}
        bias_at = self._bias_fn(bars)
        bubble_records = [r for r in a5_records
                          if r.get("provenance", {})
                          .get("threshold_table_version")]
        candle_records = [r for r in a5_records
                          if r.get("timeframe") == "15m"
                          and "measurements" in r.get("observation", {})]
        records = []
        records += self._conservative(events, bars, index_by_ts,
                                      session_date)
        records += self._standard(events, bars, index_by_ts, bias_at,
                                  session_date)
        records += self._early(bubble_records, candle_records, bars,
                               session_date)
        return records


def track_session(spec: Any, events: Sequence[Dict[str, Any]],
                  bars: Sequence[Dict[str, Any]],
                  a5_records: Sequence[Dict[str, Any]] = (),
                  session_date: Optional[str] = None
                  ) -> List[Dict[str, Any]]:
    """One-shot convenience wrapper around :class:`ScenarioTracker`."""
    return ScenarioTracker(spec).track_session(events, bars, a5_records,
                                               session_date)
