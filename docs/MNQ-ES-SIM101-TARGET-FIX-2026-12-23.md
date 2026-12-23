# MNQ+ES target fix — Dec 23, 2026
Diagnosis: SHORT 1 MNQ @27778.25 (Dec 22 8:33 PM ET) target 26304.50 =
stale supplied low 26818.75 − stale width 514.25. Breakout fallback used
supplied range, not operative inner/outer tier.
Fix: reversal = opposite operative boundary; breakout = outer swing line
only if beyond price and within 2× operative width, else measured move
off operative tier width. Stale supplied never used for target.
Triggers: MNQ and ES both evaluated (ES confirmation/divergence warning,
Gate-5 doctrine); both route to NinjaTrader Sim101 paper only — not
TradingView, no live/Apex. $369/-$600, 1 contract, stop never widened.
Not deployed while position open; founder merge/deploy approval required.
AddOn compile + Sim101 handshake still owed on founder Windows machine.
