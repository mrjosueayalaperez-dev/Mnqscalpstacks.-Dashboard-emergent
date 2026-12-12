"""A4 — Footprint & Delta Intelligence agent (branch build).

Computes footprint/delta evidence from 1-minute bars and persists it
as SPEC §A3 envelope records under the Footprint/VolCandle interface
contract (Dec 8, 2026):

- Buy/sell splits come ONLY from ESTIMATOR_CLOSE_POSITION_V1
  (contract §3.5), the estimator the frontend already shares.
- Cumulative delta is anchored at the session open (09:30 ET) over
  the spec session [09:30, 16:00) ET — never window-relative. This
  closes the as-built gap recorded as contract OI-6 for the A4 record
  family: the frontend's cumulative delta restarts at its fetch
  window's edge; these records do not.
- Every record carries the full envelope (contract §1.1) plus the
  provenance fields of §5 (source feed, estimator, engine version,
  session basis) and the mandatory uncertainty statements of §3.4.
- Records are append-only and deterministically identified
  (contract §6.4): re-running the same bars adds zero duplicates.

This component observes and records only. It imports nothing from the
paper bridge, the server, or any execution path; it writes only to
its own store; and no record grants trade permission — footprint
evidence is corroborating, never sufficient alone (SPEC §A4;
contract §7).
"""

import hashlib
import json
import math
import sqlite3
import threading
from datetime import datetime, time as dt_time, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from . import config as cfg
from .estimator import buy_fraction, split_bar

_ET = ZoneInfo(cfg.TIMEZONE_NAME)
_UTC = timezone.utc

# A4 pressure vocabulary (SPEC §A4: "cumulative delta direction",
# "pressure record per level/window"). Direction classes name the sign
# of the measured delta; they are descriptions of measurements, never
# entry claims (SPEC §A4 Prohibited).
CLASS_DELTA_POSITIVE = "DELTA_POSITIVE"
CLASS_DELTA_NEGATIVE = "DELTA_NEGATIVE"
CLASS_DELTA_FLAT = "DELTA_FLAT"
CLASS_BUY_PRESSURE = "BUY_PRESSURE"
CLASS_SELL_PRESSURE = "SELL_PRESSURE"
CLASS_BALANCED = "BALANCED"
CLASS_ABSORPTION = "ABSORPTION_CANDIDATE"
CLASS_INSUFFICIENT = "INSUFFICIENT"

KIND_BAR = "BAR_PRESSURE"
KIND_SESSION = "SESSION_PRESSURE"
KIND_ABSORPTION = "ABSORPTION"
KIND_INSUFFICIENT = "INSUFFICIENT"


# ---------------------------------------------------------------------------
# Bar adaptation (volume-carrying — the A4 input path)
# ---------------------------------------------------------------------------

