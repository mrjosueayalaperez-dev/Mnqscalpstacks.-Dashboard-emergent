"""Isolated per-student training ledger (PR B, Dec 19, 2026).

Founder ruling: students train inside the real dashboard, but NEVER
reach the operator ExecutionPanel / arm / flatten / kill-switch.
This router is the student side of that wall:

- Every account and ledger row is keyed by the authenticated
  session's ``user_id`` only. A ``user_id`` in a request body is
  ignored by construction (the model has no such field); every
  query filters on the session user, so one student can never read
  or mutate another student's training account.
- Training is simulated/paper only: 1 MNQ, no broker routing, no
  operator state read or written, no arm/flatten/kill/reset of the
  operator session. Actions are whitelisted to BUY / SELL / CLOSE
  of the student's OWN training position; anything else (FLATTEN,
  KILL, ARM, RESUME, ...) is rejected 400.
- Fills use the server-side MNQ price only. A client-supplied price
  is never accepted, so a student cannot fabricate P&L.
- Founder paper profile caps apply to training: 1 contract,
  planned risk (stop distance) <= $369/trade, daily max loss $600
  locks new entries for the training day. Stop is never widened.
- Bracket exits (stop/target) are evaluated against the server
  price whenever the student loads or acts; exits fill at the
  bracket price, zero slippage/fees, labeled as such.

Collections: ``student_training_accounts`` (_id = user_id),
``student_training_ledger`` (append-only rows, user_id scoped).
Reset starts a new training session for the caller only; prior
ledger rows are kept (session_id distinguishes them), never deleted.
"""
import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

ACCOUNTS = "student_training_accounts"
LEDGER = "student_training_ledger"

QTY = 1                      # training is always 1 MNQ
POINT_VALUE = 2.0            # MNQ = $2 per point
TICK_POINTS = 0.25
MAX_RISK_USD = 369.0         # founder paper cap per trade
MAX_DAILY_LOSS = -600.0      # founder daily max loss
DEFAULT_SL_TICKS = 40
DEFAULT_TP_TICKS = 120
# $369 / ($0.25 tick * $2/pt) = 738 ticks maximum stop distance.
MAX_SL_TICKS = int(MAX_RISK_USD / (TICK_POINTS * POINT_VALUE))
MAX_TP_TICKS = 6000
ALLOWED_ACTIONS = ("BUY", "SELL", "CLOSE")

_lock = asyncio.Lock()


class TrainingOrderIn(BaseModel):
    # extra="ignore": a body user_id / price / role can never steer
    # the account, the fill, or the caller's permissions.
    model_config = ConfigDict(extra="ignore")
    action: str
    qty: int = QTY
    sl_ticks: Optional[int] = None
    tp_ticks: Optional[int] = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _flat() -> Dict[str, Any]:
    return {"side": None, "qty": 0, "avg_entry": 0.0,
            "sl_price": None, "tp_price": None, "opened_at": None}


def _new_account(user_id: str) -> Dict[str, Any]:
    return {
        "_id": user_id,
        "user_id": user_id,
        "session_id": str(uuid.uuid4()),
        "position": _flat(),
        "daily_pnl": 0.0,
        "daily_trades": 0,
        "total_pnl": 0.0,
        "total_trades": 0,
        "created_at": _now(),
        "updated_at": _now(),
    }


def _pnl(side: Optional[str], entry: float, exit_price: float, qty: int = QTY) -> float:
    if side == "LONG":
        return round((exit_price - entry) * qty * POINT_VALUE, 2)
    if side == "SHORT":
        return round((entry - exit_price) * qty * POINT_VALUE, 2)
    return 0.0


def _bracket(action: str, fill: float, ticks: Optional[int], is_stop: bool) -> Optional[float]:
    if ticks is None:
        return None
    pts = ticks * TICK_POINTS
    if action == "BUY":
        return round(fill - pts if is_stop else fill + pts, 2)
    return round(fill + pts if is_stop else fill - pts, 2)


def validate_order(body: TrainingOrderIn) -> str:
    """Whitelist + founder caps. Returns the normalized action."""
    action = (body.action or "").strip().upper()
    if action not in ALLOWED_ACTIONS:
        raise HTTPException(
            status_code=400,
            detail=("Training actions are BUY, SELL, or CLOSE of your own "
                    "training position only. Operator controls (arm / "
                    "flatten / kill-switch) are not available to students."))
    if body.qty != QTY:
        raise HTTPException(status_code=400,
                            detail="Training is 1 MNQ only.")
    if action in ("BUY", "SELL"):
        sl = body.sl_ticks if body.sl_ticks is not None else DEFAULT_SL_TICKS
        tp = body.tp_ticks if body.tp_ticks is not None else DEFAULT_TP_TICKS
        if not (0 < sl <= MAX_SL_TICKS):
            raise HTTPException(
                status_code=400,
                detail=(f"Stop distance {sl} ticks exceeds the $369 "
                        f"planned-risk cap (max {MAX_SL_TICKS} ticks at "
                        "1 MNQ). The stop is never widened to fit."))
        if not (0 < tp <= MAX_TP_TICKS):
            raise HTTPException(status_code=400,
                                detail=f"Target distance outside 1..{MAX_TP_TICKS} ticks.")
    return action


