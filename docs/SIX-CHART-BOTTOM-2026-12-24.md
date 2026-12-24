# Six charts 3+3 — Dec 24, 2026 founder laptop
Founder: bottom only two display, add missing one, six total 3 top 3 bottom.
Diagnosis: SixChartGrid already 3+3, but below it LiveTerminalChart rendered
a duplicate ES+MES 2-chart SPX500 proxy panel — the "only two at bottom".
Default was also ES top / MNQ bottom (saved v2 key).
Fix: remove duplicate 2-chart panel (six total only); default MNQ top x3 /
ES bottom x3 with fresh six_chart_top_v3 key; explicit
repeat(3,minmax(0,1fr)) rows; desktop cell 300/320px so both rows fit.
MNQ 1m trigger levels journal/signal only; ES monitor only, no copied levels.
Tests 11/11 (new 4 + updated Dec23 7). Paper only, no merge without tap.
Rollback: delete branch pre-merge / revert merge post-merge.
