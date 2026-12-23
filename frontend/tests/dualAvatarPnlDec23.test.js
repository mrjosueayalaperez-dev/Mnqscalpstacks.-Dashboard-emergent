// Dual Avatar Mimic + journal P&L counters (founder Dec 23, 2026).
// Dec 23 record: day 6 trades 4W/2L +$39.50, overnight -$74.00,
// calendar -$34.50. Per-trade split is a labeled fixture summing to
// the founder-stated day total.
const test = require("node:test");
const assert = require("node:assert/strict");
const { pnlSessionSummary, classifyExit } =
  require("../src/components/dashboard/pnlSessions");
const { classifySyncSource, syncLabel, frameMsForRate, blendViseme,
  smoothViseme, mimicState, ROLE_GUIDANCE, LIMITS } =
  require("../src/components/dashboard/dualAvatarMimic");

const exitRow = (ts, pnl, signal) => ({ kind: "EXIT", signal_id: signal,
  entry: { action: "EXIT_LONG", exit_reason: "TAKE_PROFIT", ts,
    exit_pnl: pnl, bridge: { signal_id: signal } } });

const DEC23 = [
  exitRow("2026-12-23T04:00:00-05:00", -74.0, "overnight-1"),
  exitRow("2026-12-23T09:41:00-05:00", 24.0, "day-1"),
  exitRow("2026-12-23T10:17:00-05:00", 18.5, "day-2"),
  exitRow("2026-12-23T11:03:00-05:00", -11.0, "day-3"),
  exitRow("2026-12-23T13:26:00-05:00", 12.0, "day-4"),
  exitRow("2026-12-23T14:48:00-05:00", -12.0, "day-5"),
  exitRow("2026-12-23T15:30:00-05:00", 8.0, "day-6"),
];

test("Dec 23 reconciliation: day +39.50, overnight -74, calendar -34.50", () => {
  const s = pnlSessionSummary(DEC23, "2026-12-23");
  assert.deepEqual(
    [s.daySession.trades, s.daySession.wins, s.daySession.losses, s.daySession.pnl],
    [6, 4, 2, 39.5]);
  assert.equal(s.overnightSession.pnl, -74);
  assert.equal(s.overnightSession.sessionDate, "2026-12-22");
  assert.equal(s.calendarDay.pnl, -34.5);
  assert.equal(s.calendarDay.trades, 7);
  assert.equal(s.canPlaceOrders, false);
});

test("duplicates and SESSION_RESET never change counters", () => {
  const reset = { kind: "SESSION_RESET",
    entry: { action: "SESSION_RESET", daily_pnl: 0,
      ts: "2026-12-23T16:00:00-05:00" } };
  const s = pnlSessionSummary([...DEC23, DEC23[1], DEC23[0], reset], "2026-12-23");
  assert.equal(s.calendarDay.pnl, -34.5);
  assert.equal(s.daySession.trades, 6);
});

test("evening exit starts tonight's overnight, not the day session", () => {
  const rows = [...DEC23, exitRow("2026-12-23T21:15:00-05:00", 10, "ev-1")];
  const s = pnlSessionSummary(rows, "2026-12-23");
  assert.equal(s.overnightStarting.pnl, 10);
  assert.equal(s.daySession.pnl, 39.5);
  assert.equal(pnlSessionSummary(rows, "2026-12-24").overnightSession.pnl, 10);
});

test("boundaries ET: 04:00 overnight, 15:30 day, 18:00 overnight", () => {
  assert.equal(classifyExit("2026-12-23T04:00:00-05:00").bucket, "overnight");
  assert.equal(classifyExit("2026-12-23T15:30:00-05:00").bucket, "day");
  assert.equal(classifyExit("2026-12-23T18:00:00-05:00").bucket, "overnight");
  assert.equal(classifyExit("2026-12-23T09:00:00Z").bucket, "overnight"); // 04:00 ET
});

test("sync honesty: AUDIO_TIMING only with real phoneme timing", () => {
  assert.equal(classifySyncSource({}), "ESTIMATED_TEXT_TIMELINE");
  assert.equal(classifySyncSource({ boundaryEventsSeen: true }),
    "BOUNDARY_ANCHORED_ESTIMATE");
  assert.equal(classifySyncSource({ phonemeTiming: [{ viseme: "open", atMs: 0 }] }),
    "AUDIO_TIMING");
  assert.equal(classifySyncSource({ phonemeTiming: [{ viseme: "open" }] }),
    "ESTIMATED_TEXT_TIMELINE");
  assert.match(syncLabel("ESTIMATED_TEXT_TIMELINE", "en"), /estimated/i);
  assert.match(syncLabel("ESTIMATED_TEXT_TIMELINE", "es"), /estimada/i);
});

test("mouth timing scales with speech rate; visemes blend", () => {
  assert.equal(frameMsForRate(1), 85);
  assert.ok(frameMsForRate(0.92) > 85); // Enforcer slower -> longer frames
  assert.ok(frameMsForRate(1.3) < 85);
  const mid = blendViseme({ label: "closed", open: 0, width: 0.6, round: 0 },
    { label: "open", open: 0.9, width: 0.72, round: 0.15 }, 0.5);
  assert.equal(mid.open, 0.45);
  const smoothed = smoothViseme({ label: "rest", open: 0.06, width: 0.55, round: 0 },
    { label: "open", open: 0.9, width: 0.72, round: 0.15 });
  assert.ok(smoothed.open > 0.06 && smoothed.open < 0.9);
});

test("mimic: selected alive, only speaker mouth moves, interrupt rests", () => {
  const s = mimicState({ selected: "teacher", speaker: "teacher", state: "speaking" });
  assert.equal(s.teacher.mouthMoves, true);
  assert.equal(s.enforcer.mouthMoves, false);
  assert.equal(s.enforcer.faceState, "idle");
  const cut = mimicState({ selected: "enforcer", speaker: "enforcer",
    interrupted: true });
  assert.equal(cut.enforcer.mouthMoves, false);
  assert.equal(cut.enforcer.faceState, "listening");
  const calm = mimicState({ selected: "teacher", speaker: null });
  assert.equal(calm.teacher.faceState, "listening");
  assert.equal(calm.teacher.alive, true);
  assert.equal(mimicState({ selected: "teacher", reducedMotion: true })
    .staticFallback, true);
  assert.equal(LIMITS.canPlaceOrders, false);
  assert.match(ROLE_GUIDANCE.en.enforcer, /no trading authority/i);
  assert.match(ROLE_GUIDANCE.es.teacher, /estudiante presiona/i);
});
