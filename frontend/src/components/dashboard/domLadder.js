/**
 * DOM (tape ladder) pure logic — no React, no IO.
 *
 * HONESTY CONTRACT: the dashboard feed is 1m OHLCV candles from the
 * delayed Yahoo NQ=F tape (see backend/market_feed.py). The candles
 * carry NO bid/ask fields and NO resting-order depth. Everything here
 * is therefore a TAPE ladder: traded volume at price, with the buy/sell
 * split ESTIMATED from each bar's close position inside its range —
 * the exact estimator the Footprint / Delta / Volume Profile modes
 * already use. Nothing in this module represents an order book, a
 * queue, or Level 2 depth, and the UI must never label it as such.
 *
 * The four strategy lines come from computeLines below — a port of
 * the intelligence layer's lines engine
 * (backend/intelligence_layer/lines.py, branch
 * intelligence-lines-news-2026-12-05): previous completed session
 * high/low = range lines; the most recent earlier daily high STRICTLY
 * above the range high = swing high (mirror for the low). The line
 * COMPUTATION follows the layer's definitions exactly; what is
 * approximate is the SESSION CONSTRUCTION of its input — the daily
 * bars here are grouped by America/New_York calendar date (see
 * sessionizeBars), which is not identical to canonical futures
 * sessions, so the levels are provisional calendar-day approximations
 * until the layer serves canonical completed-session bars over an
 * API. A line that cannot be computed is null with a reason code —
 * never invented.
 *
 * Written in CommonJS (mirroring frontend/api/signals/tradingview.js)
 * so the logic is unit-testable with plain `node --test` and no
 * frontend dependency install.
 */

const TICK_SIZE = 0.25; // MNQ point value grid

// Buy fraction estimate: where the close landed inside the bar's range.
// Identical formula to OrderFlowChart's buyFrac — one estimator, shared
// by every order-flow mode, so the modes can never disagree.
function buyFraction(candle) {
  const range = candle.high - candle.low;
  if (range <= 0) return candle.close >= candle.open ? 1 : 0;
  return (candle.close - candle.low) / range;
}

function splitBar(candle) {
  const f = buyFraction(candle);
  const buy = (candle.volume || 0) * f;
  const sell = (candle.volume || 0) - buy;
  return { buy, sell, delta: buy - sell };
}

const LINE_KEYS = ["range_high", "range_low", "swing_high", "swing_low"];

/**
 * Aggregate candles into ladder rows spanning the session range,
 * extended to include any computed strategy lines so a line always
 * lands on a visible row. Row width is adaptive (tick-aligned), like
 * the Volume Profile's buckets — the ladder is a session volume map,
 * not a tick-by-tick book, and the UI prints the row width.
 *
 * Per row: session buy/sell (Depth & Sales style accumulation at the
 * level), recent-window buy/sell (change over time: the last
 * `recentBars` bars), a building/fading/steady trend read comparing
 * the level's recent pace against its session pace, and any strategy
 * lines whose price falls inside the row's band.
 */
