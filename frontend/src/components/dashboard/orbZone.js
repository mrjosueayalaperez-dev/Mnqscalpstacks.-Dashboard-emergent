/** ORB Zone Intelligence (Dec 25, 2026). Pure CommonJS, observe-only.
 * Trade-with-Pat style 15m opening range (9:30-9:45 ET, wick-to-wick)
 * + founder zone intelligence: swing/range support-resistance zones,
 * new zones, test/retest, trendline break, gap/wide candles and
 * mid-range breaks. DISPLAY-ONLY entry/stop/TP. This module cannot
 * place orders, never touches Strategy B or the $369/-$600 gates, and
 * every result is labeled delayed tape. */
const POINT_VALUE = { MNQ: 2, ES: 50 };
const MAX_RISK_USD = 369; // display flag only; gate itself untouched

function etParts(tsSec) {
  const p = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York", year: "numeric", month: "2-digit",
    day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false,
  }).formatToParts(new Date(tsSec * 1000));
  const g = (t) => Number(p.find((x) => x.type === t).value);
  return { date: `${g("year")}-${String(g("month")).padStart(2, "0")}-${String(g("day")).padStart(2, "0")}`,
           minutes: (g("hour") % 24) * 60 + g("minute") };
}
const valid = (c) => c && [c.time, c.open, c.high, c.low, c.close]
  .every((v) => typeof v === "number" && isFinite(v)) && c.high >= c.low;
const median = (xs) => { if (!xs.length) return 0;
  const s = [...xs].sort((a, b) => a - b); return s[Math.floor(s.length / 2)]; };
const r2 = (v) => (v == null ? null : Math.round(v * 100) / 100);

function aggregate(candles, tfSec) {
  const bucket = new Map();
  for (const c of candles) {
    const slot = Math.floor(c.time / tfSec) * tfSec;
    const cur = bucket.get(slot);
    if (!cur) bucket.set(slot, { ...c, time: slot });
    else { cur.high = Math.max(cur.high, c.high);
           cur.low = Math.min(cur.low, c.low); cur.close = c.close; }
  }
  return [...bucket.values()].sort((a, b) => a.time - b.time);
}

/** Confirmed pivots only (n bars each side, causal, no look-ahead). */
function swings(bars, n = 2) {
  const out = [];
  for (let i = n; i < bars.length - n; i++) {
    const b = bars[i], side = bars.slice(i - n, i).concat(bars.slice(i + 1, i + 1 + n));
    if (side.every((x) => b.high > x.high))
      out.push({ kind: "HIGH", time: b.time, price: b.high });
    if (side.every((x) => b.low < x.low))
      out.push({ kind: "LOW", time: b.time, price: b.low });
  }
  return out;
}

