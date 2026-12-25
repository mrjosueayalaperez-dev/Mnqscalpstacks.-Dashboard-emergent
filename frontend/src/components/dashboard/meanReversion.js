// M&Q Mean-Reversion Intelligence (Dec 25, 2026) — paper observe-only.
// Our own equivalent inspired by the public concept "fade stretched moves
// back toward balance" (QuantAlgo NQ & ES Intraday, invite-only/premium).
// No proprietary code copied. DISPLAY-ONLY: can_place_orders=false,
// execution=NONE, Strategy B and $369/-$600 gates untouched, delayed tape.
const r2 = (n) => Math.round(n * 100) / 100;
const valid = (c) => c && [c.time, c.open, c.high, c.low, c.close]
  .every((v) => typeof v === "number" && isFinite(v)) && c.high >= c.low;
const DOLLARS = { MNQ: 2, ES: 50 };

function etDate(t) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York",
    year: "numeric", month: "2-digit", day: "2-digit" })
    .format(new Date(t * 1000));
}
function aggregate(bars, tfSec) {
  const out = []; let cur = null;
  for (const c of bars) {
    const slot = Math.floor(c.time / tfSec) * tfSec;
    if (!cur || cur.time !== slot) {
      cur = { time: slot, open: c.open, high: c.high, low: c.low,
              close: c.close, volume: c.volume || 0 };
      out.push(cur);
    } else {
      cur.high = Math.max(cur.high, c.high);
      cur.low = Math.min(cur.low, c.low);
      cur.close = c.close; cur.volume += c.volume || 0;
    }
  }
  return out;
}
function ema(values, len) {
  if (!values.length) return null;
  const k = 2 / (len + 1); let e = values[0];
  for (const v of values.slice(1)) e = v * k + e * (1 - k);
  return e;
}
function atr(bars, len = 14) {
  if (bars.length < 2) return null;
  const trs = bars.slice(1).map((c, i) => Math.max(c.high - c.low,
    Math.abs(c.high - bars[i].close), Math.abs(c.low - bars[i].close)));
  const s = trs.slice(-len);
  return s.reduce((a, b) => a + b, 0) / s.length;
}
function swings(bars, wing = 2) {
  const out = [];
  for (let i = wing; i < bars.length - wing; i++) {
    const b = bars[i];
    const side = bars.slice(i - wing, i).concat(bars.slice(i + 1, i + 1 + wing));
    if (side.every((x) => b.high > x.high))
      out.push({ kind: "HIGH", time: b.time, price: b.high });
    if (side.every((x) => b.low < x.low))
      out.push({ kind: "LOW", time: b.time, price: b.low });
  }
  return out;
}

