"""A5 — Volume & Candle classification (Intelligence Layer Stage 4).

The interface contract (FOOTPRINT-VOLCANDLE-INTERFACE-CONTRACT-
2026-12-08) established the gap this module fills: the deployed
recognition engine is a Strategy B *setup* recognizer — it classifies
no volume bubbles and no candle sizes, and (until the Stage 4
adaptation change) its input bars carried no volume at all (contract
OI-2). This module is the missing classification component:

* **Bubble classification** — per bar, per timeframe (1m and 15m):
  size class (``SMALL`` / ``MEDIUM`` / ``LARGE``, the only volume
  classes that exist — SPEC §A5), side, consecutive same-side count,
  and the SPEC §A5 borderline rule (near a threshold boundary, both
  classes are named; a class is never forced).
* **Candle classification** — per completed 15m bar: the engine's own
  constructs (strict body engulf, boundary reach against the named
  range block, 5m EMA21 bias) plus the body/wick measurements SPEC
  §A5 requires on every A5 candle record, and boundary rejection
  (reach + close back inside, with the wick that reached the level).

Every record is emitted in the shared A3 evidence envelope (contract
§1.1) with the provenance block of §5. Identity is content, per §6.4:
(session_date, bar_start_et, timeframe, classification) — no per-run
uuids, so re-running the same bars reproduces the same records.

Threshold honesty (contract §3.3 / OI-3): NO numeric bubble threshold
table exists in the adopted spec, the spec-as-data, or any code. The
table this module loads by default
(``volcandle_thresholds.json``, version ``PROPOSED-0.1``) is a builder
PROPOSAL — every value in it is labeled PROPOSED and awaits
founder/Zelator ratification. It is not founder-approved spec data
and it is not the TradingView BigTrades & Absorption study's settings;
every bubble record cites the table version and repeats the PROPOSED
status in its ``uncertainty`` field.

Volume honesty (contract §3.4): the bars this classifier reads in
production are the dashboard feed's bars — delayed ~10 minutes, and
the volume is **E-mini NQ volume, not MNQ volume**. Bubble ``side``
is derived from the bar by ESTIMATOR_CLOSE_POSITION_V1 (contract
§3.5) — an estimate, never an exchange bid/ask split and never the
study's printed side. Bars without volume produce no bubble records
at all: volume is never fabricated.

Standing rule (SPEC §A5): a bubble is CONFIRMATION, never an
independent entry signal — LEVEL → REJECTION → ENGULFING →
CONFIRMATION → BUBBLE. This module classifies; it creates no setup,
grants no trade permission, calls no order path, writes nothing to
the paper bridge or its journal, and imports nothing from the paper
path. It is a pure function of (bars, spec, threshold table).
"""

from __future__ import annotations

import json
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
from zoneinfo import ZoneInfo

from . import recognition as rec
from .spec import rule_by_kind

CLASSIFIER_VERSION = "volcandle-0.1"
AGENT_ID = "A5"
ESTIMATOR_NAME = "ESTIMATOR_CLOSE_POSITION_V1"
DEFAULT_TABLE_FILE = "volcandle_thresholds.json"

_ET = ZoneInfo("America/New_York")

# Provenance defaults: the dashboard feed, per contract section 5.1.
DEFAULT_DATA_SOURCE = "dashboard feed (Yahoo NQ=F)"
DEFAULT_DATA_LABEL = "DELAYED-ESTIMATE"

_EMINI_VOLUME_NOTE = "volume is E-mini NQ volume, not MNQ volume"
_ESTIMATOR_NOTE = ("buy/sell split is the ESTIMATOR_CLOSE_POSITION_V1 "
                   "estimate, not exchange-reported bid/ask and not the "
                   "BigTrades study's printed side")


# ---------------------------------------------------------------------------
# Threshold table (OI-3) — PROPOSED values only, always labeled as such.
# ---------------------------------------------------------------------------

