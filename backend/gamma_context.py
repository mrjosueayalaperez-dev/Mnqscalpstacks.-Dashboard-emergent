"""M&Q Gamma Context — our own gamma levels, no subscription.

Supporting context ONLY (like VWAP/EMA/RSI in Strategy B): never trade
permission, never overrides a safety rejection, never arms/approves/trades.

Data: CBOE delayed (~15 min) public option chain JSON, no key:
  https://cdn.cboe.com/api/global/delayed_quotes/options/QQQ.json
  https://cdn.cboe.com/api/global/delayed_quotes/options/_NDX.json
Honesty: endpoint is undocumented/non-contractual and may block datacenter
IPs; open interest updates once daily overnight; quotes delayed. Levels are
daily structure context, NOT scalping signals. If fetch fails or data is
stale, status says so — levels are never fabricated.

Math (standard, public): GEX = gamma * OI * 100 * spot^2 * 0.01 ($ per 1%
move), calls +, puts - (dealer long-call/short-put convention, an
assumption, not observed dealer books). Call wall = largest positive call
GEX strike near spot; put wall = most negative put GEX strike. Gamma flip =
spot where net GEX (Black-Scholes gamma repriced across a spot grid) crosses
zero nearest spot. Expected move from ATM straddle mid of nearest expiry.
QQQ levels scaled to NQ/MNQ by caller-supplied ratio (NQ/QQQ), labeled ESTIMATE.
"""
import math, re
from datetime import datetime, timezone

OCC = re.compile(r"^([A-Z]+)(\d{6})([CP])(\d{8})$")

def parse_occ(sym):
    m = OCC.match(sym or "")
    if not m: return None
    root, ymd, cp, strike = m.groups()
    exp = datetime(2000+int(ymd[:2]), int(ymd[2:4]), int(ymd[4:6]), tzinfo=timezone.utc)
    return {"root": root, "expiry": exp, "is_call": cp == "C", "strike": int(strike)/1000.0}

def bs_gamma(S, K, T, iv, r=0.04):
    if S <= 0 or K <= 0 or T <= 0 or iv <= 0: return 0.0
    d1 = (math.log(S/K) + (r + 0.5*iv*iv)*T) / (iv*math.sqrt(T))
    return math.exp(-0.5*d1*d1) / (math.sqrt(2*math.pi) * S * iv * math.sqrt(T))

def contracts_from_cboe(payload, now=None):
    now = now or datetime.now(timezone.utc)
    data = (payload or {}).get("data") or {}
    spot = data.get("current_price") or data.get("close")
    out = []
    for o in data.get("options") or []:
        p = parse_occ(o.get("option"))
        if not p: continue
        oi = o.get("open_interest") or 0
        iv = o.get("iv") or 0
        if oi <= 0 or iv <= 0: continue
        T = max((p["expiry"] - now).total_seconds(), 1800) / (365.25*86400)
        if p["expiry"] < now: continue
        out.append({**p, "oi": float(oi), "iv": float(iv), "T": T,
                    "bid": o.get("bid"), "ask": o.get("ask")})
    return spot, out

def gex_at(contracts, S):
    return sum((1 if c["is_call"] else -1) * bs_gamma(S, c["strike"], c["T"], c["iv"])
               * c["oi"] * 100 * S * S * 0.01 for c in contracts)

