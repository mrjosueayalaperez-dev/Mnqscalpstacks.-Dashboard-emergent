#!/usr/bin/env python3
"""Stage 1 host agent — Live-Execution Program (shadow mode).

Runs on the founder's home desktop (Stage 0 §7 item 4). It polls the
cloud engine OUTBOUND-ONLY over HTTPS for shadow intents, re-checks
every intent against its OWN copy of the founder's hard limits
(Stage 0 design §3.4 — defense in depth: the AddOn/ATI layer checks
nothing, so two implementations of the limits, in two places, must
both say yes), hands valid intents to the NinjaScript AddOn through a
local folder channel, enforces the time exits from LOCAL state alone
(15:30 ET flatten instruction; 15:40 ET OIF hard-flatten that does
not depend on the AddOn being alive), watches the engine heartbeat,
and reports every simulator outcome back to the engine's shadow
journal.

STAGE 1 GUARD — SIMULATOR ONLY, hard-coded: this program refuses to
start unless its configured account is exactly ``Sim101``, refuses
any intent naming any other account, and contains no code path that
can address a live account. There is no configuration in this build
that changes that.

The API key is read from the HOST_AGENT_API_KEY environment variable
only. It is never hard-coded, never written to the log, and never
placed in any file this program writes.

Stdlib only — no third-party packages on the founder's machine.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from datetime import datetime, time as dt_time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

ET_ZONE = ZoneInfo("America/New_York")

#: The one and only account this Stage 1 build may touch.
SIM_ACCOUNT = "Sim101"

#: Engine contact lost beyond this many seconds → no new entries;
#: with a position open, flatten (design §2.2, hop [6]).
ENGINE_LOSS_THRESHOLD_SECONDS = 30

#: AddOn heartbeat older than this = the AddOn is treated as dead.
ADDON_HEARTBEAT_STALE_SECONDS = 30


def _parse_hhmm(value: str) -> dt_time:
    hh, mm = value.split(":")
    return dt_time(int(hh), int(mm))


@dataclass
class Limits:
    """The founder-decided limits, synced from the engine at arm
    time. There is deliberately no code path that edits these from
    local input."""
    target_account: str = SIM_ACCOUNT
    symbol: str = "MNQ"
    qty: int = 1
    planned_risk_cap_dollars: float = 369.00
    daily_loss_limit_dollars: float = 600.00  # founder Dec17: -$600/day, $369/trade
    max_trades_per_day: int = 6
    entries_close: dt_time = dt_time(15, 15)
    flatten_deadline: dt_time = dt_time(15, 30)
    host_hard_flatten: dt_time = dt_time(15, 40)

    @classmethod
    def from_engine(cls, payload: Dict[str, Any]) -> "Limits":
        lim = payload["limits"]
        out = cls(
            target_account=lim["target_account"],
            symbol=lim["symbol"],
            qty=int(lim["qty"]),
            planned_risk_cap_dollars=float(lim["planned_risk_cap_dollars"]),
            daily_loss_limit_dollars=float(
                lim["daily_loss_limit_dollars"]),
            max_trades_per_day=int(lim["max_trades_per_day"]),
            entries_close=_parse_hhmm(lim["entries_close_et"]),
            flatten_deadline=_parse_hhmm(lim["flatten_deadline_et"]),
            host_hard_flatten=_parse_hhmm(lim["host_hard_flatten_et"]),
        )
        if out.daily_loss_limit_dollars != 600.00:
            raise ValueError("daily loss limit must be exactly 600 (founder ruling); refusing Sim101 arm")
        if out.planned_risk_cap_dollars != 369.00:
            raise ValueError("planned risk cap must be exactly 369")
        if out.target_account != SIM_ACCOUNT:
            raise ValueError(
                "engine limits name a non-simulator account "
                f"({out.target_account!r}); Stage 1 refuses to run")
        return out


@dataclass
class DayState:
    """Host-local day state, persisted to a JSON file so a host
    restart cannot reset the day's counts (fail-closed bookkeeping)."""
    date: str = ""
    trades_today: int = 0
    realized_pnl: float = 0.0
    seen_intent_ids: List[str] = field(default_factory=list)
    refused_intent_ids: List[str] = field(default_factory=list)
    open_position: Optional[Dict[str, Any]] = None
    pending_intent_id: Optional[str] = None
    flatten_sent_for: Optional[str] = None
    hard_flatten_sent_for: Optional[str] = None
    addon_dead_for: Optional[str] = None

    def roll_day(self, today: str) -> None:
        if self.date != today:
            self.date = today
            self.trades_today = 0
            self.realized_pnl = 0.0
            self.flatten_sent_for = None
            self.hard_flatten_sent_for = None
            # seen/refused ids are NOT cleared: single-use is forever.