function buildDomLadder(candles, options = {}) {
  const rowCount = options.rowCount || 25;
  const recentBars = options.recentBars || 10;
  const tickSize = options.tickSize || TICK_SIZE;
  const lines = options.lines || null;
  const empty = {
    rows: [], step: tickSize, lastClose: null, maxSide: 0,
    pocPrice: null, totalVolume: 0, recentVolume: 0,
  };
  if (!Array.isArray(candles) || candles.length === 0) return empty;

  const lastClose = candles[candles.length - 1].close;
  let lo = Math.min(...candles.map((c) => c.low));
  let hi = Math.max(...candles.map((c) => c.high));
  if (lines) {
    for (const k of LINE_KEYS) {
      const v = lines[k];
      if (typeof v === "number") {
        if (v > hi) hi = v;
        if (v < lo) lo = v;
      }
    }
  }
  const rawStep = (hi - lo) / rowCount;
  const step = Math.max(tickSize, Math.ceil(rawStep / tickSize) * tickSize);
  const topEdge = Math.ceil(hi / step) * step;
  const nRows = Math.max(1, Math.ceil((topEdge - lo) / step));

  const mkRows = () =>
    Array.from({ length: nRows }, (_, i) => ({
      price: topEdge - step * (i + 0.5),
      bandHigh: topEdge - step * i,
      bandLow: topEdge - step * (i + 1),
      buy: 0, sell: 0, recentBuy: 0, recentSell: 0,
    }));
  const rows = mkRows();

  // Unclamped row index under the (bandLow, bandHigh] convention: a
  // price exactly on a boundary belongs to the row whose bandHigh it
  // is. The epsilon snap keeps that assignment exact when the quotient
  // lands a float hair off the integer.
  const rawIndexFor = (price) => {
    const q = (topEdge - price) / step;
    const nearest = Math.round(q);
    return Math.abs(q - nearest) < 1e-9 ? nearest : Math.floor(q);
  };
  const rowIndexFor = (price) =>
    Math.max(0, Math.min(nRows - 1, rawIndexFor(price)));
  const isOnBoundary = (price) => {
    const q = (topEdge - price) / step;
    return Math.abs(q - Math.round(q)) < 1e-9;
  };

  const distribute = (list, buyKey, sellKey) => {
    for (const c of list) {
      const { buy, sell } = splitBar(c);
      const first = rowIndexFor(c.high);
      // Exact-boundary rule (Zelator review, Dec 6): rows are
      // (bandLow, bandHigh], so a candle whose low lands exactly on a
      // boundary only TOUCHES the row below that boundary at a single
      // price — its interior never enters it, and that row must not
      // receive a share of the candle's volume. The high end needs no
      // adjustment: the row owning the high contains the interior just
      // below it. Adjust BEFORE clamping: at the ladder's bottom edge
      // the touched row can sit one past the last row, and clamping
      // first would wrongly strip the bottom row's real share.
      let lastRaw = rawIndexFor(c.low);
      if (c.high > c.low && isOnBoundary(c.low)) lastRaw -= 1;
      const last = Math.max(first, Math.min(nRows - 1, lastRaw));
      const span = last - first + 1;
      for (let i = first; i <= last; i++) {
        rows[i][buyKey] += buy / span;
        rows[i][sellKey] += sell / span;
      }
    }
  };
  distribute(candles, "buy", "sell");
  const recent = candles.slice(-recentBars);
  distribute(recent, "recentBuy", "recentSell");

  const totalVolume = candles.reduce((s, c) => s + (c.volume || 0), 0);
  const recentVolume = recent.reduce((s, c) => s + (c.volume || 0), 0);
  const baselineShare = totalVolume > 0 ? recentVolume / totalVolume : 0;

  let maxSide = 1;
  let pocPrice = null;
  let pocTotal = -1;
  for (const r of rows) {
    r.total = r.buy + r.sell;
    if (r.total > pocTotal) { pocTotal = r.total; pocPrice = r.price; }
  }
  for (const r of rows) {
    r.recentTotal = r.recentBuy + r.recentSell;
    r.recentDelta = r.recentBuy - r.recentSell;
    maxSide = Math.max(maxSide, r.buy, r.sell);
    if (r.total <= 0 || baselineShare <= 0) {
      r.trend = "none";
    } else {
      const pace = (r.recentTotal / r.total) / baselineShare;
      r.trend = pace >= 1.25 ? "building" : pace <= 0.8 ? "fading" : "steady";
    }
    r.isCurrent = false;
    r.isPoc = r.price === pocPrice;
    r.lines = [];
  }
  // Assign by index (clamped) rather than band containment so a price
  // sitting exactly on the ladder's top edge still lands on a row.
  rows[rowIndexFor(lastClose)].isCurrent = true;
  if (lines) {
    for (const k of LINE_KEYS) {
      const v = lines[k];
      if (typeof v === "number") rows[rowIndexFor(v)].lines.push({ key: k, value: v });
    }
  }
  return { rows, step, lastClose, maxSide, pocPrice, totalVolume, recentVolume };
}