function analyzeOrb(candles, symbol = "MNQ") {
  const sym = symbol === "ES" ? "ES" : "MNQ";
  const bars = (candles || []).filter(valid).sort((a, b) => a.time - b.time);
  const base = { symbol: sym, observe_only: true, display_only: true,
    can_place_orders: false, canPlaceOrders: false, execution: "NONE",
    data_label: "DELAYED tape — not live CME",
    data_label_es: "Datos RETRASADOS — no es CME en vivo",
    max_risk_usd_display: MAX_RISK_USD };
  if (!bars.length) return { ...base, state: "NO_DATA", zones: [], events: [] };

  // Latest ET session that has any 9:30-9:45 bar.
  const tagged = bars.map((c) => ({ c, ...etParts(c.time) }));
  const dates = [...new Set(tagged.filter((t) => t.minutes >= 570 && t.minutes < 585)
    .map((t) => t.date))].sort();
  if (!dates.length) return { ...base, state: "NO_OPENING_RANGE", zones: [], events: [] };
  const date = dates[dates.length - 1];
  const session = tagged.filter((t) => t.date === date && t.minutes >= 570)
    .map((t) => t.c);
  const orBars = tagged.filter((t) => t.date === date && t.minutes >= 570 && t.minutes < 585)
    .map((t) => t.c);
  const orHigh = Math.max(...orBars.map((c) => c.high));
  const orLow = Math.min(...orBars.map((c) => c.low));
  const width = orHigh - orLow, mid = (orHigh + orLow) / 2;
  const complete = orBars.some((c) => etParts(c.time).minutes >= 584) ||
    session.some((c) => etParts(c.time).minutes >= 585);
  const after = session.filter((c) => etParts(c.time).minutes >= 585);
  const last = session[session.length - 1];

  // --- zones: OR boundaries/mid + swing highs/lows, clustered ---
  const tol = Math.max(width * 0.06, 0.5);
  const seeds = [
    { price: orHigh, source: "OR_HIGH" }, { price: orLow, source: "OR_LOW" },
    { price: mid, source: "OR_MID" },
    ...swings(aggregate(session, 300)).map((s) =>
      ({ price: s.price, source: s.kind === "HIGH" ? "SWING_HIGH" : "SWING_LOW",
         time: s.time })),
  ].sort((a, b) => a.price - b.price);
  const zones = [];
  for (const s of seeds) {
    const z = zones.find((x) => Math.abs(x.center - s.price) <= tol);
    if (z) { z.low = Math.min(z.low, s.price); z.high = Math.max(z.high, s.price);
             z.center = (z.low + z.high) / 2; z.sources.push(s.source); }
    else zones.push({ low: s.price, high: s.price, center: s.price,
                      sources: [s.source] });
  }
  for (const z of zones) {
    const touches = session.filter((c) => c.low <= z.high + tol && c.high >= z.low - tol);
    z.touches = touches.length;
    z.last_test_time = touches.length ? touches[touches.length - 1].time : null;
    z.kind = z.center > last.close ? "RESISTANCE" : z.center < last.close ? "SUPPORT" : "AT_PRICE";
    z.state = z.touches <= 1 ? "NEW" : z.touches === 2 ? "TESTED" : "RETESTED";
    if ((z.sources.includes("OR_HIGH") && last.close > z.high + tol) ||
        (z.sources.includes("OR_LOW") && last.close < z.low - tol)) z.state = "BROKEN";
    z.low = r2(z.low); z.high = r2(z.high); z.center = r2(z.center);
  }
  zones.sort((a, b) => b.center - a.center);

  // --- events ---
  const events = [];
  let breakDir = null, breakTime = null, prevSideMid = null;
  const ranges = session.map((c) => c.high - c.low);
  const medRange = median(ranges) || width || 1;
  session.forEach((c, i) => {
    const mins = etParts(c.time).minutes;
    if (i > 0) {
      const gap = c.open - session[i - 1].close;
      if (Math.abs(gap) >= Math.max(medRange * 0.75, tol))
        events.push({ kind: gap > 0 ? "GAP_UP" : "GAP_DOWN", time: c.time,
                      price: r2(c.open), gap_pts: r2(gap) });
      if (c.high - c.low >= medRange * 2 && c.high - c.low > tol)
        events.push({ kind: "WIDE_CANDLE", time: c.time, price: r2(c.close),
                      range_pts: r2(c.high - c.low) });
    }
    if (mins < 585) return;
    if (!breakDir && c.close > orHigh) { breakDir = "LONG"; breakTime = c.time;
      events.push({ kind: "ORB_BREAK_UP", time: c.time, price: r2(c.close) }); }
    if (!breakDir && c.close < orLow) { breakDir = "SHORT"; breakTime = c.time;
      events.push({ kind: "ORB_BREAK_DOWN", time: c.time, price: r2(c.close) }); }
    if (breakDir && breakTime < c.time) {
      const retest = breakDir === "LONG"
        ? c.low <= orHigh + tol && c.close >= orHigh
        : c.high >= orLow - tol && c.close <= orLow;
      if (retest && !events.some((e) => e.kind === "RETEST"))
        events.push({ kind: "RETEST", time: c.time, price: r2(c.close),
                      direction: breakDir });
    }
    // Mid-range break: crosses OR mid while still inside the range.
    const side = c.close > mid ? "ABOVE" : c.close < mid ? "BELOW" : prevSideMid;
    if (prevSideMid && side && side !== prevSideMid &&
        c.close <= orHigh && c.close >= orLow)
      events.push({ kind: "MID_RANGE_BREAK", time: c.time, price: r2(c.close),
                    direction: side === "ABOVE" ? "LONG" : "SHORT" });
    if (side) prevSideMid = side;
  });

  // Trendline through last two swing highs / lows (5m), break on close.
  const sw = swings(aggregate(session, 300));
  const line = (kind) => {
    const pts = sw.filter((s) => s.kind === kind).slice(-2);
    if (pts.length < 2 || pts[1].time === pts[0].time) return null;
    const slope = (pts[1].price - pts[0].price) / (pts[1].time - pts[0].time);
    return { kind, slope, at: (t) => pts[1].price + slope * (t - pts[1].time),
             points: pts };
  };
  const trendlines = [line("HIGH"), line("LOW")].filter(Boolean).map((l) => {
    const level = l.at(last.time);
    const broken = l.kind === "HIGH" ? last.close > level : last.close < level;
    if (broken) events.push({ kind: l.kind === "HIGH" ? "TRENDLINE_BREAK_UP"
      : "TRENDLINE_BREAK_DOWN", time: last.time, price: r2(last.close) });
    return { kind: l.kind, level_now: r2(level), broken,
             points: l.points.map((p) => ({ time: p.time, price: r2(p.price) })) };
  });

  // --- DISPLAY-ONLY plan (never an order) ---
  let plan = null;
  if (breakDir && width > 0) {
    const long = breakDir === "LONG";
    const entry = long ? orHigh : orLow;
    const stop = long ? orLow : orHigh;
    const riskPts = Math.abs(entry - stop);
    plan = { direction: breakDir, entry_display: r2(entry),
      stop_display: r2(stop),
      tp1_display: r2(long ? entry + width : entry - width),
      tp2_display: r2(long ? entry + 2 * width : entry - 2 * width),
      risk_pts: r2(riskPts),
      risk_usd_1_contract: r2(riskPts * POINT_VALUE[sym]),
      within_369_display: riskPts * POINT_VALUE[sym] <= MAX_RISK_USD,
      note_en: "DISPLAY-ONLY — observe, do not execute from this panel",
      note_es: "SOLO VISUAL — observar, no ejecutar desde este panel" };
  }
  const state = !complete ? "FORMING" : breakDir ? `BREAK_${breakDir}` : "INSIDE_RANGE";
  return { ...base, state, session_date_et: date,
    opening_range: { high: r2(orHigh), low: r2(orLow), mid: r2(mid),
      width_pts: r2(width), window_et: "09:30-09:45", complete,
      bars: orBars.length },
    last_close: r2(last.close), last_bar_time: last.time,
    zones, events: events.slice(-20), trendlines, plan_display_only: plan };
}

function summarize(a, lang = "en") {
  if (!a || a.state === "NO_DATA" || a.state === "NO_OPENING_RANGE")
    return lang === "es" ? "Sin rango de apertura todavía · datos retrasados"
                         : "No opening range yet · delayed tape";
  const o = a.opening_range;
  return lang === "es"
    ? `${a.symbol} OR ${o.low}–${o.high} · ${a.state} · SOLO VISUAL · retrasado`
    : `${a.symbol} OR ${o.low}–${o.high} · ${a.state} · DISPLAY-ONLY · delayed`;
}
module.exports = { analyzeOrb, summarize, aggregate, swings, etParts };
