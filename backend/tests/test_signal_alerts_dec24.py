import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from signal_alerts import build_signal_alerts

def row(seq, kind, **entry):
    return {"seq": seq, "ts": "2026-12-24T09:00:00+00:00",
            "signal_id": f"s{seq}", "kind": kind, "entry": entry}

ROWS = [
    row(1, "EXECUTION", action="BUY", symbol="MNQ", fill_price=28100.0,
        sl_price=28050.0, tp_price=28180.0, daily_pnl=0.0,
        resulting_position={"side": "LONG", "qty": 1}),
    row(2, "REJECTION", reason="NOT_QUALIFIED"),
    row(3, "REJECTION", reason="AUTOMATION_PAUSED"),
    row(4, "EXIT", action="EXIT_LONG", fill_price=28191.75, daily_pnl=97.5,
        resulting_position={"side": None, "qty": 0}),
    row(5, "ANALYST_RANGE_PROPOSAL"),
]

def test_alerts():
    out = build_signal_alerts(ROWS, discord_configured=False)
    kinds = [a["kind"] for a in out["alerts"]]
    assert kinds == ["EXIT", "BLOCKED", "EXECUTION"], kinds
    assert out["routine_rejections_not_alerted"] == 1
    assert out["can_place_orders"] is False
    assert out["discord_configured"] is False
    assert "DISCORD_WEBHOOK_URL" in out["discord_note_en"]
    assert out["alerts"][0]["label_es"] == "SALIDA PAPER"
    assert out["alerts"][0]["daily_pnl"] == 97.5

if __name__ == "__main__":
    test_alerts(); print("1/1 pass")
