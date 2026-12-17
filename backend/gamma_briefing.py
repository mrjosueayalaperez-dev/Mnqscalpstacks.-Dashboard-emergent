"""M&Q Gamma Briefing — morning brief + evening recap + chart levels.

Our own module (not a paid add-on). Supporting context ONLY:
trade_permission always False, never a signal, never arms/approves/trades.
Delayed data is labeled in every output (EN + ES). Email format is
generated for founder approval — this module NEVER sends email.
Levels are never fabricated: NO_DATA in, NO_DATA out.
"""
RISK_EN = "Futures trading involves substantial risk of loss. Educational context only, not financial advice, no profit promise."
RISK_ES = "Operar futuros implica un riesgo sustancial de pérdida. Contexto educativo solamente, no es asesoría financiera, sin promesa de ganancias."

def _fmt(x):
    return f"{x:,.2f}" if isinstance(x, (int, float)) else "—"

def chart_levels(levels, mnq_price=None):
    """Horizontal-line payload for dashboard/TradingView-style charts."""
    base = {"status": levels.get("status", "NO_DATA"), "supporting_only": True,
            "trade_permission": False, "source": levels.get("source"),
            "as_of": levels.get("as_of"), "data_honesty": levels.get("data_honesty"),
            "delayed": True, "lines": []}
    if levels.get("status") != "OK_DELAYED":
        base["note"] = levels.get("note", "Gamma NO_DATA; no lines drawn, levels not fabricated.")
        return base
    nq = levels.get("nq_estimate") or {}
    spot_nq = mnq_price
    em_qqq = levels.get("expected_move")
    scale = None
    if nq.get("call_wall") and levels.get("call_wall"):
        scale = nq["call_wall"] / levels["call_wall"]
    em_nq = round(em_qqq * scale, 2) if (em_qqq and scale) else None
    defs = [
        ("CALL_WALL", "Call Wall / Muro de calls", nq.get("call_wall"), "#f59e0b", "solid"),
        ("PUT_WALL", "Put Wall / Muro de puts", nq.get("put_wall"), "#38bdf8", "solid"),
        ("GAMMA_FLIP", "Gamma Flip", nq.get("gamma_flip"), "#a78bfa", "dashed"),
    ]
    if spot_nq and em_nq:
        defs += [("EXPECTED_MOVE_UP", "Expected Move + / Movimiento esperado +",
                  round(spot_nq + em_nq, 2), "#94a3b8", "dotted"),
                 ("EXPECTED_MOVE_DOWN", "Expected Move − / Movimiento esperado −",
                  round(spot_nq - em_nq, 2), "#94a3b8", "dotted")]
    base["lines"] = [{"id": i, "label": lbl, "price_nq_estimate": p,
                      "color": c, "style": s, "estimate": True}
                     for i, lbl, p, c, s in defs if p]
    base.update(regime=levels.get("regime"),
                net_gex_usd_per_1pct=levels.get("net_gex_usd_per_1pct"),
                mnq_price=mnq_price, expected_move_nq_estimate=em_nq)
    return base

def _body(levels, kind, lang):
    es = lang == "es"
    title = {"morning": ("Resumen Gamma de la mañana" if es else "Morning Gamma Brief"),
             "evening": ("Recap Gamma de la tarde" if es else "Evening Gamma Recap")}[kind]
    head = f"M&Q {title} — QQQ→MNQ"
    if levels.get("status") != "OK_DELAYED":
        msg = ("SIN DATOS — niveles no fabricados." if es else "NO DATA — levels not fabricated.")
        return f"{head}\n{msg}\n{levels.get('note','')}\n{RISK_ES if es else RISK_EN}"
    nq = levels.get("nq_estimate") or {}
    delayed = ("Datos retrasados (sesión previa / ~15 min según fuente)"
               if es else "Delayed data (previous session / ~15 min by source)")
    lines = [head, delayed + " · " + (levels.get("data_honesty") or ""),
             f"{'Régimen' if es else 'Regime'}: {levels.get('regime')} · Net GEX ${levels.get('net_gex_usd_per_1pct'):,}/1%",
             f"Call wall: QQQ {_fmt(levels.get('call_wall'))} (NQ ~{_fmt(nq.get('call_wall'))})",
             f"Put wall: QQQ {_fmt(levels.get('put_wall'))} (NQ ~{_fmt(nq.get('put_wall'))})",
             f"Gamma flip: QQQ {_fmt(levels.get('gamma_flip'))} (NQ ~{_fmt(nq.get('gamma_flip'))})",
             f"{'Movimiento esperado' if es else 'Expected move'}: ±{_fmt(levels.get('expected_move'))} QQQ"]
    if kind == "evening":
        lines.append("Cierre: niveles para mañana se recalculan con el OI nocturno; no reutilizar sin verificar."
                     if es else
                     "Close: tomorrow's levels recalculate on overnight OI; do not reuse unverified.")
    lines.append("Contexto de apoyo solamente — nunca permiso para operar." if es
                 else "Supporting context only — never trade permission.")
    lines.append(RISK_ES if es else RISK_EN)
    return "\n".join(lines)

def brief_email(levels, kind="morning"):
    """Email-format brief/recap EN+ES for founder approval. Never sent here."""
    assert kind in ("morning", "evening")
    subj = ("M&Q Gamma — Evening Recap (delayed, context only)" if kind == "evening"
            else "M&Q Gamma — Morning Brief 7:30 AM ET (delayed, context only)")
    return {"kind": kind, "subject": subj,
            "body_en": _body(levels, kind, "en"), "body_es": _body(levels, kind, "es"),
            "status": levels.get("status"), "source": levels.get("source"),
            "as_of": levels.get("as_of"), "delayed": True,
            "send_requires_founder_approval": True, "sent": False,
            "supporting_only": True, "trade_permission": False}

def recap_due(now_et):
    """Evening recap window 4:00-4:59 PM ET weekdays (after 3:30 flatten)."""
    return now_et.weekday() < 5 and now_et.hour == 16
