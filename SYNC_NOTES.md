# MNQ Live Feed — Symbol & Architecture Notes

> **Correction — Nov 22, 2026 (Zelator-inspection correction):** Earlier revisions of this document described the embedded TradingView chart as the official Advanced Chart widget pointing at `CME_MINI:MNQ1!` and called it "visual ground truth." That described an earlier/intended configuration, **not the shipped default**. The shipped embed (`frontend/src/lib/tvEmbedUrl.js`) defaults to **`CAPITALCOM:US100`** — a Nasdaq-100 **CFD proxy**, labeled in code as "Proxy: US100 CFD (not MNQ futures)" — because TradingView blocks CME futures symbols in anonymous embeds. The embedded chart is a **display proxy only**: it is not MNQ futures market data and is never a ground-truth source for prices, fills, or validation. Changing the default symbol is a **pending founder decision** (the founder's own TradingView layout uses the real MNQ feed). The sections below have been reconciled to the implementation.

## The Desync You Hit (and the Fix)

**Before:** The cockpit price was `18,500` while TradingView showed `~29,520`.

**Root cause:**
1. `/api/futures/mnq` returned a **synthetic mock** seeded with a hardcoded baseline `18500.0`.
2. The lightweight-charts panel generated its own walk from that same fake base.
3. Order fills used the same hardcoded 18,500 as the simulated fill price.
4. None of these touched real market data, so they could never reflect TradingView.

**After (Feb 2026 fix):**
1. `/api/futures/mnq` now hits **Yahoo Finance NQ=F** in real time (CME continuous front month — NQ and MNQ trade at the *same price*; MNQ is just 1/10th contract size).
2. The chart panel is a **TradingView `widgetembed` iframe** whose shipped default symbol is `CAPITALCOM:US100` — a real-time Nasdaq-100 **CFD proxy** that tracks the index, labeled in code as "Proxy: US100 CFD (not MNQ futures)". TradingView blocks CME futures symbols (`CME_MINI:MNQ1!`) in anonymous embeds, so the true MNQ contract cannot be the anonymous-embed default; `CME_MINI:MNQ1!` remains available only via the `REACT_APP_TV_SYMBOL` override with a licensed/authenticated embed. The proxy chart is **display context only** — it is not MNQ futures data, and small CFD-vs-futures differences are possible, so it is never a ground-truth source.
3. WebSocket `/api/ws/mnq` broadcasts new ticks ~every 3s to all connected operator cockpits (single fetcher, many subscribers).
4. Operator order fills now use the **live cached price**, so journal entries, P&L, and bracket SL/TP calculations all align with the real market.

## Symbol Mapping

| Surface         | Symbol             | Notes                                              |
| --------------- | ------------------ | -------------------------------------------------- |
| TradingView embed (shipped default) | `CAPITALCOM:US100` | Nasdaq-100 CFD proxy — display only, NOT MNQ futures data |
| TradingView (intended / override)   | `CME_MINI:MNQ1!`   | True continuous front-month; blocked in anonymous embeds — requires `REACT_APP_TV_SYMBOL` + licensed embed; default-symbol change is a pending founder decision |
| NinjaTrader ATI | `MNQ 03-26`        | Quarterly format: `MMM YY`. March 2026 = MNQH26    |
| Yahoo Finance   | `NQ=F`             | E-mini front month; same price as MNQ              |
| Our backend     | `MNQ`              | Logical symbol; mapped to NQ=F upstream            |

### Quarterly Rollover
MNQ rolls every 3 months: **H** (Mar), **M** (Jun), **U** (Sep), **Z** (Dec).
TradingView's `MNQ1!` auto-rolls; Yahoo's `NQ=F` auto-rolls; **NinjaTrader does not** — when you wire Phase 2 you must rebuild the contract string each cycle (e.g. switch from `MNQ 03-26` → `MNQ 06-26` after Mar expiry).

A safe rule: when the cockpit detects today's date is within 5 trading days of expiry, the backend should flip the NinjaTrader symbol and emit a roll-over event in the journal.

## Live Feed Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│ Browser (React)                                                  │
│ ┌──────────────────────────────┐  ┌──────────────────────────┐   │
│ │ TradingView embed widget     │  │ useMnqLive() hook        │   │
│ │  symbol: CAPITALCOM:US100    │  │  - WebSocket primary     │   │
│ │  studies: EMA9 EMA21 VWAP    │  │  - REST fallback every 8s│   │
│ │  CFD proxy feed (display)    │  │  - Exponential reconnect │   │
│ └──────────────────────────────┘  └────────────┬─────────────┘   │
│        (display proxy — NOT ground truth)      │                 │
└────────────────────────────────────────────────┼─────────────────┘
                                                 │ wss://…/api/ws/mnq
┌────────────────────────────────────────────────▼─────────────────┐
│ FastAPI backend                                                  │
│ ┌──────────────────────────────────────────────────────────────┐ │
│ │ TickBroker (single fan-out task)                             │ │
│ │   poll Yahoo every 3s → broadcast to all sockets             │ │
│ └──────────────────────────────────────────────────────────────┘ │
│        │                                                         │
│        ▼                                                         │
│ ┌──────────────────────────────┐  ┌──────────────────────────┐   │
│ │ /api/futures/mnq (REST)      │  │ /api/operator/order      │   │
│ │  returns last cached snap    │  │  uses live price as fill │   │
│ └──────────────────────────────┘  └──────────────────────────┘   │
└──────────────────────────────────────────────────────────────────┘
                                                 │
                                                 ▼
                              Yahoo Finance NQ=F (CME real-time)
```

## Synchronization Safeguards

1. **Single source of truth:** Yahoo fetcher is the *only* writer of `_last_tick`. Order fills, REST snapshot, and WebSocket frames all read from the same cache.
2. **Stale-tick refusal:** If `get_last()` returns no price *and* a fresh fetch fails, `/api/operator/order` returns **503** instead of filling at a fake price.
3. **Chart is display only:** The TradingView embed bypasses our backend entirely and renders the `CAPITALCOM:US100` CFD proxy — it can differ slightly from MNQ futures and must never be treated as ground truth. The operative price record is the backend's own feed (Yahoo `NQ=F` cache and TradingView webhook prices), never the embedded chart.
4. **WS dropouts:** Frontend hook auto-reconnects with exponential backoff; REST poll every 8s keeps the panels alive even with no WebSocket.
5. **Cache freshness:** Each tick stamped with `fetched_at`; `stale: true` flag flips when Yahoo errors so the UI can warn the operator.

## What Was Removed / Deprecated

- `LiveChart.js` (lightweight-charts custom chart) — kept on disk but no longer mounted
- Synthetic candle generator and `MNQ_MOCK_BASE_PRICE` env var (never added — we went straight to real)
- The 4-second `setInterval(refreshMNQ, 4000)` REST polling — replaced by WebSocket primary

## Phase 2 Hand-off (NinjaTrader ATI)

When you wire the ATI bridge:
1. The cockpit's BUY/SELL flow already validates server-side. Add an `ati_writer.py` module that emits the OIF (`Documents/NinjaTrader 8/incoming/`) file *after* validation passes.
2. The OIF format we'll target: `PLACE;{account};{symbol};{side};{qty};MARKET;0;0;DAY;;{atm_template};{order_id};;;`
3. Phase 3 watches `outgoing/` for fills and reconciles them against the cockpit's local position state.
4. Until ATI is live, the cockpit's `position` field is the simulator's belief — broker truth wins when the bridge connects.

## Optional: Pine Script for True Chart Drawings

> **Note (Nov 22, 2026):** This section predates the shipped embed. The shipped `widgetembed` iframe displays the `CAPITALCOM:US100` proxy symbol, and per-symbol persistence applies to whatever symbol the chart shows — so references below to persistence for `CME_MINI:MNQ1!` describe the intended MNQ configuration, not the shipped proxy default. Custom Pine also cannot load inside the anonymous embed itself; use the founder's own TradingView layout (real MNQ feed) for drawn levels.

The Advanced Chart **embed widget** can't draw shapes via JS (no programmatic API — that's the paid Charting Library). But the widget itself has a Pine editor button. Paste the script below into it once and TradingView will save the indicator per-symbol so it persists for you across sessions:

```pine
//@version=5
indicator("MNQ Scalp Stacks — Key Levels", overlay=true)

// === Prior Day H/L/C (anchored to daily timeframe) ===
pdh = request.security(syminfo.tickerid, "D", high[1])
pdl = request.security(syminfo.tickerid, "D", low[1])
pdc = request.security(syminfo.tickerid, "D", close[1])

// === Today's session open ===
sess_open = ta.valuewhen(ta.change(time("D")) != 0, open, 0)

// === Plot dashed levels ===
plot(pdh,       title="PDH",   color=color.new(color.red,    0), style=plot.style_linebr, linewidth=2)
plot(pdl,       title="PDL",   color=color.new(color.green,  0), style=plot.style_linebr, linewidth=2)
plot(pdc,       title="PDC",   color=color.new(color.gray,   0), style=plot.style_linebr, linewidth=1)
plot(sess_open, title="OPEN",  color=color.new(color.yellow, 0), style=plot.style_linebr, linewidth=1)

// === Labels (right-edge) ===
if barstate.islast
    label.new(bar_index + 2, pdh, "PDH " + str.tostring(pdh, "#.##"), style=label.style_label_left, color=color.new(color.red, 80),   textcolor=color.white, size=size.small)
    label.new(bar_index + 2, pdl, "PDL " + str.tostring(pdl, "#.##"), style=label.style_label_left, color=color.new(color.green, 80), textcolor=color.white, size=size.small)
    label.new(bar_index + 2, pdc, "PDC " + str.tostring(pdc, "#.##"), style=label.style_label_left, color=color.new(color.gray, 80),  textcolor=color.white, size=size.small)
```

How to add it once:
1. Inside the cockpit chart, click the `{}` Pine Editor button at the top of the TradingView widget toolbar
2. Paste the script above → Save → Add to chart
3. TradingView persists it for `CME_MINI:MNQ1!` so it appears automatically every time you open the cockpit

The cockpit's `KeyLevels` strip above the chart shows the same numbers regardless, with live tick-distances and traffic-light coloring (yellow = within 5 points, red = above current = resistance, green = below current = support).