def adapt_bars(raw_bars: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Normalize feed bars to {ts, open, high, low, close, volume}.

    Accepts the market-feed buffer shape (``time`` = epoch seconds,
    the shape OrderFlowChart.js consumes) and engine bars (``ts`` as
    datetime or ISO string). Unlike the recognition engine's adapter
    (contract OI-2 — its bars are OHLC-only by design), this adapter
    KEEPS ``volume``: A4's permitted input is the dashboard bar data,
    which carries it (SPEC §A4). A bar whose volume is absent keeps
    ``volume=None`` and is counted, never silently split. Bars missing
    a timestamp or any OHLC field are dropped — A4 never sees a
    partial bar. Input dicts are never mutated.
    """
    out: List[Dict[str, Any]] = []
    for bar in raw_bars or []:
        try:
            if "ts" in bar:
                ts = bar["ts"]
                if not isinstance(ts, datetime):
                    ts = datetime.fromisoformat(str(ts))
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=_ET)
                ts = ts.astimezone(_ET)
            elif "time" in bar:
                ts = datetime.fromtimestamp(float(bar["time"]), _ET)
            else:
                continue
            volume = bar.get("volume")
            out.append({
                "ts": ts,
                "open": float(bar["open"]),
                "high": float(bar["high"]),
                "low": float(bar["low"]),
                "close": float(bar["close"]),
                "volume": None if volume is None else float(volume),
            })
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(out, key=lambda b: b["ts"])


def _session_window(session_date: str) -> Tuple[datetime, datetime]:
    d = datetime.fromisoformat(session_date).date()
    open_t = dt_time.fromisoformat(cfg.SESSION_OPEN)
    end_t = dt_time.fromisoformat(cfg.SESSION_END)
    return (datetime.combine(d, open_t, tzinfo=_ET),
            datetime.combine(d, end_t, tzinfo=_ET))


def _in_session(ts: datetime, session_date: str) -> bool:
    """Session membership is by bar start (contract §2.4 rule 1)."""
    start, end = _session_window(session_date)
    return ts.date().isoformat() == session_date and start <= ts < end


# ---------------------------------------------------------------------------
# Footprint cells and volume profile (as-built FE arithmetic, persisted)
# ---------------------------------------------------------------------------

def footprint_cells(bar: Dict[str, Any]) -> List[Dict[str, float]]:
    """Per-price-cell sell x buy for one bar — OrderFlowChart.js
    FootprintView arithmetic, unrounded (the FE rounds for display
    only): FOOTPRINT_CELLS cells across [low, high], volume weighted
    toward the close cell, split by ESTIMATOR_CLOSE_POSITION_V1.
    """
    cells_n = cfg.FOOTPRINT_CELLS
    high, low = float(bar["high"]), float(bar["low"])
    volume = float(bar["volume"])
    f = buy_fraction(bar)
    step = (high - low) / cells_n or cfg.TICK_SIZE
    close_cell = max(0, min(cells_n - 1, math.floor(
        (high - float(bar["close"])) / step)))
    weights = [1.0 + (cfg.CLOSE_CELL_EXTRA_WEIGHT if i == close_cell
                      else 0.0) for i in range(cells_n)]
    w_sum = sum(weights)
    cells = []
    for i in range(cells_n):
        cell_top = high - step * i
        vol = volume * weights[i] / w_sum
        buy = vol * f
        cells.append({"price": cell_top - step / 2,
                      "buy": buy, "sell": vol - buy})
    return cells


def volume_profile(bars: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Volume profile over the given bars — OrderFlowChart.js
    VolumeProfileView arithmetic: PROFILE_ROWS rows spanning the
    bars' high-low, each bar's volume spread evenly across the rows
    it spans, split by the estimator. Returns rows + POC price. The
    caller states the window in the record (contract §5.2) — the
    profile is only meaningful with its window named.
    """
    rows_n = cfg.PROFILE_ROWS
    lo = min(float(b["low"]) for b in bars)
    hi = max(float(b["high"]) for b in bars)
    step = (hi - lo) / rows_n or 1.0
    buckets = [{"price": hi - step * (i + 0.5), "buy": 0.0, "sell": 0.0}
               for i in range(rows_n)]
    for b in bars:
        f = buy_fraction(b)
        volume = float(b["volume"])
        first = max(0, min(rows_n - 1, math.floor(
            (hi - float(b["high"])) / step)))
        last = max(0, min(rows_n - 1, math.floor(
            (hi - float(b["low"])) / step)))
        span = last - first + 1
        for i in range(first, last + 1):
            buckets[i]["buy"] += volume * f / span
            buckets[i]["sell"] += volume * (1.0 - f) / span
    vols = [r["buy"] + r["sell"] for r in buckets]
    poc_idx = vols.index(max(vols))
    return {"rows": buckets, "poc_price": buckets[poc_idx]["price"],
            "poc_volume": vols[poc_idx]}


# ---------------------------------------------------------------------------
# The store (append-only; mirrors RecognitionShadowStore's shape)
# ---------------------------------------------------------------------------

class FootprintDeltaStore:
    """Append-only SQLite store for A4 evidence records."""

    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS footprint_delta_records ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " record_id TEXT UNIQUE NOT NULL,"
            " ts TEXT NOT NULL,"
            " session_date TEXT,"
            " classification TEXT,"
            " payload TEXT NOT NULL)")
        self._conn.commit()

    def append(self, record: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO footprint_delta_records"
                " (record_id, ts, session_date, classification, payload)"
                " VALUES (?, ?, ?, ?, ?)",
                (record["record_id"], record["timestamp_et"],
                 record["session_date"], record["classification"],
                 json.dumps(record, sort_keys=True)))
            self._conn.commit()
        return record

    def records(self, session_date: Optional[str] = None
                ) -> List[Dict[str, Any]]:
        q = "SELECT payload FROM footprint_delta_records"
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
                "SELECT COUNT(*) FROM footprint_delta_records"
            ).fetchone()[0])

    def close(self) -> None:
        with self._lock:
            self._conn.close()


