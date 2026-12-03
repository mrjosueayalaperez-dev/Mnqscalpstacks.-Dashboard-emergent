"""Analyst range-proposal wiring (Dec 3, 2026).

The wiring takes the analyst_intelligence package out of shadow
behind ANALYST_RANGE_WIRING_ENABLED (default OFF) and journals its
range proposals into the bridge's durable journal. What is pinned
here:

- the flag is OFF unless the environment turns it on;
- flag OFF: ingest outcomes, journal contents, and executions are
  identical to the pre-wiring baseline — no proposal entries, no
  ``analyst_proposal`` key in the outcome;
- flag ON: a canonical Strategy B event triggers one proposal pass;
  a proposal is journaled only when analyze() finds a range pair and
  only when the proposal changed since the last journaled one
  (dedup), with the full record shape (range, touch evidence,
  evidence score, recommendation);
- the proposal NEVER touches Bot B's operative parameters (the
  executed record keeps the event's own range), never creates an
  execution row, and never moves a position;
- an analyze() failure is journaled as an error entry and reported
  in the outcome — it never breaks ingest.
"""

import importlib.util
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import analyst_intelligence.core as ai_core
import analyst_wiring as aw
import pipeline_ingest as pi


def _load(name, filename):
    path = os.path.join(os.path.dirname(__file__), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


acc = _load("pb_acceptance_for_wiring", "test_paper_bridge_acceptance.py")

T0 = (1_700_000_000 // 900) * 900

# (high, low, close) per 15-minute bar: a two-sided range, 94–109,
# both sides touched at least twice after the last swing pair, no
# close beyond either boundary. Verified against core.analyze:
# ACTIVE, touches 2 high / 2 low, evidence score 67, WAIT.
_RANGE_BARS = [
    (103, 100, 101), (105, 99, 103), (110, 102, 106), (106, 101, 103),
    (104, 100, 102), (105, 94, 99), (107, 95, 104), (109, 97, 105),
    (108, 96, 103), (106, 96, 100), (107, 98, 104),
]


def _feed_bars(bridge, bars, start_bar=0, start_price=100.0):
    """Feed one 15-minute bar set onto the bridge tape as per-minute
    prints through the public on_price seam (the same seam the
    TradingView PRICE action uses)."""
    prev = start_price
    for bi, (h, l, c) in enumerate(bars):
        path = [prev, float(h), float(l), float(c)] + [float(c)] * 11
        for mi, p in enumerate(path):
            ts = datetime.fromtimestamp(
                T0 + ((start_bar + bi) * 15 + mi) * 60,
                tz=timezone.utc)
            bridge.on_price(float(p), ts)
        prev = float(c)
    return prev


def _proposals(bridge):
    return [e for e in bridge.journal_entries()
            if e.get("kind") == aw.PROPOSAL_KIND]


def _errors(bridge):
    return [e for e in bridge.journal_entries()
            if e.get("kind") == aw.PROPOSAL_ERROR_KIND]


def _ingest_b(h, bars=None):
    bars = bars if bars is not None else acc._long_fixture()
    pipe = acc.sp.SignalPipeline(
        h.store, now_fn=lambda: acc._last_dt(bars) + timedelta(seconds=30))
    return pi.ingest_pipeline_event(acc._b_event(bars), h.bridge,
                                    pipeline=pipe)


# -- the flag ------------------------------------------------------------------


def test_wiring_flag_parsing(monkeypatch):
    monkeypatch.delenv("ANALYST_RANGE_WIRING_ENABLED", raising=False)
    assert aw.wiring_enabled() is False
    for off in ("false", "0", "no", "off", ""):
        monkeypatch.setenv("ANALYST_RANGE_WIRING_ENABLED", off)
        assert aw.wiring_enabled() is False
    for on in ("true", "1", "yes", "on", "TRUE"):
        monkeypatch.setenv("ANALYST_RANGE_WIRING_ENABLED", on)
        assert aw.wiring_enabled() is True


def test_maybe_journal_proposal_disabled_is_inert(tmp_path, monkeypatch):
    monkeypatch.delenv("ANALYST_RANGE_WIRING_ENABLED", raising=False)
    h = acc.Harness(tmp_path)
    try:
        _feed_bars(h.bridge, _RANGE_BARS)
        assert aw.maybe_journal_proposal(h.bridge) == {"status": "DISABLED"}
        assert _proposals(h.bridge) == []
    finally:
        h.close()


# -- candle aggregation ----------------------------------------------------------


def test_candles_from_tape_aggregation():
    pts = [
        {"price": 100.0, "source_epoch": T0 + 5},
        {"price": 102.0, "source_epoch": T0 + 50},
        {"price": 101.0, "source_epoch": T0 + 65},
        {"price": 999.0, "source_epoch": None},      # unplaceable: skipped
        {"price": 99.0, "source_epoch": T0 + 185},
    ]
    candles = aw.candles_from_tape(pts)
    assert [c["time"] for c in candles] == [T0, T0 + 60, T0 + 180]
    assert candles[0] == {"time": T0, "open": 100.0, "high": 102.0,
                          "low": 100.0, "close": 102.0}
    assert candles[1]["close"] == 101.0
    assert candles[2]["open"] == 99.0
    assert aw.candles_from_tape([]) == []


# -- flag OFF: baseline equivalence -----------------------------------------------


def _scenario(tmp_path, monkeypatch, enabled):
    if enabled:
        monkeypatch.setenv("ANALYST_RANGE_WIRING_ENABLED", "true")
    else:
        monkeypatch.delenv("ANALYST_RANGE_WIRING_ENABLED", raising=False)
    tmp_path.mkdir(parents=True, exist_ok=True)
    h = acc.Harness(tmp_path)
    _feed_bars(h.bridge, _RANGE_BARS)
    out = _ingest_b(h)
    journal = [e for e in h.bridge.journal_entries()
               if e.get("kind") != aw.PROPOSAL_KIND]
    execs = h.bridge._db.execute(
        "SELECT signal_id, status, reason FROM bridge_executions"
        " ORDER BY signal_id").fetchall()
    tape = len(h.bridge.recent_tape_points(100000))
    return h, out, journal, [tuple(r) for r in execs], tape


def test_flag_off_matches_flag_on_baseline(tmp_path, monkeypatch):
    h_off, out_off, j_off, x_off, tape_off = _scenario(
        tmp_path / "off", monkeypatch, False)
    h_on, out_on, j_on, x_on, tape_on = _scenario(
        tmp_path / "on", monkeypatch, True)
    try:
        # Same ingest outcome, apart from the proposal report itself
        # and the per-run random signal_id.
        assert "analyst_proposal" not in out_off
        core_on = {k: v for k, v in out_on.items()
                   if k not in ("analyst_proposal", "signal_id")}
        core_off = {k: v for k, v in out_off.items() if k != "signal_id"}
        assert core_on == core_off
        assert out_off["status"] == "RECORDED"
        assert out_off["bridge_status"] == "REJECTED"
        # Same journal shape (proposals excluded; entry ids, signal
        # ids, and wall-clock stamps are per-run randoms), same
        # execution outcomes, same tape.
        def _shape(entries):
            return [(e.get("kind"), e.get("action"),
                     (e.get("bridge") or {}).get("reason"),
                     (e.get("bridge") or {}).get("status"))
                    for e in entries]
        assert _shape(j_on) == _shape(j_off)
        assert [(s, r) for _sid, s, r in x_on] == \
               [(s, r) for _sid, s, r in x_off]
        assert tape_on == tape_off == 165
        assert _proposals(h_off.bridge) == []
    finally:
        h_off.close()
        h_on.close()


# -- flag ON: journaling -----------------------------------------------------------


def test_flag_on_journals_proposal_with_full_record(tmp_path, monkeypatch):
    monkeypatch.setenv("ANALYST_RANGE_WIRING_ENABLED", "true")
    h = acc.Harness(tmp_path)
    try:
        _feed_bars(h.bridge, _RANGE_BARS)
        out = _ingest_b(h)
        assert out["analyst_proposal"]["status"] == "JOURNALED"
        assert out["analyst_proposal"]["range_state"] == "ACTIVE"
        props = _proposals(h.bridge)
        assert len(props) == 1
        e = props[0]
        assert e["proposal_only"] is True
        assert e["operative"] is False
        assert e["source"] == "analyst_intelligence.core.analyze"
        assert e["range"] == {"state": "ACTIVE", "high": 109.0,
                              "low": 94.0, "touches_high": 2,
                              "touches_low": 2}
        assert e["evidence_score"]["score"] == 67
        assert e["recommendation"] == "WAIT"
        assert e["proposal_key"] == ["ACTIVE", 109.0, 94.0, "WAIT"]
        assert len(e["touch_evidence"]["high_touch_bar_times"]) == 2
        assert len(e["touch_evidence"]["low_touch_bar_times"]) == 2
        assert e["touch_evidence"]["reason"] == "ESTABLISHED_NO_BREAK"
        assert e["data_quality"]["status"] == "OK"
        assert e["tape"] == {"points_read": 165, "candles_1m": 165}
        assert _errors(h.bridge) == []
    finally:
        h.close()


def test_flag_on_dedup_and_change(tmp_path, monkeypatch):
    monkeypatch.setenv("ANALYST_RANGE_WIRING_ENABLED", "true")
    h = acc.Harness(tmp_path)
    try:
        last_price = _feed_bars(h.bridge, _RANGE_BARS)
        out = _ingest_b(h)
        assert out["analyst_proposal"]["status"] == "JOURNALED"
        # A duplicate event re-runs the pass; nothing changed, so
        # nothing new is journaled.
        out2 = _ingest_b(h)
        assert out2["status"] == "DUPLICATE"
        assert out2["analyst_proposal"]["status"] == "UNCHANGED"
        assert len(_proposals(h.bridge)) == 1
        # Extend the tape with one bar closing above the range high
        # (too late in the series to form a new swing pair): the
        # established range is INVALIDATED, the pair is retained,
        # and the changed proposal is journaled again.
        _feed_bars(h.bridge, [(112, 105, 111)],
                   start_bar=len(_RANGE_BARS), start_price=last_price)
        res = aw.maybe_journal_proposal(h.bridge)
        assert res["status"] == "JOURNALED"
        props = _proposals(h.bridge)
        assert len(props) == 2
        assert props[1]["range"]["state"] == "INVALIDATED"
        assert props[1]["range"]["high"] == 109.0
        assert props[1]["range"]["low"] == 94.0
        assert props[1]["proposal_key"] != props[0]["proposal_key"]
        # And a further identical pass is deduped again.
        assert aw.maybe_journal_proposal(h.bridge)["status"] == "UNCHANGED"
        assert len(_proposals(h.bridge)) == 2
    finally:
        h.close()


def test_flag_on_no_range_journals_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("ANALYST_RANGE_WIRING_ENABLED", "true")
    h = acc.Harness(tmp_path)
    try:
        # Thirty flat prints: two 15m bars — far too little history
        # for a swing pair, so analyze() finds no range.
        for i in range(30):
            ts = datetime.fromtimestamp(T0 + i * 60, tz=timezone.utc)
            h.bridge.on_price(100.0, ts)
        out = _ingest_b(h)
        assert out["analyst_proposal"]["status"] == "NO_RANGE"
        assert _proposals(h.bridge) == []
        assert _errors(h.bridge) == []
    finally:
        h.close()


# -- the proposal is not an input to anything --------------------------------------


def test_proposal_never_touches_execution_or_bot_b_parameters(
        tmp_path, monkeypatch):
    monkeypatch.setenv("ANALYST_RANGE_WIRING_ENABLED", "true")
    h = acc.Harness(tmp_path)
    try:
        _feed_bars(h.bridge, _RANGE_BARS)
        h.bridge.set_automation_paused(False)
        out = _ingest_b(h)  # fixture event range: 130 / 85
        assert out["bridge_status"] == "EXECUTED"
        # Bot B executed on the EVENT's range, not the analyst's.
        rec = h.store.latest_qualified("STRATEGY_B", "MNQ")
        assert rec["market_state"]["range_high"] == 130
        assert rec["market_state"]["range_low"] == 85
        exe = h.bridge.open_execution()
        assert exe["record"]["market_state"]["range_high"] == 130
        assert exe["record"]["market_state"]["range_low"] == 85
        # The proposal exists separately, with the analyst's range.
        props = _proposals(h.bridge)
        assert len(props) == 1
        assert props[0]["range"]["high"] != 130
        assert props[0]["range"]["low"] != 85
        # A further proposal pass creates no execution and moves
        # nothing: executions and position are byte-identical.
        before = h.bridge._db.execute(
            "SELECT signal_id, status, record FROM bridge_executions"
            ).fetchall()
        pos_before = dict(h.bridge.server._operator_state["position"])
        aw.maybe_journal_proposal(h.bridge)
        after = h.bridge._db.execute(
            "SELECT signal_id, status, record FROM bridge_executions"
            ).fetchall()
        assert [tuple(r) for r in after] == [tuple(r) for r in before]
        assert h.bridge.server._operator_state["position"] == pos_before
    finally:
        h.close()


def test_analyze_failure_is_journaled_and_never_breaks_ingest(
        tmp_path, monkeypatch):
    monkeypatch.setenv("ANALYST_RANGE_WIRING_ENABLED", "true")

    def _boom(candles, **kw):
        raise RuntimeError("boom-fixture")

    monkeypatch.setattr(ai_core, "analyze", _boom)
    h = acc.Harness(tmp_path)
    try:
        _feed_bars(h.bridge, _RANGE_BARS)
        out = _ingest_b(h)
        # Ingest itself is untouched by the failure...
        assert out["status"] == "RECORDED"
        assert out["bridge_status"] == "REJECTED"
        # ...and the failure is on the record, not silent.
        assert out["analyst_proposal"]["status"] == "ERROR"
        assert "boom-fixture" in out["analyst_proposal"]["detail"]
        errs = _errors(h.bridge)
        assert len(errs) == 1
        assert "boom-fixture" in errs[0]["detail"]
        assert _proposals(h.bridge) == []
    finally:
        h.close()