def load_threshold_table(source: Any = None) -> Dict[str, Any]:
    """Load and minimally validate a bubble threshold table.

    ``source``: None → the bundled PROPOSED table; a dict → used
    verbatim (tests); a path → read as JSON. A table without an
    explicit ``status`` and ``version`` is refused: an unlabeled
    table must never classify silently."""
    if source is None:
        path = Path(__file__).with_name(DEFAULT_TABLE_FILE)
        table = json.loads(path.read_text())
    elif isinstance(source, dict):
        table = source
    else:
        table = json.loads(Path(source).read_text())
    if not table.get("status") or not table.get("version"):
        raise ValueError("threshold table must carry an explicit "
                         "status and version")
    classes = sorted(table.get("classes") or [],
                     key=lambda c: float(c["min_multiple"]))
    if not classes:
        raise ValueError("threshold table names no size classes")
    table = dict(table, classes=classes)
    return table


def _class_for(multiple: float, table: Dict[str, Any]) -> Optional[str]:
    cls = None
    for entry in table["classes"]:
        if multiple >= float(entry["min_multiple"]):
            cls = entry["class"]
    return cls


def _borderline(multiple: float, table: Dict[str, Any]) -> Optional[str]:
    """The other class named when ``multiple`` sits within the
    table's borderline band of a class boundary, else None."""
    band = float(table.get("borderline", {}).get("band_fraction", 0.0))
    if band <= 0:
        return None
    classes = table["classes"]
    own = _class_for(multiple, table)
    for i, entry in enumerate(classes):
        boundary = float(entry["min_multiple"])
        if multiple < boundary and (boundary - multiple) / boundary <= band:
            # Just below the next class's boundary.
            return entry["class"]
        if multiple >= boundary and i > 0 \
                and (multiple - boundary) / boundary <= band \
                and own == entry["class"]:
            # Just above this class's floor, with a class below it.
            return classes[i - 1]["class"]
    return None


# ---------------------------------------------------------------------------
# Bar plumbing — mirrors the recognition engine's semantics exactly
# (same bucketing, same EMA, same session test), plus volume.
# ---------------------------------------------------------------------------

def _bar_ts(bar: Dict[str, Any]) -> datetime:
    ts = bar["ts"]
    if isinstance(ts, datetime):
        return ts
    return datetime.fromisoformat(str(ts))