def validate_intent(intent: Dict[str, Any], limits: Limits,
                    state: DayState, now_et: datetime
                    ) -> Tuple[bool, Optional[str]]:
    """The host re-check (design §3.4: cloud checks 3–6, 9–12 held
    locally). Returns (True, None) or (False, reason). Every check
    here must pass before anything is forwarded to the AddOn."""
    if intent.get("target_account") != SIM_ACCOUNT:
        return False, "NON_SIMULATOR_ACCOUNT"
    if intent.get("strategy_id") != "STRATEGY_B":
        return False, "STRATEGY_OUT_OF_SCOPE"
    if intent.get("symbol") != limits.symbol:
        return False, "WRONG_SYMBOL"
    if intent.get("qty") != limits.qty:
        return False, "WRONG_QTY"
    planned = (intent.get("planned_risk") or {}).get("total")
    if not isinstance(planned, (int, float)) or isinstance(planned, bool):
        return False, "PLANNED_RISK_MISSING"
    if planned > limits.planned_risk_cap_dollars:
        return False, "RISK_CAP_EXCEEDED"
    entry = intent.get("entry_reference")
    stop = intent.get("structural_stop")
    target = intent.get("target")
    for value in (entry, stop, target):
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return False, "EXIT_FRAMEWORK_MISSING"
    direction = intent.get("direction")
    if direction == "LONG" and not (stop < entry < target):
        return False, "BRACKET_GEOMETRY_INVALID"
    if direction == "SHORT" and not (target < entry < stop):
        return False, "BRACKET_GEOMETRY_INVALID"
    if direction not in ("LONG", "SHORT"):
        return False, "DIRECTION_INVALID"
    expires = intent.get("expires_at")
    try:
        if datetime.fromisoformat(expires) <= now_et:
            return False, "INTENT_EXPIRED"
    except (TypeError, ValueError):
        return False, "INTENT_EXPIRY_INVALID"
    if now_et.timetz().replace(tzinfo=None) >= limits.entries_close:
        return False, "ENTRIES_CLOSED"
    if intent.get("intent_id") in state.seen_intent_ids:
        return False, "DUPLICATE_INTENT"
    if state.open_position is not None or state.pending_intent_id:
        return False, "POSITION_ALREADY_OPEN"
    if state.trades_today >= limits.max_trades_per_day:
        return False, "MAX_TRADES_REACHED"
    if state.realized_pnl <= -limits.daily_loss_limit_dollars:
        return False, "DAILY_LOSS_LIMIT_REACHED"
    return True, None


class AppendOnlyLog:
    """One JSON object per line; fsync on every write. This is the
    host's own record — it never replaces the engine journal, it
    corroborates it."""

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, kind: str, **fields: Any) -> None:
        entry = {"ts": datetime.now(ET_ZONE).isoformat(),
                 "kind": kind, **fields}
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
            fh.flush()
            os.fsync(fh.fileno())