export function analyzeMeanReversion(candles, symbol = "MNQ") {
  const base = { symbol, observe_only: true, can_place_orders: false,
    execution: "NONE", delayed: true, state: "NO_DATA", plan: null };
  const bars = (candles || []).filter(valid).sort((a, b) => a.time - b.time);
  if (bars.length < 30) return base;
  const day = etDate(bars[bars.length - 1].time);
  const session = bars.filter((c) => etDate(c.time) === day);
  if (session.length < 30) return { ...base, session_date_et: day };
  const last = session[session.length - 1];
  const bars5 = aggregate(session, 300);
  // Balance anchors: VWAP (TWAP fallback labeled), EMA21, balance mid.
  let pv = 0, vol = 0;
  for (const c of session) {
    const tp = (c.high + c.low + c.close) / 3, v = c.volume || 0;
    pv += tp * v; vol += v;
  }
  const vwapKind = vol > 0 ? "VWAP" : "TWAP_FALLBACK";
  const vwap = vol > 0 ? pv / vol
    : session.reduce((a, c) => a + c.close, 0) / session.length;
  const ema21 = ema(bars5.map((c) => c.close), 21);
  const balanceMid = (vwap + ema21) / 2;
  const a = atr(bars5) || Math.max(last.high - last.low, 0.25);
  const stretchPts = last.close - vwap;
  const stretchAtr = stretchPts / a;
  const stretched = Math.abs(stretchAtr) >= 2;
  const dir = stretchPts > 0 ? "SHORT" : "LONG"; // fade direction
  // Supply/demand zone at the extreme: swing cluster near session extreme.
  const sw = swings(bars5);
  const extreme = dir === "SHORT"
    ? Math.max(...session.map((c) => c.high))
    : Math.min(...session.map((c) => c.low));
  const tol = Math.max(a * 0.5, symbol === "ES" ? 1 : 4);
  const zonePts = sw.filter((s) => Math.abs(s.price - extreme) <= tol)
    .map((s) => s.price).concat([extreme]);
  const zone = { kind: dir === "SHORT" ? "SUPPLY" : "DEMAND",
    low: r2(Math.min(...zonePts)), high: r2(Math.max(...zonePts)) };
  // Exhaustion/rejection on last 5m bars: wick into zone, close back out,
  // range contraction vs prior push.
  const recent = bars5.slice(-3);
  const rej = recent.some((c) => {
    const range = Math.max(c.high - c.low, 1e-9);
    return dir === "SHORT"
      ? c.high >= zone.low && c.close < zone.low &&
        (c.high - Math.max(c.open, c.close)) / range >= 0.35
      : c.low <= zone.high && c.close > zone.high &&
        (Math.min(c.open, c.close) - c.low) / range >= 0.35;
  });
  const ranges = bars5.map((c) => c.high - c.low);
  const contraction = ranges.length >= 4 &&
    ranges[ranges.length - 1] < ranges[ranges.length - 3];
  const exhaustion = rej || (stretched && contraction &&
    (dir === "SHORT" ? last.close < recent[0].close
                     : last.close > recent[0].close));
  // Invalidation: 5m close beyond zone (reclaim = trend continuation).
  const invalidated = dir === "SHORT"
    ? bars5[bars5.length - 1].close > zone.high + tol * 0.25
    : bars5[bars5.length - 1].close < zone.low - tol * 0.25;
  let state = "BALANCED";
  if (stretched && invalidated) state = "INVALIDATED_TREND_CONTINUATION";
  else if (stretched && exhaustion) state = `EXHAUSTION_FADE_${dir}`;
  else if (stretched) state = `WATCH_STRETCHED_${dir === "SHORT" ? "UP" : "DOWN"}`;
  // Shelf: most-touched swing between entry and balance (TP2), else balance.
  const lo = Math.min(last.close, balanceMid), hi = Math.max(last.close, balanceMid);
  const shelfCands = sw.filter((s) => s.price > lo && s.price < hi);
  const shelf = shelfCands.length
    ? shelfCands.sort((x, y) => Math.abs(x.price - balanceMid) -
        Math.abs(y.price - balanceMid))[0].price : balanceMid;
  let plan = null;
  if (state.startsWith("EXHAUSTION")) {
    const entry = last.close;
    const stop = dir === "SHORT" ? zone.high + tol * 0.25
                                 : zone.low - tol * 0.25;
    const tp1 = entry + (balanceMid - entry) / 2;
    const tp2 = shelf;
    const riskPts = Math.abs(entry - stop);
    const riskUsd = riskPts * (DOLLARS[symbol] || 2);
    plan = { display_only: true, direction: dir, entry: r2(entry),
      stop: r2(stop), tp1_partial_50pct_then_breakeven: r2(tp1),
      tp2_shelf: r2(tp2), balance_mid: r2(balanceMid),
      risk_pts: r2(riskPts), risk_usd_per_contract: r2(riskUsd),
      over_369: riskUsd > 369,
      invalidation: dir === "SHORT"
        ? `5m close above ${r2(zone.high + tol * 0.25)}`
        : `5m close below ${r2(zone.low - tol * 0.25)}` };
  }
  return { ...base, session_date_et: day, state, last_close: r2(last.close),
    vwap: r2(vwap), vwap_kind: vwapKind, ema21: r2(ema21),
    balance_mid: r2(balanceMid), atr5m: r2(a),
    stretch_pts: r2(stretchPts), stretch_atr: r2(stretchAtr),
    stretched, zone, exhaustion, contraction, plan };
}

export function summarizeMR(a, lang = "en") {
  if (!a || a.state === "NO_DATA")
    return lang === "es" ? `${a?.symbol || ""} sin datos`
                         : `${a?.symbol || ""} no data`;
  const es = lang === "es";
  return `${a.symbol} ${a.state} · ${es ? "último" : "last"} ${a.last_close}` +
    ` · ${a.vwap_kind} ${a.vwap} · EMA21 ${a.ema21}` +
    ` · ${es ? "equilibrio" : "balance"} ${a.balance_mid}` +
    ` · ${es ? "estiramiento" : "stretch"} ${a.stretch_atr} ATR` +
    ` · ${a.zone.kind} ${a.zone.low}–${a.zone.high}` +
    (es ? " · retrasado, solo observar" : " · delayed, observe-only");
}