/**
 * Reconstructed tape: group consecutive bars whose estimated dominant
 * side is the same into one event — the bar-level analogue of Jigsaw's
 * print regrouping. Reconstructed from 1m bars, NOT from exchange
 * prints; the UI labels it exactly that way. Flat bars (buy == sell)
 * are absorbed into the open event; leading flats attach to the first
 * real event.
 */
function groupTapeEvents(candles) {
  const events = [];
  let pendingFlat = null;
  const absorb = (ev, c, s) => {
    ev.bars += 1;
    ev.volume += c.volume || 0;
    ev.buyVolume += s.buy;
    ev.sellVolume += s.sell;
    ev.toPrice = c.close;
    ev.endTime = c.time;
  };
  for (const c of candles || []) {
    const s = splitBar(c);
    const side = s.buy > s.sell ? "BUY" : s.sell > s.buy ? "SELL" : "FLAT";
    const cur = events[events.length - 1];
    if (side === "FLAT") {
      if (cur) absorb(cur, c, s);
      else {
        if (!pendingFlat) {
          pendingFlat = { side: "FLAT", bars: 0, volume: 0, buyVolume: 0, sellVolume: 0, fromPrice: c.open, toPrice: c.close, startTime: c.time, endTime: c.time };
        }
        absorb(pendingFlat, c, s);
      }
      continue;
    }
    if (cur && cur.side === side) {
      absorb(cur, c, s);
    } else {
      const ev = { side, bars: 0, volume: 0, buyVolume: 0, sellVolume: 0, fromPrice: c.open, toPrice: c.close, startTime: c.time, endTime: c.time };
      if (pendingFlat) {
        ev.bars += pendingFlat.bars;
        ev.volume += pendingFlat.volume;
        ev.buyVolume += pendingFlat.buyVolume;
        ev.sellVolume += pendingFlat.sellVolume;
        ev.fromPrice = pendingFlat.fromPrice;
        ev.startTime = pendingFlat.startTime;
        pendingFlat = null;
      }
      absorb(ev, c, s);
      events.push(ev);
    }
  }
  if (pendingFlat) events.push(pendingFlat);
  for (const ev of events) ev.netDelta = ev.buyVolume - ev.sellVolume;
  return events;
}

const ET_DATE_FMT = new Intl.DateTimeFormat("en-CA", {
  timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit",
});

/**
 * Derive daily bars from 1m bars by America/New_York calendar date.
 * APPROXIMATION, stated plainly: the canonical lines-engine input is
 * completed daily bars; the dashboard feed cache holds intraday bars
 * (today only, or ~5 sessions on the feed's fallback path), so daily
 * bars are derived from whatever sessions the cache actually spans.
 * Dates the cache does not cover simply do not exist here — the lines
 * then fail closed with reason codes instead of being invented.
 */
function sessionizeBars(bars) {
  const byDate = new Map();
  for (const b of bars || []) {
    const date = ET_DATE_FMT.format(new Date(b.time * 1000));
    const cur = byDate.get(date);
    if (!cur) {
      byDate.set(date, { date, open: b.open, high: b.high, low: b.low, close: b.close, volume: b.volume || 0 });
    } else {
      cur.high = Math.max(cur.high, b.high);
      cur.low = Math.min(cur.low, b.low);
      cur.close = b.close;
      cur.volume += b.volume || 0;
    }
  }
  return [...byDate.values()].sort((a, b) => (a.date < b.date ? -1 : 1));
}

const REASON_NO_PRIOR_SESSION = "NO_PRIOR_SESSION";
const REASON_INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY";
const REASON_NOT_FOUND_WITHIN_LOOKBACK = "NOT_FOUND_WITHIN_LOOKBACK";

/**
 * Port of the intelligence layer's lines engine
 * (intelligence_layer/lines.py): range = last completed session before
 * targetDate; swing = most recent earlier session with a high STRICTLY
 * above range_high / low STRICTLY below range_low, searched back at
 * most `lookbackSessions` sessions. The computation follows the
 * engine's definitions; the approximation is in the input bars'
 * session construction (calendar-day grouping — see sessionizeBars),
 * not in this math. Fail-closed: null + reason code.
 */