class EngineClient:
    """HTTPS client for the engine's key-guarded shadow surface.
    The key travels in the X-API-Key header only."""

    def __init__(self, base_url: str, api_key: str,
                 timeout: float = 5.0):
        self.base = base_url.rstrip("/")
        self._key = api_key
        self.timeout = timeout

    def _call(self, method: str, path: str,
              body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.base + path, data=data, method=method,
            headers={"X-API-Key": self._key,
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read().decode())

    def session_limits(self) -> Dict[str, Any]:
        return self._call("GET", "/api/shadow/session-limits")

    def pending_intents(self) -> List[Dict[str, Any]]:
        return self._call("GET", "/api/shadow/intents")["intents"]

    def consume(self, intent_id: str, host_id: str) -> Dict[str, Any]:
        return self._call("POST", f"/api/shadow/intents/{intent_id}/consume",
                          {"host_id": host_id})

    def report(self, report: Dict[str, Any]) -> Dict[str, Any]:
        return self._call("POST", "/api/shadow/reports", report)


class AddonChannel:
    """Local folder handoff to the NinjaScript AddOn: intents and
    commands are written atomically (tmp + rename) into the inbox;
    outcomes are read from the outbox and moved to processed/."""

    def __init__(self, inbox: Path, outbox: Path):
        self.inbox = inbox
        self.outbox = outbox
        self.processed = outbox / "processed"
        for d in (inbox, outbox, self.processed):
            d.mkdir(parents=True, exist_ok=True)

    def _drop(self, name: str, payload: Dict[str, Any]) -> Path:
        tmp = self.inbox / (name + ".tmp")
        final = self.inbox / name
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, final)
        return final

    def send_intent(self, intent: Dict[str, Any]) -> Path:
        return self._drop(f"intent-{intent['intent_id']}.json", intent)

    def send_flatten(self, reason: str,
                     intent_id: Optional[str]) -> Path:
        return self._drop(
            f"command-flatten-{uuid.uuid4()}.json",
            {"command": "FLATTEN", "reason": reason,
             "intent_id": intent_id,
             "target_account": SIM_ACCOUNT,
             "ts": datetime.now(ET_ZONE).isoformat()})

    def send_kill(self, reason: str) -> Path:
        return self._drop(
            f"command-kill-{uuid.uuid4()}.json",
            {"command": "KILL", "reason": reason,
             "target_account": SIM_ACCOUNT,
             "ts": datetime.now(ET_ZONE).isoformat()})

    def addon_heartbeat_age(self) -> Optional[float]:
        """Seconds since the AddOn last touched its heartbeat file,
        or None if it has never written one (AddOn not running)."""
        path = self.outbox / "addon_heartbeat.txt"
        if not path.exists():
            return None
        return time.time() - path.stat().st_mtime

    def poll_outcomes(self) -> List[Dict[str, Any]]:
        outcomes = []
        for path in sorted(self.outbox.glob("outcome-*.json")):
            try:
                outcomes.append(json.loads(path.read_text(
                    encoding="utf-8")))
            except (ValueError, OSError):
                outcomes.append({"kind": "ALARM",
                                 "detail": f"unreadable outcome file "
                                           f"{path.name}"})
            os.replace(path, self.processed / path.name)
        return outcomes


class OifChannel:
    """The emergency flatten channel of last resort (design §2.4,
    kill path 8): a FLATTENEVERYTHING instruction file dropped into
    the ATI incoming folder. It does not depend on the AddOn being
    alive. NOTE: the exact OIF field layout must be confirmed
    against the installed platform during desktop setup — see the
    setup sheet; the command line itself is the documented
    instruction."""

    def __init__(self, incoming_dir: Optional[Path]):
        self.incoming = incoming_dir
        if incoming_dir:
            incoming_dir.mkdir(parents=True, exist_ok=True)

    def flatten_everything(self) -> Optional[Path]:
        if self.incoming is None:
            return None
        name = f"oif-flatten-{uuid.uuid4()}.txt"
        tmp = self.incoming / (name + ".tmp")
        final = self.incoming / name
        tmp.write_text("FLATTENEVERYTHING\n", encoding="utf-8")
        os.replace(tmp, final)
        return final