def default_store_path() -> str:
    return str(Path(__file__).resolve().parent / "data"
               / "footprint_delta_shadow.db")


# ---------------------------------------------------------------------------
# The agent
# ---------------------------------------------------------------------------

class FootprintDeltaAgent:
    """A4 — observes bars, emits envelope records, persists them.

    Observes and records only: no bridge contact, no order path, no
    trade permission (contract §7). Deterministic: the same bars
    always produce the same records (contract §6.4).
    """

    def __init__(self, store: Optional[FootprintDeltaStore] = None,
                 instrument: str = "MNQ",
                 front_month: Optional[str] = None,
                 data_source: str = cfg.DATA_SOURCE_DASHBOARD,
                 data_label: str = cfg.DATA_LABEL_DASHBOARD):
        self.store = store
        self.instrument = (instrument + front_month) if front_month \
            else instrument
        self._front_month_stated = front_month is not None
        self.data_source = data_source
        self.data_label = data_label

    # -- envelope --------------------------------------------------------

    def _base_uncertainty(self) -> List[str]:
        parts = [cfg.UNCERTAINTY_ESTIMATOR]
        if self.data_source == cfg.DATA_SOURCE_DASHBOARD:
            parts.append(cfg.UNCERTAINTY_EMINI_VOLUME)
            parts.append(cfg.UNCERTAINTY_DELAYED)
        if not self._front_month_stated:
            parts.append("front month not stated by caller; instrument "
                         "recorded as MNQ")
        return parts

    def _record(self, *, kind: str, session_date: str,
                bar_start: datetime, decision_ts: datetime,
                timeframe: str, classification: str,
                observation: Dict[str, Any],
                evidence_refs: List[Dict[str, Any]],
                confidence: float, confidence_basis: str,
                extra_uncertainty: Sequence[str] = ()) -> Dict[str, Any]:
        identity = {
            "agent_id": cfg.AGENT_ID,
            "session_date": session_date,
            "bar_start_et": bar_start.isoformat(),
            "timeframe": timeframe,
            "classification": classification,
            "kind": kind,
        }
        record_id = hashlib.sha256(json.dumps(
            identity, sort_keys=True).encode("utf-8")).hexdigest()
        uncertainty = "; ".join(self._base_uncertainty()
                                + list(extra_uncertainty))
        return {
            "record_id": record_id,
            "kind": kind,
            "agent_id": cfg.AGENT_ID,
            "timestamp_et": decision_ts.isoformat(),
            "timestamp_utc": decision_ts.astimezone(_UTC).isoformat(),
            "session_date": session_date,
            "bar_start_et": bar_start.isoformat(),
            "decision_ts_et": decision_ts.isoformat(),
            "instrument": self.instrument,
            "timeframe": timeframe,
            "data_source": self.data_source,
            "data_label": self.data_label,
            "observation": observation,
            "classification": classification,
            "evidence_refs": evidence_refs,
            "confidence": confidence,
            "confidence_basis": confidence_basis,
            "uncertainty": uncertainty,
            "disagreements": [],
            "status_rung": "BUILT",
            # Provenance (contract §5): source feed, estimator,
            # engine version, session basis.
            "source_feed": self.data_source,
            "estimator": cfg.ESTIMATOR_NAME,
            "engine_version": cfg.ENGINE_VERSION,
            "session_basis": cfg.SESSION_BASIS,
        }

    @staticmethod
    def _bar_ref(bar: Dict[str, Any], session_date: str
                 ) -> Dict[str, Any]:
        return {
            "session_date": session_date,
            "bar_start_et": bar["ts"].isoformat(),
            "timeframe": "1m",
            "open": bar["open"], "high": bar["high"],
            "low": bar["low"], "close": bar["close"],
            "volume": bar["volume"],
        }

    def _confidence(self) -> Tuple[float, str]:
        value = cfg.CONFIDENCE_BY_LABEL.get(
            self.data_label, cfg.CONFIDENCE_CAP_A4)
        basis = cfg.CONFIDENCE_BASIS_BY_LABEL.get(
            self.data_label,
            "bar-derived estimator splits; at the 0.70 A4 cap (SPEC A4)")
        return min(value, cfg.CONFIDENCE_CAP_A4), basis

    # -- main entry ------------------------------------------------------

    def run_session(self, raw_bars: Sequence[Dict[str, Any]],
                    session_date: Optional[str] = None
                    ) -> List[Dict[str, Any]]:
        """Evaluate one session's bars; emit + persist A4 records.

        Returns the records emitted by this run (whether or not a
        store is attached). Bars outside the spec session are not
        evaluated, classified, or counted (contract §2.4 rule 1).
        Missing data fails closed as INSUFFICIENT (SPEC §A4), never
        interpolated.
        """
        bars = adapt_bars(raw_bars)
        if session_date is None:
            if not bars:
                raise ValueError(
                    "session_date is required when no bars are given")
            session_date = bars[0]["ts"].date().isoformat()
        session = [b for b in bars if _in_session(b["ts"], session_date)]
        usable = [b for b in session if b["volume"] is not None]
        n_volumeless = len(session) - len(usable)

        records: List[Dict[str, Any]] = []
        if not usable:
            start, end = _session_window(session_date)
            reason = ("no bars in the spec session [09:30, 16:00) ET"
                      if not session else
                      "session bars carry no volume; buy/sell splits "
                      "cannot be computed")
            rec = self._record(
                kind=KIND_INSUFFICIENT, session_date=session_date,
                bar_start=start, decision_ts=end, timeframe="session",
                classification=CLASS_INSUFFICIENT,
                observation={"bars_in_session": len(session),
                             "bars_without_volume": n_volumeless,
                             "bars_evaluated": 0},
                evidence_refs=[],
                confidence=cfg.CONFIDENCE_INSUFFICIENT,
                confidence_basis="no classification made — data missing",
                extra_uncertainty=[reason])
            records.append(rec)
            self._persist(records)
            return records

        conf_value, conf_basis = self._confidence()
        cum_delta = 0.0
        total_buy = 0.0
        total_sell = 0.0
        total_volume = 0.0
        enriched: List[Dict[str, Any]] = []

        for bar in usable:
            split = split_bar(bar)
            cum_delta += split["delta"]
            total_buy += split["buy"]
            total_sell += split["sell"]
            total_volume += float(bar["volume"])
            enriched.append({**bar, **split, "cum_delta": cum_delta})
            if split["delta"] > 0:
                bar_class = CLASS_DELTA_POSITIVE
            elif split["delta"] < 0:
                bar_class = CLASS_DELTA_NEGATIVE
            else:
                bar_class = CLASS_DELTA_FLAT
            records.append(self._record(
                kind=KIND_BAR, session_date=session_date,
                bar_start=bar["ts"],
                decision_ts=bar["ts"] + timedelta(minutes=1),
                timeframe="1m", classification=bar_class,
                observation={
                    "open": bar["open"], "high": bar["high"],
                    "low": bar["low"], "close": bar["close"],
                    "volume": float(bar["volume"]),
                    "buy_volume": split["buy"],
                    "sell_volume": split["sell"],
                    "delta": split["delta"],
                    "cum_delta_session": cum_delta,
                    "footprint_cells": footprint_cells(bar),
                },
                evidence_refs=[self._bar_ref(bar, session_date)],
                confidence=conf_value, confidence_basis=conf_basis))

        records.extend(self._absorption_records(
            enriched, session_date))

        profile = volume_profile(usable)
        first, last = usable[0], usable[-1]
        if cum_delta > 0:
            session_class = CLASS_BUY_PRESSURE
        elif cum_delta < 0:
            session_class = CLASS_SELL_PRESSURE
        else:
            session_class = CLASS_BALANCED
        session_extra: List[str] = []
        if n_volumeless:
            session_extra.append(
                f"{n_volumeless} session bar(s) carried no volume and "
                "were excluded from every split, never interpolated")
        records.append(self._record(
            kind=KIND_SESSION, session_date=session_date,
            bar_start=_session_window(session_date)[0],
            decision_ts=last["ts"] + timedelta(minutes=1),
            timeframe="session", classification=session_class,
            observation={
                "bars_evaluated": len(usable),
                "bars_without_volume": n_volumeless,
                "window": {
                    "first_bar_start_et": first["ts"].isoformat(),
                    "last_bar_start_et": last["ts"].isoformat(),
                },
                "total_volume": total_volume,
                "buy_volume": total_buy,
                "sell_volume": total_sell,
                "cum_delta_session": cum_delta,
                "poc_price": profile["poc_price"],
                "volume_profile": profile["rows"],
            },
            evidence_refs=[self._bar_ref(first, session_date),
                           self._bar_ref(last, session_date)],
            confidence=conf_value, confidence_basis=conf_basis,
            extra_uncertainty=session_extra))

        self._persist(records)
        return records

    # -- absorption --------------------------------------------------------

    def _absorption_records(self, enriched: List[Dict[str, Any]],
                            session_date: str) -> List[Dict[str, Any]]:
        """Absorption candidates over rolling windows (SPEC §A4).

        Effort = the window's summed delta; progress = the window's
        net price change over the SAME window. Both measures and the
        price level are cited in every record, per SPEC §A4's evidence
        requirement. Parameters are the declared, unpinned
        ENGINEERING_DEFAULT_V1 set in config — flagged in every
        record's uncertainty, never presented as spec thresholds.
        """
        out: List[Dict[str, Any]] = []
        w = cfg.ABSORPTION_WINDOW_BARS
        for i in range(0, len(enriched) - w + 1):
            window = enriched[i:i + w]
            effort = sum(b["delta"] for b in window)
            volume = sum(float(b["volume"]) for b in window)
            if volume <= 0 or effort == 0:
                continue
            share = abs(effort) / volume
            progress_points = (float(window[-1]["close"])
                               - float(window[0]["open"]))
            progress_ticks = progress_points / cfg.TICK_SIZE
            if share < cfg.ABSORPTION_EFFORT_MIN_SHARE:
                continue
            if abs(progress_ticks) > cfg.ABSORPTION_PROGRESS_MAX_TICKS:
                continue
            side = "BUY_EFFORT" if effort > 0 else "SELL_EFFORT"
            level = (max(float(b["high"]) for b in window)
                     if effort > 0 else
                     min(float(b["low"]) for b in window))
            first = window[0]
            out.append(self._record(
                kind=KIND_ABSORPTION, session_date=session_date,
                bar_start=first["ts"],
                decision_ts=window[-1]["ts"] + timedelta(minutes=1),
                timeframe="1m", classification=CLASS_ABSORPTION,
                observation={
                    "side": side,
                    "level_price": level,
                    "effort_delta": effort,
                    "effort_share": share,
                    "window_volume": volume,
                    "price_progress_points": progress_points,
                    "price_progress_ticks": progress_ticks,
                    "window_bars": w,
                    "absorption_params_version":
                        cfg.ABSORPTION_PARAMS_VERSION,
                },
                evidence_refs=[self._bar_ref(b, session_date)
                               for b in window],
                confidence=cfg.CONFIDENCE_ABSORPTION,
                confidence_basis=(
                    "absorption flag rests on unpinned engineering-"
                    "default parameters; at the 0.50 ceiling for "
                    "classifications resting on an unmeasurable basis "
                    "(contract 5.3)"),
                extra_uncertainty=[cfg.UNCERTAINTY_ABSORPTION_PARAMS]))
        return out

    # -- persistence -------------------------------------------------------

    def _persist(self, records: List[Dict[str, Any]]) -> None:
        if self.store is not None:
            for rec in records:
                self.store.append(rec)
