# Six-Chart Vision — Dec 23, 2026
Founder: six charts displaying; top three indicators, bottom three entry/stop/TP1/TP2; MNQ top / ES bottom or vice versa (switchable, persisted).
Built: sixChartLayout.js (pure), SixChartGrid.js wired into LiveTerminalChart SIGNAL view, tests.
Honest feeds: MNQ native = delayed supplied tape (not live CME) with live paper signal levels; ES = SPX500 CFD proxy embed labeled not ES futures. Backend /operator/candles ignores symbol=ES (returns MNQ, verified Dec 23) — ES native candles + ES entry levels await an ES feed/signal; levels never copied from MNQ or invented.
Paper only $369/-$600. No deploy mid-position. BUILT != DEPLOYED != VALIDATED; device acceptance owed.
