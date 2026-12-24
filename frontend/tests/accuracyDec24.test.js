const test = require("node:test");
const assert = require("node:assert");
const { pnlSessionSummary } = require(
  "../src/components/dashboard/pnlSessions");
const { buildTradeMarkers } = require(
  "../src/components/dashboard/tradeMarkers");

const exitRow = (sig, ts, pnl, extra = {}) => ({
  seq: sig.length, ts, signal_id: sig, kind: "EXIT",
  entry: { ts, action: "EXIT_LONG", exit_reason: "TAKE_PROFIT",
    exit_pnl: pnl, fill_price: 28000, ...extra },
});
function fixture() {
  const rows = [exitRow("o22", "2026-12-23T09:00:03Z", -74, {
    exit_reason: "TIME_EXIT",
    time_exit: { session_date: "2026-12-22",
      deadline_et: "2026-12-23T04:00:00-05:00" } })];
  const day = [["2026-12-23T14:33:00Z", -74.5],
    ["2026-12-23T14:41:00Z", 110.5], ["2026-12-23T15:20:00Z", -210.5],
    ["2026-12-23T17:44:00Z", 116.5], ["2026-12-23T18:16:00Z", 35.5],
    ["2026-12-23T20:30:00Z", 62]];
  day.forEach(([ts, pnl], i) => rows.push(exitRow(`d${i}`, ts, pnl)));
  [["2026-12-24T00:30:00Z", 50], ["2026-12-24T02:30:00Z", 60],
   ["2026-12-24T04:30:00Z", -22.5]]
    .forEach(([ts, pnl], i) => rows.push(exitRow(`e${i}`, ts, pnl)));
  rows.push(exitRow("flat", "2026-12-24T09:00:09Z", 44.5, {
    exit_reason: "TIME_EXIT",
    time_exit: { session_date: "2026-12-23",
      deadline_et: "2026-12-24T04:00:00-05:00" } }));
  return rows;
}

test("Dec 23 day 6 exits +39.50, calendar 10 +53", () => {
  const s = pnlSessionSummary(fixture(), "2026-12-23");
  assert.deepEqual([s.daySession.exits, s.daySession.pnl], [6, 39.5]);
  assert.deepEqual([s.calendarDay.exits, s.calendarDay.pnl], [10, 53]);
  assert.equal(s.daySession.winRate, Math.round(4 / 6 * 10000) / 10000);
});
test("overnight Dec23-24 4 exits +132; Dec24 calendar 1 +44.50", () => {
  const s = pnlSessionSummary(fixture(), "2026-12-24");
  assert.deepEqual([s.overnightSession.exits,
    s.overnightSession.pnl], [4, 132]);
  assert.deepEqual([s.calendarDay.exits, s.calendarDay.pnl], [1, 44.5]);
  assert.equal(s.daySession.exits, 0);
});
test("markers trace journal, TP2 never invented", () => {
  const out = buildTradeMarkers([
    { seq: 1, signal_id: "s1", kind: "EXECUTION",
      entry: { ts: "2026-12-23T14:00:00Z", action: "BUY",
        fill_price: 27900, sl_price: 27850, tp_price: 27950 } },
    exitRow("s1", "2026-12-23T14:30:00Z", 100)]);
  const m = out.markers[0];
  assert.equal(m.complete, true);
  assert.equal(m.tp2, null);
  assert.equal(m.markerId, "journal:s1:1");
  assert.equal(out.canPlaceOrders, false);
});
test("unmatched exit flagged incomplete", () => {
  const out = buildTradeMarkers(
    [exitRow("orphan", "2026-12-23T14:30:00Z", -20)]);
  assert.equal(out.markers[0].complete, false);
  assert.ok(out.markers[0].flags.includes("UNMATCHED_NO_EXECUTION"));
});