def _aggregate_tf(bars: Sequence[Dict[str, Any]], minutes: int,
                  tz: ZoneInfo) -> List[Dict[str, Any]]:
    """Aggregate bars into clock-aligned ``minutes`` buckets — the
    recognition engine's bucketing (recognition._aggregate) — with
    volume summed. The aggregate's volume is the sum ONLY when every
    constituent bar carries volume; if any constituent lacks it, the
    aggregate volume is None. Volume is never partially summed and
    never fabricated."""
    buckets: Dict[datetime, Dict[str, Any]] = {}
    order: List[datetime] = []
    for bar in bars:
        ts = _bar_ts(bar).astimezone(tz)
        start = ts.replace(minute=(ts.minute // minutes) * minutes,
                           second=0, microsecond=0)
        b = buckets.get(start)
        vol = bar.get("volume")
        if b is None:
            b = {"ts": start, "open": float(bar["open"]),
                 "high": float(bar["high"]), "low": float(bar["low"]),
                 "close": float(bar["close"]),
                 "volume": None if vol is None else float(vol),
                 "_volume_complete": vol is not None}
            buckets[start] = b
            order.append(start)
        else:
            b["high"] = max(b["high"], float(bar["high"]))
            b["low"] = min(b["low"], float(bar["low"]))
            b["close"] = float(bar["close"])
            if vol is None:
                b["_volume_complete"] = False
                b["volume"] = None
            elif b["_volume_complete"]:
                b["volume"] += float(vol)
    out = []
    for s in sorted(order):
        b = dict(buckets[s])
        del b["_volume_complete"]
        out.append(b)
    return out


def _measurements(bar: Dict[str, Any]) -> Dict[str, Any]:
    """The body/wick measurements of contract section 4.3. A
    zero-body candle reports its wick-to-body ratios as None — never
    as infinity or 0."""
    o, h, l, c = (float(bar["open"]), float(bar["high"]),
                  float(bar["low"]), float(bar["close"]))
    body = abs(c - o)
    upper = h - max(o, c)
    lower = min(o, c) - l
    return {
        "body": round(body, 4),
        "upper_wick": round(upper, 4),
        "lower_wick": round(lower, 4),
        "wick_to_body_upper": round(upper / body, 4) if body > 0 else None,
        "wick_to_body_lower": round(lower / body, 4) if body > 0 else None,
    }


def _buy_fraction(bar: Dict[str, Any]) -> float:
    """ESTIMATOR_CLOSE_POSITION_V1 (contract section 3.5) — the one
    bar-derived buy/sell split either agent may use."""
    o, h, l, c = (float(bar["open"]), float(bar["high"]),
                  float(bar["low"]), float(bar["close"]))
    rng = h - l
    if rng <= 0:
        return 1.0 if c >= o else 0.0
    return (c - l) / rng


def _bar_ref(bar: Dict[str, Any], session_date: str,
             timeframe: str) -> Dict[str, Any]:
    ref = {"session_date": session_date,
           "bar_start_et": _bar_ts(bar).astimezone(_ET).isoformat(),
           "timeframe": timeframe,
           "open": float(bar["open"]), "high": float(bar["high"]),
           "low": float(bar["low"]), "close": float(bar["close"])}
    if bar.get("volume") is not None:
        ref["volume"] = float(bar["volume"])
    return ref


# ---------------------------------------------------------------------------
# The A3 envelope (contract section 1.1) + provenance block (section 5).
# ---------------------------------------------------------------------------

def _record(*, classification: str, bar: Dict[str, Any], timeframe: str,
            decision_ts: datetime, session_date: str, instrument: str,
            data_source: str, data_label: str, source_feed: str,
            observation: Dict[str, Any], evidence_refs: List[Dict[str, Any]],
            confidence: float, confidence_basis: str,
            uncertainty: List[str], provenance: Dict[str, Any]
            ) -> Dict[str, Any]:
    prov = {"source_feed": source_feed,
            "engine_version": {"classifier": CLASSIFIER_VERSION},
            "session_basis": "SPEC_SESSION"}
    prov.update(provenance)
    return {
        "agent_id": AGENT_ID,
        "timestamp_et": decision_ts.astimezone(_ET).isoformat(),
        "timestamp_utc": decision_ts.astimezone(timezone.utc).isoformat(),
        "bar_start_et": _bar_ts(bar).astimezone(_ET).isoformat(),
        "decision_ts_et": decision_ts.astimezone(_ET).isoformat(),
        "session_date": session_date,
        "instrument": instrument,
        "timeframe": timeframe,
        "data_source": data_source,
        "data_label": data_label,
        "observation": observation,
        "classification": classification,
        "evidence_refs": evidence_refs,
        "confidence": confidence,
        "confidence_basis": confidence_basis,
        "uncertainty": uncertainty,
        "disagreements": [],
        "status_rung": "BUILT",
        "provenance": prov,
    }


class VolCandleClassifier:
    """Deterministic A5 classifier driven by the Strategy B spec (for
    session, instrument, and construct parameters) and a threshold
    table (for bubble sizes). Pure: no IO beyond the one-time table
    load, no execution, no writes."""

    def __init__(self, spec: Any, thresholds: Any = None):
        from .spec import load_spec
        self.spec = load_spec(spec)
        self.table = load_threshold_table(thresholds)
        self.tick_size = float(self.spec["instrument"]["tick_size"])
        sess = self.spec["session"]
        self.tz = ZoneInfo(sess["timezone"])
        from datetime import time as dt_time

        def _hhmm(v):
            if v is None:
                return None
            hh, mm = v.split(":")
            return dt_time(int(hh), int(mm))

        self.open_t = _hhmm(sess["open"])
        self.range_complete_t = _hhmm(sess.get("range_complete")) or self.open_t
        self.time_exit_t = _hhmm(sess.get("time_exit"))
        loc = rule_by_kind(self.spec, "boundary_location")["parameters"]
        self.zone_ticks = int(loc.get("zone_ticks", 0))
        agree = rule_by_kind(self.spec, "timeframe_agreement")["parameters"]
        self.bias_ema_length = int(agree.get("bias", {}).get("ema_length", 21))

    # -- session preparation ------------------------------------------------

    def _session_bars(self, bars: Sequence[Dict[str, Any]],
                      session_date: Optional[str]):
        bars = sorted(bars, key=_bar_ts)
        bars = [dict(b, ts=_bar_ts(b).astimezone(self.tz)) for b in bars]
        bars = [b for b in bars
                if self.open_t <= b["ts"].time()
                and (self.time_exit_t is None
                     or b["ts"].time() < self.time_exit_t)]
        if session_date is None and bars:
            session_date = bars[0]["ts"].date().isoformat()
        return bars, session_date

    def _range_block(self, bars, supplied_range):
        """The named range object (contract section 6.2): supplied, or
        the engine's opening_block derivation — identical semantics
        to recognition.run_session."""
        if supplied_range is not None:
            return {"high": float(supplied_range["high"]),
                    "low": float(supplied_range["low"]),
                    "method": "supplied"}
        block = [b for b in bars if b["ts"].time() < self.range_complete_t]
        if not block:
            return None
        high = max(b["high"] for b in block)
        low = min(b["low"] for b in block)
        if not high > low:
            return None
        return {"high": high, "low": low, "method": "opening_block"}

    def _bias_fn(self, bars1m):
        """The engine's 5m EMA21 bias (Pine [1] convention): bias at
        instant t comes from the last 5m bar completed at or before t.
        Returns 'LONG' / 'SHORT' / 'NONE' (contract section 4.2)."""
        bars5 = rec._aggregate(bars1m, 5, self.tz)
        ema = rec._ema_series([b["close"] for b in bars5],
                              self.bias_ema_length)
        ema_by_start = {b["ts"]: e for b, e in zip(bars5, ema)}

        def bias_at(t: datetime) -> str:
            done = [b for b in bars5
                    if b["ts"] + timedelta(minutes=5) <= t]
            if not done:
                return "NONE"
            last = done[-1]
            e = ema_by_start[last["ts"]]
            if last["close"] > e:
                return "LONG"
            if last["close"] < e:
                return "SHORT"
            return "NONE"

        return bias_at

    # -- bubble classification ------------------------------------------------

    def _bubble_records(self, tf_bars, timeframe, session_date, *,
                        instrument, data_source, data_label, source_feed):
        table = self.table
        window = int(table.get("baseline", {}).get("window_bars", 20))
        min_hist = int(table.get("baseline", {}).get("min_history_bars", 10))
        minutes = 1 if timeframe == "1m" else 15
        records = []
        run_side: Optional[str] = None
        run_count = 0
        vols = [b.get("volume") for b in tf_bars]
        for i, bar in enumerate(tf_bars):
            vol = bar.get("volume")
            if vol is None:
                run_side, run_count = None, 0
                continue
            hist = [v for v in vols[max(0, i - window):i] if v is not None]
            if len(hist) < min_hist:
                run_side, run_count = None, 0
                continue
            baseline = statistics.median(hist)
            if baseline <= 0:
                run_side, run_count = None, 0
                continue
            multiple = float(vol) / baseline
            size_class = _class_for(multiple, table)
            if size_class is None:
                run_side, run_count = None, 0
                continue
            frac = _buy_fraction(bar)
            side = "buy" if frac >= 0.5 else "sell"
            if side == run_side:
                run_count += 1
            else:
                run_side, run_count = side, 1
            other = _borderline(multiple, table)
            buy_vol = float(vol) * frac
            uncertainty = [
                f"threshold table {table['version']} is "
                f"{table['status']} — not founder-approved, not adopted "
                "spec data, and not the TradingView BigTrades & "
                "Absorption study's settings (contract OI-3)",
                _ESTIMATOR_NOTE,
            ]
            if data_label == "DELAYED-ESTIMATE":
                uncertainty.insert(0, _EMINI_VOLUME_NOTE)
            if other is not None:
                dist = min(abs(multiple - float(e["min_multiple"]))
                           for e in table["classes"])
                uncertainty.append(
                    f"BORDERLINE: size multiple {multiple:.3f} lies near "
                    f"a class boundary (nearest boundary distance "
                    f"{dist:.3f} in multiple units); both classes named: "
                    f"{size_class} / {other} — not forced into one "
                    "(SPEC A5 borderline rule)")
            observation = {
                "size_class": size_class,
                "side": side,
                "consecutive_count": run_count,
                "volume": float(vol),
                "baseline_volume": round(baseline, 4),
                "volume_multiple": round(multiple, 4),
                "borderline": other is not None,
                "borderline_other_class": other,
                "buy_volume": round(buy_vol, 4),
                "sell_volume": round(float(vol) - buy_vol, 4),
                "delta": round(2 * buy_vol - float(vol), 4),
                "candle_ref": {"session_date": session_date,
                               "bar_start_et":
                                   bar["ts"].astimezone(_ET).isoformat(),
                               "timeframe": timeframe},
                "body_wick": _measurements(bar),
            }
            records.append(_record(
                classification=size_class, bar=bar, timeframe=timeframe,
                decision_ts=bar["ts"] + timedelta(minutes=minutes),
                session_date=session_date, instrument=instrument,
                data_source=data_source, data_label=data_label,
                source_feed=source_feed, observation=observation,
                evidence_refs=[_bar_ref(bar, session_date, timeframe)],
                confidence=0.50,
                confidence_basis=(
                    "bar-volume proxy under PROPOSED thresholds; the "
                    "volume source is delayed and substituted (see "
                    "uncertainty) — capped at 0.50 per contract 5.3"),
                uncertainty=uncertainty,
                provenance={
                    "threshold_table_version": table["version"],
                    "threshold_table_status": table["status"],
                    "estimator": ESTIMATOR_NAME,
                    "engine_version": {
                        "classifier": CLASSIFIER_VERSION,
                        "spec_id": self.spec["spec_id"],
                        "spec_version": self.spec["version"]},
                }))
        return records

    # -- candle classification ------------------------------------------------

    def _candle_records(self, bars1m, bars15, range_block, bias_at,
                        session_date, *, instrument, data_source,
                        data_label, source_feed):
        zone = self.zone_ticks * self.tick_size
        records = []
        for w, cur in enumerate(bars15):
            prior = bars15[w - 1] if w > 0 else None
            meas = _measurements(cur)
            engulfing = "NONE"
            if prior is not None:
                bull = (prior["close"] < prior["open"]
                        and cur["close"] > cur["open"]
                        and cur["open"] <= prior["close"]
                        and cur["close"] >= prior["open"])
                bear = (prior["close"] > prior["open"]
                        and cur["close"] < cur["open"]
                        and cur["open"] >= prior["close"]
                        and cur["close"] <= prior["open"])
                if bull:
                    engulfing = "BULLISH_ENGULF"
                elif bear:
                    engulfing = "BEARISH_ENGULF"
            reach = None
            rejection = None
            if range_block is not None:
                rl, rh = range_block["low"], range_block["high"]
                at_lower = cur["low"] <= rl + zone
                at_upper = cur["high"] >= rh - zone
                reach = "AT_LOWER" if at_lower else (
                    "AT_UPPER" if at_upper else "MID_RANGE")
                if at_lower and cur["close"] >= rl:
                    rejection = {
                        "side": "long",
                        "level": rl,
                        "level_identity":
                            f"range_low (range_block, method "
                            f"{range_block['method']})",
                        "wick": "lower",
                        "wick_size": meas["lower_wick"],
                        "closed_back_inside": True,
                    }
                elif at_upper and cur["close"] <= rh:
                    rejection = {
                        "side": "short",
                        "level": rh,
                        "level_identity":
                            f"range_high (range_block, method "
                            f"{range_block['method']})",
                        "wick": "upper",
                        "wick_size": meas["upper_wick"],
                        "closed_back_inside": True,
                    }
            window_end = cur["ts"] + timedelta(minutes=15)
            if engulfing != "NONE":
                classification = engulfing
            elif rejection is not None:
                classification = ("REJECTION_AT_LOWER"
                                  if rejection["side"] == "long"
                                  else "REJECTION_AT_UPPER")
            elif reach is not None:
                classification = reach
            else:
                classification = "NO_RANGE_REFERENCE"
            uncertainty = [
                "construct definitions (strict body engulf, 4-tick "
                "boundary zone, EMA21 bias) are ENGINEERING_DEFAULT "
                "interpretations from the spec-as-data, not "
                "founder-approved formulas (contract 5.6)",
            ]
            if range_block is None:
                uncertainty.append(
                    "no range block could be derived or was supplied: "
                    "boundary reach and rejection are not evaluated "
                    "for this bar")
            observation = {
                "bar": _bar_ref(cur, session_date, "15m"),
                "measurements": meas,
                "engulfing": engulfing,
                "boundary_reach": reach,
                "bias_5m": bias_at(window_end),
                "rejection": rejection,
                "range": range_block,
            }
            refs = [_bar_ref(cur, session_date, "15m")]
            if prior is not None:
                refs.append(_bar_ref(prior, session_date, "15m"))
            records.append(_record(
                classification=classification, bar=cur, timeframe="15m",
                decision_ts=window_end, session_date=session_date,
                instrument=instrument, data_source=data_source,
                data_label=data_label, source_feed=source_feed,
                observation=observation, evidence_refs=refs,
                confidence=0.70,
                confidence_basis=(
                    "exact arithmetic on the recorded bars under the "
                    "engine's construct definitions; bar-derived "
                    "inputs cap confidence at 0.70 (contract 5.3)"),
                uncertainty=uncertainty,
                provenance={
                    "engine_version": {
                        "classifier": CLASSIFIER_VERSION,
                        "spec_id": self.spec["spec_id"],
                        "spec_version": self.spec["version"]},
                }))
        return records

    # -- main entry -----------------------------------------------------------

    def classify_session(self, bars: Sequence[Dict[str, Any]],
                         session_date: Optional[str] = None,
                         supplied_range: Optional[Dict[str, float]] = None,
                         instrument: str = "MNQ",
                         data_source: str = DEFAULT_DATA_SOURCE,
                         data_label: str = DEFAULT_DATA_LABEL,
                         source_feed: Optional[str] = None
                         ) -> List[Dict[str, Any]]:
        """Classify one session from recorded 1m bars (adapted shape;
        volume optional per bar). Pure: returns the A5 records —
        bubble records (1m then 15m) followed by candle records
        (15m) — and writes nothing anywhere."""
        bars1m, session_date = self._session_bars(bars, session_date)
        if not bars1m:
            return []
        feed = source_feed or data_source
        bars15 = _aggregate_tf(bars1m, 15, self.tz)
        range_block = self._range_block(bars1m, supplied_range)
        bias_at = self._bias_fn(bars1m)
        kw = dict(instrument=instrument, data_source=data_source,
                  data_label=data_label, source_feed=feed)
        records = []
        records += self._bubble_records(bars1m, "1m", session_date, **kw)
        records += self._bubble_records(bars15, "15m", session_date, **kw)
        records += self._candle_records(bars1m, bars15, range_block,
                                        bias_at, session_date, **kw)
        return records


def classify_session(spec: Any, bars: Sequence[Dict[str, Any]],
                     thresholds: Any = None, **kwargs: Any
                     ) -> List[Dict[str, Any]]:
    """One-shot convenience wrapper around :class:`VolCandleClassifier`."""
    return VolCandleClassifier(spec, thresholds).classify_session(
        bars, **kwargs)
