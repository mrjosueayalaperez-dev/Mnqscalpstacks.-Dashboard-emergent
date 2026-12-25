# Intelligence Chart defect fixes — Dec 25, 2026 (screenshot)
Observe-only / DISPLAY-ONLY. Strategy B, $369/-$600 untouched. Delayed labeled.
1. BALANCE regime + BREAK_LONG plan conflict: decision WAIT (ESPERAR), breakout plan + mid-zone entry marker suppressed, header shows WAIT — CONFLICT. CHOPPY same; TRENDING against plan direction same.
2. Right-axis labels (OR-H/L/MID/BAL/ENTRY/STOP/TP1/TP2) de-collided via layoutLabels (14px min gap, clamped, leader ticks); marker labels clamped inside chart.
3. Price domain capped: candles+OR core, plan/bands expand max 35% of core range per side; far TP2/stop render at edge with ↑/↓ off-chart arrow instead of compressing candles.
Tests: intelligenceChartDec25 7/7.