def public_account(acct: Dict[str, Any], price: Optional[float]) -> Dict[str, Any]:
    pos = acct.get("position") or _flat()
    unrealized = None
    if pos.get("side") and price:
        unrealized = _pnl(pos["side"], pos["avg_entry"], price, pos.get("qty") or QTY)
    return {
        "mode": "STUDENT_TRAINING",
        "paper_only": True,
        "simulated": True,
        "broker_routed": False,
        "operator_controls": False,
        "trade_permission": False,
        "session_id": acct.get("session_id"),
        "position": {**pos, "unrealized_pnl": unrealized},
        "daily_pnl": acct.get("daily_pnl", 0.0),
        "daily_trades": acct.get("daily_trades", 0),
        "total_pnl": acct.get("total_pnl", 0.0),
        "total_trades": acct.get("total_trades", 0),
        "limits": {"qty": QTY, "max_risk_usd": MAX_RISK_USD,
                   "max_daily_loss": MAX_DAILY_LOSS,
                   "max_sl_ticks": MAX_SL_TICKS},
        "locked_out": acct.get("daily_pnl", 0.0) <= MAX_DAILY_LOSS,
        "mark_price": price,
        "fill_model": "Server MNQ price (delayed feed); bracket exits "
                      "fill at bracket price, zero slippage/fees.",
        "updated_at": acct.get("updated_at"),
    }