function computeLines(dailyBars, targetDate, lookbackSessions = 60) {
  const reasons = { range_high: null, range_low: null, swing_high: null, swing_low: null };
  const result = {
    target_date: targetDate,
    range_high: null, range_low: null, swing_high: null, swing_low: null,
    range_session_date: null, swing_high_source_date: null, swing_low_source_date: null,
    reasons, complete: false, lookback_sessions: lookbackSessions,
  };
  const bars = [...(dailyBars || [])].sort((a, b) => (a.date < b.date ? -1 : 1));
  const priorIdx = [];
  bars.forEach((b, i) => { if (b.date < targetDate) priorIdx.push(i); });
  if (priorIdx.length === 0) {
    for (const k of LINE_KEYS) reasons[k] = REASON_NO_PRIOR_SESSION;
    return result;
  }
  const i = priorIdx[priorIdx.length - 1];
  const rangeBar = bars[i];
  result.range_high = rangeBar.high;
  result.range_low = rangeBar.low;
  result.range_session_date = rangeBar.date;

  if (i === 0) {
    reasons.swing_high = REASON_INSUFFICIENT_HISTORY;
    reasons.swing_low = REASON_INSUFFICIENT_HISTORY;
    return result;
  }
  let examined = 0;
  let j = i - 1;
  while (j >= 0 && examined < lookbackSessions) {
    const bar = bars[j];
    if (result.swing_high === null && bar.high > result.range_high) {
      result.swing_high = bar.high;
      result.swing_high_source_date = bar.date;
    }
    if (result.swing_low === null && bar.low < result.range_low) {
      result.swing_low = bar.low;
      result.swing_low_source_date = bar.date;
    }
    if (result.swing_high !== null && result.swing_low !== null) break;
    examined += 1;
    j -= 1;
  }
  if (result.swing_high === null) reasons.swing_high = REASON_NOT_FOUND_WITHIN_LOOKBACK;
  if (result.swing_low === null) reasons.swing_low = REASON_NOT_FOUND_WITHIN_LOOKBACK;
  result.complete = LINE_KEYS.every((k) => result[k] !== null);
  return result;
}

/**
 * Deterministic read of price against the four lines: which line (if
 * any) price is testing (within `tolerance`), and where price sits in
 * the line structure. This is a computed position read from the lines
 * themselves — it stands in for the recognition layer's journal read
 * until that layer serves one over an API.
 */
function lineRead(lines, price, tolerance = 0.25) {
  const out = { perLine: {}, testing: [], position: "UNKNOWN" };
  if (!lines || typeof price !== "number") return out;
  for (const k of LINE_KEYS) {
    const v = lines[k];
    if (typeof v !== "number") continue;
    const distance = price - v;
    const state = Math.abs(distance) <= tolerance ? "TESTING" : distance > 0 ? "ABOVE" : "BELOW";
    out.perLine[k] = { value: v, distance, state };
    if (state === "TESTING") out.testing.push(k);
  }
  const { swing_high, range_high, range_low, swing_low } = lines;
  if (typeof swing_high === "number" && price > swing_high) out.position = "ABOVE_SWING_HIGH";
  else if (typeof range_high === "number" && price > range_high) out.position = "ABOVE_RANGE_HIGH";
  else if (typeof swing_low === "number" && price < swing_low) out.position = "BELOW_SWING_LOW";
  else if (typeof range_low === "number" && price < range_low) out.position = "BELOW_RANGE_LOW";
  else if (typeof range_high === "number" && typeof range_low === "number") out.position = "INSIDE_RANGE";
  return out;
}

module.exports = {
  TICK_SIZE,
  LINE_KEYS,
  buyFraction,
  splitBar,
  buildDomLadder,
  groupTapeEvents,
  sessionizeBars,
  computeLines,
  lineRead,
  REASON_NO_PRIOR_SESSION,
  REASON_INSUFFICIENT_HISTORY,
  REASON_NOT_FOUND_WITHIN_LOOKBACK,
};
