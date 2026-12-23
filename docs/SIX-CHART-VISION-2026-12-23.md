# Six-Chart Vision — Dec 23, 2026 (fix: 3 top / 3 bottom operational)
Founder: "bottom three charts still display only, need fully operational"
+ "top only two visible, need three top three bottom."
Root causes: grid was 1-col below lg (stacked/clipped), six-chart sat
below the two-card ES/MES panel, bottom ES row was a SPX500 proxy iframe
with no levels, and /operator/candles ignored symbol=ES (returned MNQ).
Fix: explicit top/bottom rows, grid-cols-3 at every width, min-w-0,
six-chart first in the terminal (terminal_tf_v4 defaults SIGNAL),
default ES top x3 indicators / MNQ bottom x3 entry-stop-TP1-TP2
(vice-versa orientation, swap persisted six_chart_top_v2). All six
native/operational: ES = delayed Yahoo ES=F candles via
/operator/candles?symbol=ES (unknown symbols 400, MNQ never relabeled
as ES; frontend also refuses symbol mismatch), MNQ = delayed supplied
tape. Bottom MNQ levels: live paper journal position first
(entry/stop/official TP, TP2 analytical), else active paper signal
(TP1/TP2 analytical labeled), else AWAITING PAPER SIGNAL. ES entry
levels await ES signal/approval, never copied from MNQ.
Paper only 1 MNQ $369/-$600. Delayed feeds, not live CME.
BUILT != DEPLOYED != VALIDATED; device acceptance owed.