def build_student_training_router(
    db: Any,
    get_current_user: Callable[[Request, Any], Awaitable[Dict[str, Any]]],
    price_fn: Callable[[], Awaitable[Optional[float]]],
) -> APIRouter:
    router = APIRouter(prefix="/training", tags=["student-training"])

    async def _account(user_id: str) -> Dict[str, Any]:
        acct = await db[ACCOUNTS].find_one({"_id": user_id})
        if acct is None:
            acct = _new_account(user_id)
            await db[ACCOUNTS].replace_one(
                {"_id": user_id}, acct, upsert=True)
        return acct

    async def _save(acct: Dict[str, Any]) -> None:
        acct["updated_at"] = _now()
        await db[ACCOUNTS].replace_one(
            {"_id": acct["user_id"]}, acct, upsert=True)

    async def _ledger(acct: Dict[str, Any], entry: Dict[str, Any]) -> Dict[str, Any]:
        row = {
            "id": str(uuid.uuid4()),
            "ts": _now(),
            "user_id": acct["user_id"],
            "session_id": acct.get("session_id"),
            "mode": "STUDENT_TRAINING",
            "paper_only": True,
            "simulated": True,
            **entry,
        }
        await db[LEDGER].insert_one(dict(row))
        return row

    async def _check_bracket(acct: Dict[str, Any],
                             price: Optional[float]) -> Optional[Dict[str, Any]]:
        pos = acct.get("position") or _flat()
        if not price or not pos.get("side"):
            return None
        sl, tp = pos.get("sl_price"), pos.get("tp_price")
        reason = exit_price = None
        if pos["side"] == "LONG":
            if sl is not None and price <= sl:
                reason, exit_price = "STOP_LOSS", sl
            elif tp is not None and price >= tp:
                reason, exit_price = "TAKE_PROFIT", tp
        else:
            if sl is not None and price >= sl:
                reason, exit_price = "STOP_LOSS", sl
            elif tp is not None and price <= tp:
                reason, exit_price = "TAKE_PROFIT", tp
        if reason is None:
            return None
        pnl = _pnl(pos["side"], pos["avg_entry"], exit_price, pos.get("qty") or QTY)
        acct["daily_pnl"] = round(acct.get("daily_pnl", 0.0) + pnl, 2)
        acct["total_pnl"] = round(acct.get("total_pnl", 0.0) + pnl, 2)
        acct["position"] = _flat()
        row = await _ledger(acct, {
            "action": f"EXIT_{pos['side']}", "exit_reason": reason,
            "qty": pos.get("qty") or QTY, "fill_price": exit_price,
            "exit_pnl": pnl, "daily_pnl": acct["daily_pnl"],
            "resulting_position": acct["position"],
        })
        await _save(acct)
        return row

    @router.get("/me")
    async def my_training(request: Request):
        user = await get_current_user(request, db)
        async with _lock:
            acct = await _account(user["user_id"])
            price = await price_fn()
            exit_row = await _check_bracket(acct, price)
            out = public_account(acct, price)
            out["bracket_exit"] = exit_row
            return out

    # Canonical path is /training/ledger (what the dashboard frontend
    # calls); /training/me/ledger is an alias for clients built against
    # that spelling, so the two can never drift into a 404 mismatch.
    # Both are session-scoped to the caller's own ledger only.
    @router.get("/ledger")
    @router.get("/me/ledger")
    async def my_ledger(request: Request, limit: int = Query(50, ge=1, le=200)):
        user = await get_current_user(request, db)
        rows = await (db[LEDGER]
                      .find({"user_id": user["user_id"]}, {"_id": 0})
                      .sort("ts", -1).limit(limit).to_list(length=limit))
        return {"mode": "STUDENT_TRAINING", "paper_only": True,
                "entries": rows, "count": len(rows)}

    @router.post("/order")
    async def training_order(body: TrainingOrderIn, request: Request):
        user = await get_current_user(request, db)
        action = validate_order(body)
        async with _lock:
            acct = await _account(user["user_id"])
            price = await price_fn()
            if not price:
                raise HTTPException(
                    status_code=503,
                    detail="No server MNQ price available — training "
                           "fills never use a client-supplied price.")
            await _check_bracket(acct, price)
            pos = acct.get("position") or _flat()

            if action == "CLOSE":
                if not pos.get("side"):
                    raise HTTPException(status_code=400,
                                        detail="No open training position to close.")
                pnl = _pnl(pos["side"], pos["avg_entry"], price,
                           pos.get("qty") or QTY)
                acct["daily_pnl"] = round(acct.get("daily_pnl", 0.0) + pnl, 2)
                acct["total_pnl"] = round(acct.get("total_pnl", 0.0) + pnl, 2)
                acct["position"] = _flat()
                row = await _ledger(acct, {
                    "action": f"CLOSE_{pos['side']}", "qty": pos.get("qty") or QTY,
                    "fill_price": price, "exit_pnl": pnl,
                    "daily_pnl": acct["daily_pnl"],
                    "resulting_position": acct["position"],
                })
                await _save(acct)
                return {"ok": True, "order": row,
                        "account": public_account(acct, price)}

            # BUY / SELL entry (own training position only)
            if acct.get("daily_pnl", 0.0) <= MAX_DAILY_LOSS:
                raise HTTPException(
                    status_code=423,
                    detail="Training daily max loss ($600) reached — "
                           "entries locked for this training session. "
                           "Reset your own training session to practice again.")
            if pos.get("side"):
                raise HTTPException(
                    status_code=400,
                    detail="Training position already open — CLOSE it "
                           "before a new entry (1 MNQ, no stacking).")
            sl = body.sl_ticks if body.sl_ticks is not None else DEFAULT_SL_TICKS
            tp = body.tp_ticks if body.tp_ticks is not None else DEFAULT_TP_TICKS
            side = "LONG" if action == "BUY" else "SHORT"
            acct["position"] = {
                "side": side, "qty": QTY, "avg_entry": round(price, 2),
                "sl_price": _bracket(action, price, sl, True),
                "tp_price": _bracket(action, price, tp, False),
                "opened_at": _now(),
            }
            acct["daily_trades"] = acct.get("daily_trades", 0) + 1
            acct["total_trades"] = acct.get("total_trades", 0) + 1
            row = await _ledger(acct, {
                "action": action, "qty": QTY, "fill_price": round(price, 2),
                "sl_ticks": sl, "tp_ticks": tp,
                "planned_risk_usd": round(sl * TICK_POINTS * POINT_VALUE, 2),
                "daily_pnl": acct.get("daily_pnl", 0.0),
                "resulting_position": acct["position"],
            })
            await _save(acct)
            return {"ok": True, "order": row,
                    "account": public_account(acct, price)}

    @router.post("/reset")
    async def reset_my_training(request: Request):
        """Reset ONLY the caller's training session. Ledger history is
        kept under the prior session_id; the operator session and
        every other student are untouched."""
        user = await get_current_user(request, db)
        async with _lock:
            acct = await _account(user["user_id"])
            if (acct.get("position") or {}).get("side"):
                raise HTTPException(
                    status_code=400,
                    detail="Close your training position before resetting.")
            prior = acct.get("session_id")
            acct["session_id"] = str(uuid.uuid4())
            acct["position"] = _flat()
            acct["daily_pnl"] = 0.0
            acct["daily_trades"] = 0
            row = await _ledger(acct, {
                "action": "TRAINING_SESSION_RESET",
                "prior_session_id": prior, "daily_pnl": 0.0,
                "resulting_position": acct["position"],
            })
            await _save(acct)
            price = await price_fn()
            return {"ok": True, "order": row,
                    "account": public_account(acct, price)}

    return router