class HostAgent:
    def __init__(self, *, engine: EngineClient, limits: Limits,
                 channel: AddonChannel, oif: OifChannel,
                 state_path: Path, log: AppendOnlyLog, host_id: str,
                 account: str,
                 now_fn: Optional[Callable[[], datetime]] = None):
        if account != SIM_ACCOUNT:
            raise ValueError(
                f"Stage 1 host agent runs against {SIM_ACCOUNT} only; "
                f"refusing account {account!r}")
        self.engine = engine
        self.limits = limits
        self.channel = channel
        self.oif = oif
        self.state_path = state_path
        self.log = log
        self.host_id = host_id
        self._now_fn = now_fn or (lambda: datetime.now(ET_ZONE))
        self.state = self._load_state()
        self._engine_last_ok: Optional[float] = None
        self._engine_down_flattened = False
        self._addon_down_logged = False

    # -- state ---------------------------------------------------------

    def _load_state(self) -> DayState:
        if self.state_path.exists():
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
            return DayState(**raw)
        return DayState()

    def _save_state(self) -> None:
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state.__dict__, indent=1),
                       encoding="utf-8")
        os.replace(tmp, self.state_path)

    def _now(self) -> datetime:
        return self._now_fn().astimezone(ET_ZONE)

    # -- reporting -------------------------------------------------------

    def _report(self, kind: str, intent_id: Optional[str] = None,
                **detail: Any) -> None:
        report: Dict[str, Any] = {"kind": kind, "host_id": self.host_id}
        if intent_id:
            report["intent_id"] = intent_id
        if detail:
            report["detail"] = detail
        try:
            self.engine.report(report)
        except Exception as exc:  # engine unreachable — log, never crash
            self.log.write("REPORT_FAILED", report_kind=kind,
                           error=repr(exc))

    # -- watchdog ----------------------------------------------------------

    def watchdog(self, now_et: datetime,
                 engine_ok: bool) -> List[str]:
        """Local-state-only enforcement. Returns the actions taken.
        The time exits never depend on the cloud being reachable."""
        actions: List[str] = []
        today = now_et.date().isoformat()
        pos = self.state.open_position
        if pos is not None:
            sig = pos.get("signal_id")
            local_t = now_et.timetz().replace(tzinfo=None)
            if local_t >= self.limits.flatten_deadline and \
                    self.state.flatten_sent_for != sig:
                self.channel.send_flatten("FLATTEN_DEADLINE_1530", sig)
                self.state.flatten_sent_for = sig
                self.log.write("FLATTEN_SENT", reason="15:30 ET deadline",
                               signal_id=sig)
                self._report("FLATTEN", pos.get("intent_id"),
                             reason="FLATTEN_DEADLINE_1530")
                actions.append("flatten_1530")
            if local_t >= self.limits.host_hard_flatten and \
                    self.state.hard_flatten_sent_for != sig:
                self.channel.send_flatten("HARD_FLATTEN_1540", sig)
                dropped = self.oif.flatten_everything()
                self.state.hard_flatten_sent_for = sig
                self.log.write("HARD_FLATTEN_SENT",
                               reason="15:40 ET hard flatten",
                               signal_id=sig, oif_file=str(dropped))
                self._report("FLATTEN", pos.get("intent_id"),
                             reason="HARD_FLATTEN_1540")
                actions.append("hard_flatten_1540")
        # AddOn heartbeat (design §2.2, hop [6]→[7]): a dead AddOn
        # with a position open leaves the OIF channel as the flatten
        # path of last resort.
        age = self.channel.addon_heartbeat_age()
        if pos is not None and age is not None and \
                age > ADDON_HEARTBEAT_STALE_SECONDS and \
                self.state.addon_dead_for != pos.get("signal_id"):
            dropped = self.oif.flatten_everything()
            self.state.addon_dead_for = pos.get("signal_id")
            self.log.write("ADDON_HEARTBEAT_LOST",
                           heartbeat_age_seconds=round(age, 1),
                           signal_id=pos.get("signal_id"),
                           oif_file=str(dropped))
            self._report("ALARM", pos.get("intent_id"),
                         reason="ADDON_HEARTBEAT_LOST")
            actions.append("flatten_addon_dead")
        if not engine_ok and self._engine_last_ok is not None:
            down_for = time.monotonic() - self._engine_last_ok
            if down_for > ENGINE_LOSS_THRESHOLD_SECONDS and \
                    pos is not None and not self._engine_down_flattened:
                self.channel.send_flatten("ENGINE_HEARTBEAT_LOST",
                                          pos.get("signal_id"))
                self.oif.flatten_everything()
                self._engine_down_flattened = True
                self.log.write("FLATTEN_SENT",
                               reason="engine heartbeat lost",
                               down_seconds=round(down_for, 1))
                actions.append("flatten_engine_lost")
        if engine_ok:
            self._engine_down_flattened = False
        self._save_state()
        return actions

    # -- outcomes ----------------------------------------------------------

    def process_outcomes(self, outcomes: List[Dict[str, Any]]) -> None:
        for outcome in outcomes:
            kind = outcome.get("kind")
            intent_id = outcome.get("intent_id")
            self.log.write("ADDON_OUTCOME", outcome=outcome)
            if kind == "FILL":
                self.state.open_position = {
                    "intent_id": intent_id,
                    "signal_id": outcome.get("signal_id"),
                    "direction": outcome.get("direction"),
                    "fill_price": outcome.get("fill_price"),
                }
                self.state.pending_intent_id = None
                self.state.trades_today += 1
            elif kind == "EXIT":
                pnl = outcome.get("pnl")
                if isinstance(pnl, (int, float)) \
                        and not isinstance(pnl, bool):
                    self.state.realized_pnl = round(
                        self.state.realized_pnl + float(pnl), 2)
                self.state.open_position = None
                self.state.pending_intent_id = None
                if self.state.realized_pnl <= \
                        -self.limits.daily_loss_limit_dollars:
                    self.log.write(
                        "DAILY_LOSS_HALT",
                        realized_pnl=self.state.realized_pnl)
            elif kind in ("REJECTION", "BRACKET_ANOMALY"):
                if kind == "BRACKET_ANOMALY":
                    # Critical (design §2.5): flatten attempt at once.
                    self.channel.send_flatten("BRACKET_ANOMALY",
                                              intent_id)
                self.state.pending_intent_id = None
                if kind == "REJECTION":
                    self.state.open_position = None
            if kind in ("FILL", "EXIT", "REJECTION", "BRACKET_ANOMALY",
                        "ACK", "FLATTEN", "KILL", "ALARM"):
                self._report(kind, intent_id,
                             **{k: v for k, v in outcome.items()
                                if k not in ("kind", "intent_id")})
            self._save_state()

    # -- main tick -----------------------------------------------------------

    def tick(self) -> Dict[str, Any]:
        now_et = self._now()
        self.state.roll_day(now_et.date().isoformat())
        engine_ok = True
        intents: List[Dict[str, Any]] = []
        try:
            intents = self.engine.pending_intents()
            self._engine_last_ok = time.monotonic()
        except Exception as exc:
            engine_ok = False
            self.log.write("ENGINE_POLL_FAILED", error=repr(exc))
        actions = self.watchdog(now_et, engine_ok)
        forwarded = refused = 0
        if engine_ok:
            age = self.channel.addon_heartbeat_age()
            if age is None or age > ADDON_HEARTBEAT_STALE_SECONDS:
                # No live AddOn: never consume an intent into a dead
                # inbox. Intents stay pending at the engine and die
                # unused on their own 30 s expiry.
                if not self._addon_down_logged:
                    self.log.write("ADDON_NOT_LIVE",
                                   heartbeat_age_seconds=age)
                    self._addon_down_logged = True
                intents = []
            else:
                self._addon_down_logged = False
            for intent in intents:
                ok, reason = validate_intent(intent, self.limits,
                                             self.state, now_et)
                if not ok:
                    if intent["intent_id"] not in \
                            self.state.refused_intent_ids:
                        self.state.refused_intent_ids.append(
                            intent["intent_id"])
                        self._report("INTENT_REFUSED",
                                     intent["intent_id"], reason=reason)
                        self.log.write("INTENT_REFUSED",
                                       intent_id=intent["intent_id"],
                                       reason=reason)
                    refused += 1
                    continue
                consumed = self.engine.consume(intent["intent_id"],
                                               self.host_id)
                if consumed.get("status") != "CONSUMED":
                    self.log.write("CONSUME_REFUSED",
                                   intent_id=intent["intent_id"],
                                   result=consumed)
                    refused += 1
                    continue
                self.state.seen_intent_ids.append(intent["intent_id"])
                self.state.pending_intent_id = intent["intent_id"]
                self.channel.send_intent(intent)
                self.log.write("INTENT_FORWARDED",
                               intent_id=intent["intent_id"],
                               signal_id=intent.get("signal_id"))
                forwarded += 1
                self._save_state()
            self.process_outcomes(self.channel.poll_outcomes())
            self._report("HEARTBEAT",
                         engine_ok=True, trades_today=self.state.trades_today,
                         realized_pnl=self.state.realized_pnl,
                         position_open=self.state.open_position is not None)
        return {"engine_ok": engine_ok, "forwarded": forwarded,
                "refused": refused, "watchdog_actions": actions}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Stage 1 shadow-mode host agent (Sim101 only)")
    parser.add_argument("--engine-url",
                        default=os.environ.get("ENGINE_BASE_URL", ""))
    parser.add_argument("--host-id", default="desktop-host-1")
    parser.add_argument("--account", default=SIM_ACCOUNT,
                        help="must be Sim101 in Stage 1")
    parser.add_argument("--addon-inbox", required=True)
    parser.add_argument("--addon-outbox", required=True)
    parser.add_argument("--ati-incoming", default="",
                        help="ATI incoming folder for the OIF emergency"
                             " flatten (optional but recommended)")
    parser.add_argument("--state-file", default="host_agent_state.json")
    parser.add_argument("--log-file", default="host_agent_log.jsonl")
    parser.add_argument("--poll-seconds", type=float, default=2.0)
    parser.add_argument("--once", action="store_true",
                        help="run one tick and exit")
    args = parser.parse_args(argv)

    if args.account != SIM_ACCOUNT:
        print(f"REFUSED: Stage 1 runs against {SIM_ACCOUNT} only; "
              f"account {args.account!r} is not permitted in this build.",
              file=sys.stderr)
        return 2
    api_key = os.environ.get("HOST_AGENT_API_KEY", "")
    if not api_key:
        print("REFUSED: HOST_AGENT_API_KEY is not set in the "
              "environment.", file=sys.stderr)
        return 2
    if not args.engine_url:
        print("REFUSED: --engine-url / ENGINE_BASE_URL is not set.",
              file=sys.stderr)
        return 2

    engine = EngineClient(args.engine_url, api_key)
    try:
        limits = Limits.from_engine(engine.session_limits())
    except Exception as exc:
        print(f"REFUSED: could not sync limits from the engine: {exc!r}",
              file=sys.stderr)
        return 2

    agent = HostAgent(
        engine=engine, limits=limits,
        channel=AddonChannel(Path(args.addon_inbox),
                             Path(args.addon_outbox)),
        oif=OifChannel(Path(args.ati_incoming) if args.ati_incoming
                       else None),
        state_path=Path(args.state_file),
        log=AppendOnlyLog(Path(args.log_file)),
        host_id=args.host_id, account=args.account)
    agent.log.write("HOST_STARTED", host_id=args.host_id,
                    account=args.account)
    if args.once:
        print(json.dumps(agent.tick()))
        return 0
    while True:
        agent.tick()
        time.sleep(max(0.5, args.poll_seconds))


if __name__ == "__main__":
    raise SystemExit(main())
