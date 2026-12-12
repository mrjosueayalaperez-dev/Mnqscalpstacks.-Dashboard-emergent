/**
 * Unit tests for the DOM tape-ladder pure logic
 * (frontend/src/components/dashboard/domLadder.js).
 * Run with: node --test frontend/tests/domLadder.test.js
 * No dependencies beyond Node builtins. The module under test is
 * CommonJS so it loads here exactly as the app bundles it.
 *
 * The fixtures encode the honesty contract: candles carry OHLCV only
 * (no bid/ask, no depth), the buy/sell split is the shared close-
 * position estimator, and strategy lines fail closed with reason
 * codes instead of being invented.
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const {
  buyFraction,
  buildDomLadder,
  groupTapeEvents,
  sessionizeBars,
  computeLines,
  lineRead,
} = require('../src/components/dashboard/domLadder');

const approx = (a, b, eps = 1e-6) => Math.abs(a - b) <= eps;

describe('buyFraction (shared close-position estimator)', () => {
  it('close at the high is all buy, at the low is all sell', () => {
    assert.equal(buyFraction({ open: 100, high: 110, low: 90, close: 110 }), 1);
    assert.equal(buyFraction({ open: 100, high: 110, low: 90, close: 90 }), 0);
    assert.equal(buyFraction({ open: 100, high: 110, low: 90, close: 100 }), 0.5);
  });

  it('zero-range bar falls back to close vs open', () => {
    assert.equal(buyFraction({ open: 100, high: 100, low: 100, close: 100 }), 1);
    assert.equal(buyFraction({ open: 100, high: 100, low: 100, close: 99 }), 0);
  });
});

describe('buildDomLadder aggregation', () => {
  const candles = [
    { time: 1, open: 100, high: 102, low: 98, close: 102, volume: 100 }, // all buy
    { time: 2, open: 102, high: 104, low: 100, close: 100, volume: 100 }, // all sell
  ];
  const ladder = buildDomLadder(candles, { rowCount: 25 });

  it('conserves volume: row totals sum to the candle volume', () => {
    const total = ladder.rows.reduce((s, r) => s + r.total, 0);
    const buy = ladder.rows.reduce((s, r) => s + r.buy, 0);
    const sell = ladder.rows.reduce((s, r) => s + r.sell, 0);
    assert.ok(approx(total, 200, 1e-6), `total ${total}`);
    assert.ok(approx(buy, 100, 1e-6), `buy ${buy}`);
    assert.ok(approx(sell, 100, 1e-6), `sell ${sell}`);
  });

  it('rows are sorted high to low on a tick-aligned step', () => {
    assert.equal(ladder.step, 0.25);
    for (let i = 1; i < ladder.rows.length; i++) {
      assert.ok(ladder.rows[i].price < ladder.rows[i - 1].price);
    }
  });

  it('a level only the sell bar reached carries sell volume and no buy', () => {
    const row = ladder.rows.find((r) => 103 > r.bandLow && 103 <= r.bandHigh);
    assert.ok(row, 'row containing 103 exists');
    // Span is 16 rows, not 17: the sell bar's low (100) lands exactly
    // on a 0.25 row boundary, so the row below it — touched only at
    // that single price — receives no share (Zelator correction, Dec 6;
    // this expectation previously encoded the old boundary behavior).
    assert.ok(approx(row.sell, 100 / 16, 1e-6), `sell ${row.sell}`);
    assert.equal(row.buy, 0);
  });

  it('marks exactly one current-price row, containing lastClose', () => {
    const cur = ladder.rows.filter((r) => r.isCurrent);
    assert.equal(cur.length, 1);
    assert.ok(ladder.lastClose > cur[0].bandLow && ladder.lastClose <= cur[0].bandHigh);
  });

  it('POC is the first highest-volume row', () => {
    assert.equal(ladder.pocPrice, 101.875);
    const poc = ladder.rows.find((r) => r.price === ladder.pocPrice);
    assert.ok(poc.isPoc);
    // Both bars now span 16 rows: each low (98 and 100) lands exactly
    // on a 0.25 boundary, excluding the touched-only row below it
    // (previously the sell bar contributed 100/17 here).
    assert.ok(approx(poc.total, 100 / 16 + 100 / 16, 1e-6));
  });

  it('empty input returns the empty ladder', () => {
    const l = buildDomLadder([]);
    assert.deepEqual(l.rows, []);
    assert.equal(l.lastClose, null);
  });
});

describe('buildDomLadder exact row boundaries (Zelator correction, Dec 6)', () => {
  // Geometry for the first two tests: a zero-volume span setter forces
  // hi 112 / lo 96; rowCount 4 -> step 4, topEdge 112, rows
  // (108,112] (104,108] (100,104] (96,100].
  const spanSetter = { time: 1, open: 104, high: 112, low: 96, close: 104, volume: 0 };

  it('a low exactly on a boundary gives no share to the row it only touches', () => {
    const candle = { time: 2, open: 100, high: 108, low: 100, close: 108, volume: 90 }; // all buy
    const ladder = buildDomLadder([spanSetter, candle], { rowCount: 4 });
    assert.equal(ladder.step, 4);
    const touchedOnly = ladder.rows[3]; // (96, 100] — candle interior never enters it
    assert.equal(touchedOnly.bandHigh, 100);
    assert.equal(touchedOnly.total, 0);
    assert.ok(approx(ladder.rows[1].buy, 45, 1e-6), `row1 buy ${ladder.rows[1].buy}`);
    assert.ok(approx(ladder.rows[2].buy, 45, 1e-6), `row2 buy ${ladder.rows[2].buy}`);
    const total = ladder.rows.reduce((s, r) => s + r.total, 0);
    assert.ok(approx(total, 90, 1e-6), `conservation ${total}`);
  });

  it('a high exactly on a boundary does not leak into the row above it', () => {
    const candle = { time: 2, open: 96, high: 104, low: 96, close: 96, volume: 80 }; // all sell
    const ladder = buildDomLadder([spanSetter, candle], { rowCount: 4 });
    const above = ladder.rows[1]; // (104, 108] — above the candle's high
    assert.equal(above.bandLow, 104);
    assert.equal(above.total, 0);
    assert.ok(approx(ladder.rows[2].sell, 40, 1e-6), `row2 sell ${ladder.rows[2].sell}`);
    assert.ok(approx(ladder.rows[3].sell, 40, 1e-6), `row3 sell ${ladder.rows[3].sell}`);
  });

  it('a low exactly on the ladder bottom edge still fills the bottom row', () => {
    // Single candle: lo 100 / hi 108, rowCount 2 -> step 4, topEdge 108,
    // rows (104,108] (100,104]. The boundary row below the low sits one
    // past the ladder; the adjustment must happen before clamping or
    // the bottom row wrongly loses its share.
    const candle = { time: 1, open: 100, high: 108, low: 100, close: 108, volume: 90 }; // all buy
    const ladder = buildDomLadder([candle], { rowCount: 2 });
    assert.equal(ladder.rows.length, 2);
    assert.ok(approx(ladder.rows[0].buy, 45, 1e-6), `row0 buy ${ladder.rows[0].buy}`);
    assert.ok(approx(ladder.rows[1].buy, 45, 1e-6), `row1 buy ${ladder.rows[1].buy}`);
  });

  it('a line price exactly on a row boundary marks the row whose bandHigh it is', () => {
    const candles = [
      { time: 1, open: 100, high: 102, low: 100, close: 101, volume: 50 },
      { time: 2, open: 101, high: 102, low: 100, close: 101, volume: 50 },
    ];
    // Line at 105 extends the span: hi 105 / lo 100, step 0.25,
    // topEdge 105 — so 105 is exactly the top row's bandHigh.
    const ladder = buildDomLadder(candles, { lines: { range_high: 105 } });
    const marked = ladder.rows.find((r) => r.lines.some((l) => l.key === 'range_high'));
    assert.ok(marked, 'a row carries the range_high marker');
    assert.equal(marked.bandHigh, 105);
    assert.equal(marked.bandLow, 104.75);
  });

  it('a last close exactly on a row boundary marks the row whose bandHigh it is', () => {
    const candle = { time: 1, open: 100, high: 108, low: 100, close: 104, volume: 10 };
    const ladder = buildDomLadder([candle], { rowCount: 2 }); // rows (104,108] (100,104]
    const cur = ladder.rows.filter((r) => r.isCurrent);
    assert.equal(cur.length, 1);
    assert.equal(cur[0].bandHigh, 104);
    assert.equal(cur[0].bandLow, 100);
  });
});

describe('buildDomLadder recent window + trend (change over time)', () => {
  const early = Array.from({ length: 8 }, (_, i) => (
    { time: i + 1, open: 100, high: 101, low: 99, close: 100, volume: 10 }
  ));
  const late = [9, 10].map((t) => (
    { time: t, open: 110, high: 111, low: 109, close: 110, volume: 10 }
  ));
  const ladder = buildDomLadder([...early, ...late], { recentBars: 2 });

  it('a level traded only in the recent window is building', () => {
    const row = ladder.rows.find((r) => 110 > r.bandLow && 110 <= r.bandHigh);
    assert.equal(row.trend, 'building');
    assert.ok(approx(row.recentTotal, row.total, 1e-6));
  });

  it('a level traded only early is fading with zero recent volume', () => {
    const row = ladder.rows.find((r) => 100 > r.bandLow && 100 <= r.bandHigh);
    assert.equal(row.trend, 'fading');
    assert.equal(row.recentTotal, 0);
  });
});

describe('buildDomLadder strategy-line annotation', () => {
  const candles = [
    { time: 1, open: 100, high: 102, low: 100, close: 101, volume: 50 },
    { time: 2, open: 101, high: 102, low: 100, close: 101, volume: 50 },
  ];
  const lines = { range_high: 105, range_low: 99, swing_high: 108, swing_low: null };
  const ladder = buildDomLadder(candles, { lines });

  it('extends the ladder span so every line lands on a row', () => {
    const top = ladder.rows[0];
    const bottom = ladder.rows[ladder.rows.length - 1];
    assert.ok(top.bandHigh >= 108, `top band ${top.bandHigh}`);
    assert.ok(bottom.bandLow <= 99, `bottom band ${bottom.bandLow}`);
  });

  it('marks the rows carrying each line, and only those lines', () => {
    const marked = {};
    for (const r of ladder.rows) for (const l of r.lines) marked[l.key] = r;
    assert.ok(marked.range_high && 105 > marked.range_high.bandLow && 105 <= marked.range_high.bandHigh);
    assert.ok(marked.swing_high && 108 > marked.swing_high.bandLow && 108 <= marked.swing_high.bandHigh);
    assert.ok(marked.range_low);
    assert.equal(marked.swing_low, undefined);
  });
});

describe('groupTapeEvents (reconstructed tape)', () => {
  const candles = [
    { time: 1, open: 100, high: 101, low: 99, close: 101, volume: 10 }, // BUY
    { time: 2, open: 101, high: 102, low: 100, close: 102, volume: 20 }, // BUY
    { time: 3, open: 102, high: 103, low: 101, close: 101, volume: 30 }, // SELL
    { time: 4, open: 101, high: 101.5, low: 100.5, close: 101, volume: 5 }, // FLAT
    { time: 5, open: 101, high: 102, low: 100, close: 100, volume: 15 }, // SELL
  ];
  const events = groupTapeEvents(candles);

  it('groups consecutive same-side bars and absorbs flats', () => {
    assert.equal(events.length, 2);
    assert.equal(events[0].side, 'BUY');
    assert.equal(events[0].bars, 2);
    assert.equal(events[0].volume, 30);
    assert.equal(events[0].fromPrice, 100);
    assert.equal(events[0].toPrice, 102);
    assert.equal(events[1].side, 'SELL');
    assert.equal(events[1].bars, 3); // sell + flat + sell
    assert.equal(events[1].volume, 50);
    assert.equal(events[1].fromPrice, 102);
    assert.equal(events[1].toPrice, 100);
  });

  it('net delta carries the estimated split', () => {
    assert.ok(approx(events[0].netDelta, 30));
    assert.ok(approx(events[1].netDelta, -45)); // flat bar splits 2.5 / 2.5
  });
});

describe('sessionizeBars (daily bars derived from the intraday cache)', () => {
  const ts = (y, m, d, h) => Math.floor(Date.UTC(y, m, d, h) / 1000);
  const bars = [
    { time: ts(2026, 11, 4, 15), open: 100, high: 101, low: 99, close: 100.5, volume: 10 }, // Dec 4 10:00 ET
    { time: ts(2026, 11, 5, 2), open: 100.5, high: 102, low: 100, close: 101, volume: 20 }, // Dec 4 21:00 ET
    { time: ts(2026, 11, 5, 6), open: 101, high: 103, low: 100.5, close: 102, volume: 30 }, // Dec 5 01:00 ET
  ];
  const days = sessionizeBars(bars);

  it('groups by America/New_York calendar date', () => {
    assert.equal(days.length, 2);
    assert.deepEqual(days[0], { date: '2026-12-04', open: 100, high: 102, low: 99, close: 101, volume: 30 });
    assert.deepEqual(days[1], { date: '2026-12-05', open: 101, high: 103, low: 100.5, close: 102, volume: 30 });
  });
});

describe('computeLines (port of the intelligence layer lines engine)', () => {
  const bars = [
    { date: '2026-11-30', high: 105, low: 95 },
    { date: '2026-12-01', high: 115, low: 96 },
    { date: '2026-12-02', high: 112, low: 97 }, // high EQUAL to range high: not a swing
    { date: '2026-12-03', high: 112, low: 100 }, // range session
  ];
  const lines = computeLines(bars, '2026-12-04');

  it('range lines are the last completed session before the target', () => {
    assert.equal(lines.range_high, 112);
    assert.equal(lines.range_low, 100);
    assert.equal(lines.range_session_date, '2026-12-03');
  });

  it('swing search is strict: an equal high is skipped, the next higher high wins', () => {
    assert.equal(lines.swing_high, 115);
    assert.equal(lines.swing_high_source_date, '2026-12-01');
    assert.equal(lines.swing_low, 97);
    assert.equal(lines.swing_low_source_date, '2026-12-02');
    assert.equal(lines.complete, true);
  });

  it('fails closed with NO_PRIOR_SESSION when nothing precedes the target', () => {
    const l = computeLines(bars, '2026-11-30');
    assert.equal(l.range_high, null);
    assert.equal(l.reasons.range_high, 'NO_PRIOR_SESSION');
    assert.equal(l.reasons.swing_low, 'NO_PRIOR_SESSION');
    assert.equal(l.complete, false);
  });

  it('range session as the oldest bar gives INSUFFICIENT_HISTORY for swings', () => {
    const l = computeLines([{ date: '2026-12-03', high: 112, low: 100 }], '2026-12-04');
    assert.equal(l.range_high, 112);
    assert.equal(l.reasons.swing_high, 'INSUFFICIENT_HISTORY');
    assert.equal(l.reasons.swing_low, 'INSUFFICIENT_HISTORY');
  });

  it('a swing beyond the search gives NOT_FOUND_WITHIN_LOOKBACK', () => {
    const l = computeLines([
      { date: '2026-12-02', high: 110, low: 101 },
      { date: '2026-12-03', high: 112, low: 100 },
    ], '2026-12-04');
    assert.equal(l.swing_high, null);
    assert.equal(l.reasons.swing_high, 'NOT_FOUND_WITHIN_LOOKBACK');
    assert.equal(l.reasons.swing_low, 'NOT_FOUND_WITHIN_LOOKBACK');
  });
});

describe('lineRead (price vs the four lines)', () => {
  const lines = { range_high: 110, range_low: 100, swing_high: 120, swing_low: 90 };

  it('inside the range reads INSIDE_RANGE with nothing tested', () => {
    const r = lineRead(lines, 105, 0.25);
    assert.equal(r.position, 'INSIDE_RANGE');
    assert.deepEqual(r.testing, []);
  });

  it('within tolerance of a line reads TESTING for that line', () => {
    const r = lineRead(lines, 110.1, 0.25);
    assert.deepEqual(r.testing, ['range_high']);
    assert.equal(r.position, 'ABOVE_RANGE_HIGH');
    assert.equal(r.perLine.range_high.state, 'TESTING');
  });

  it('beyond the swings reads the outer positions', () => {
    assert.equal(lineRead(lines, 121, 0.25).position, 'ABOVE_SWING_HIGH');
    assert.equal(lineRead(lines, 89, 0.25).position, 'BELOW_SWING_LOW');
    assert.equal(lineRead(lines, 95, 0.25).position, 'BELOW_RANGE_LOW');
  });

  it('no lines reads UNKNOWN', () => {
    assert.equal(lineRead(null, 105).position, 'UNKNOWN');
    assert.equal(lineRead({ range_high: null, range_low: null, swing_high: null, swing_low: null }, 105).position, 'UNKNOWN');
  });
});