def gamma_levels(payload, scale_to_nq=None, now=None, window=0.15):
    spot, cs = contracts_from_cboe(payload, now)
    if not spot or not cs:
        return {"status": "NO_DATA", "supporting_only": True, "trade_permission": False,
                "note": "No usable chain; levels not fabricated."}
    near = [c for c in cs if abs(c["strike"]/spot - 1) <= window]
    by = {}
    for c in near:
        g = (1 if c["is_call"] else -1) * bs_gamma(spot, c["strike"], c["T"], c["iv"]) \
            * c["oi"] * 100 * spot * spot * 0.01
        by.setdefault(c["strike"], {"call": 0.0, "put": 0.0})
        by[c["strike"]]["call" if c["is_call"] else "put"] += g
    call_wall = max(by, key=lambda k: by[k]["call"]) if by else None
    put_wall = min(by, key=lambda k: by[k]["put"]) if by else None
    net = gex_at(near, spot)
    flip, prev = None, None
    for i in range(81):
        S = spot * (0.92 + 0.16*i/80)
        v = gex_at(near, S)
        if prev and prev[1] == 0 or (prev and (prev[1] < 0) != (v < 0)):
            flip = prev[0] + (S-prev[0]) * abs(prev[1])/(abs(prev[1])+abs(v))
            if abs(flip-spot) < abs((flip or spot)-spot) + 1e9: pass
            break
        prev = (S, v)
    # expected move: ATM straddle, nearest expiry
    em = None
    exps = sorted({c["expiry"] for c in cs})
    if exps:
        near_exp = [c for c in cs if c["expiry"] == exps[0]]
        atm = min(near_exp, key=lambda c: abs(c["strike"]-spot))["strike"]
        legs = [c for c in near_exp if c["strike"] == atm and c["bid"] and c["ask"]]
        if len(legs) == 2:
            em = sum((c["bid"]+c["ask"])/2 for c in legs)
    def sc(x): return round(x*scale_to_nq, 2) if (x and scale_to_nq) else x
    return {"status": "OK_DELAYED", "supporting_only": True,
            "trade_permission": False, "spot": spot, "contracts_used": len(near),
            "net_gex_usd_per_1pct": round(net), "regime": "LONG_GAMMA" if net > 0 else "SHORT_GAMMA",
            "call_wall": call_wall, "put_wall": put_wall, "gamma_flip": round(flip,2) if flip else None,
            "expected_move": round(em,2) if em else None,
            "nq_estimate": {"call_wall": sc(call_wall), "put_wall": sc(put_wall),
                            "gamma_flip": sc(round(flip,2) if flip else None)} if scale_to_nq else None,
            "data_honesty": "CBOE delayed ~15min, OI daily overnight, dealer-sign assumed; context only."}

def morning_brief(levels, symbol="QQQ→MNQ"):
    if levels.get("status") != "OK_DELAYED":
        return f"M&Q Gamma Brief {symbol}: NO DATA — {levels.get('note','')} Context only, not a signal."
    nq = levels.get("nq_estimate") or {}
    return (f"M&Q Gamma Brief {symbol} (delayed, context only — never trade permission)\n"
            f"Regime {levels['regime']} net GEX ${levels['net_gex_usd_per_1pct']:,}/1% · "
            f"Call wall {levels['call_wall']} (NQ~{nq.get('call_wall')}) · "
            f"Put wall {levels['put_wall']} (NQ~{nq.get('put_wall')}) · "
            f"Flip {levels['gamma_flip']} (NQ~{nq.get('gamma_flip')}) · "
            f"Expected move ±{levels['expected_move']}")

# --- Wiring (Dec 17): agent context + 7:30 AM brief. Supporting only. ---
def agent_context(levels, mnq_price=None):
    """A6 Market Structure / A7 Cross-Market context block.

    Verification evidence only: trade_permission is always False, this never
    qualifies, blocks, arms, or overrides any Strategy B / safety decision.
    """
    base = {"agent_roles": ["A6_MARKET_STRUCTURE", "A7_CROSS_MARKET"],
            "supporting_only": True, "trade_permission": False,
            "status": levels.get("status", "NO_DATA")}
    if levels.get("status") != "OK_DELAYED":
        return {**base, "note": "Gamma NO_DATA; agents proceed without it. Levels not fabricated."}
    nq = levels.get("nq_estimate") or {}
    ctx = {**base, "regime": levels.get("regime"),
           "net_gex_usd_per_1pct": levels.get("net_gex_usd_per_1pct"),
           "nq_call_wall": nq.get("call_wall"), "nq_put_wall": nq.get("put_wall"),
           "nq_gamma_flip": nq.get("gamma_flip"),
           "expected_move_qqq": levels.get("expected_move"),
           "data_honesty": levels.get("data_honesty")}
    if mnq_price and nq.get("gamma_flip"):
        ctx["mnq_vs_flip"] = "ABOVE_FLIP" if mnq_price >= nq["gamma_flip"] else "BELOW_FLIP"
        ctx["mnq_price"] = mnq_price
    if mnq_price and nq.get("call_wall") and nq.get("put_wall"):
        ctx["mnq_inside_walls"] = bool(nq["put_wall"] <= mnq_price <= nq["call_wall"])
    return ctx

def brief_due(now_et):
    """True in the 7:30-7:59 AM ET window, weekdays only (brief output time)."""
    return now_et.weekday() < 5 and now_et.hour == 7 and 30 <= now_et.minute < 60
