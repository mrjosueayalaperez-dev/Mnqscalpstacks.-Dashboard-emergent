# VWAP Bands (green/yellow) — Dec 25, 2026

Founder ask: bands from the 15s-scalping screenshot ("test of the Bands"),
green + yellow, on the intelligence chart box. Last dashboard touch.

- Session VWAP anchored 9:30 ET, hlc3, volume-weighted SD bands 1/2/3
  (`vwapBands.js`, pure). TWAP fallback labeled when no volume.
- Chart: GREEN inner zone ±1σ, YELLOW outer ±1–2σ (2–3σ lighter),
  VWAP white line; band values row under chart. MNQ/ES, EN/ES.
- States: TEST_OF_BANDS / RECLAIM_TOWARD_VWAP / REJECT_AT_BAND /
  STRETCHED_BEYOND_2SD, fade-to-VWAP DISPLAY-ONLY.
- Observe-only, delayed labeled, can_place_orders=false, execution=NONE,
  Strategy B and $369/-$600 untouched, no backend change.
- Stacked on #162 (intelligence chart); rebase onto main after #162 merges.
- Tests: node --test frontend/tests/vwapBandsDec25.test.js 4/4.
- Limitations: delayed bars differ from TradingView 15s; device test owed.
