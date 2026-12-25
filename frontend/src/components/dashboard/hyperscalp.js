// M&Q Hyperscalp Intelligence (Dec 25, 2026) — paper observe-only.
// Own implementation inspired by the public "choppy footprint / level-first
// hyperscalp" concept (FuturesAnalytica). No proprietary code/content copied.
// DISPLAY-ONLY: can_place_orders=false, execution=NONE, Strategy B and
// $369/-$600 gates untouched, delayed tape labeled.
// HONESTY: profile is a volume-at-price PROXY from delayed 1m bars (or
// time-at-price when volume is absent) — NOT true footprint/TPO/DOM.
// Delta is ESTIMATED from bar shape — NOT true bid/ask delta.
const r2 = (n) => Math.round(n * 100) / 100;
const valid = (c) => c && [c.time, c.open, c.high, c.low, c.close]
  .every((v) => typeof v === "number" && isFinite(v)) && c.high >= c.low;
// tick size / $ per tick / $ per point
const SPEC = { MNQ: { tick: 0.25, tickUsd: 0.5, ptUsd: 2 },
               ES: { tick: 0.25, tickUsd: 12.5, ptUsd: 50 } };
const FEES_RT = 4; // estimated round-trip fees $/contract, labeled estimate

function etDate(t) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York",
    year: "numeric", month: "2-digit", day: "2-digit" })
    .format(new Date(t * 1000));
}
function emaSeries(values, len) {
  const k = 2 / (len + 1); const out = []; let e = values[0];
  for (const v of values) { e = out.length ? v * k + e * (1 - k) : v; out.push(e); }
  return out;
}
function atr(bars, len = 14) {
  if (bars.length < 2) return null;
  const trs = bars.slice(1).map((c, i) => Math.max(c.high - c.low,
    Math.abs(c.high - bars[i].close), Math.abs(c.low - bars[i].close)));
  const s = trs.slice(-len);
  return s.reduce((a, b) => a + b, 0) / s.length;
}

// Volume-at-price proxy profile -> POC / VAH / VAL (70% value area).
function profile(bars, tick) {
  const hi = Math.max(...bars.map((b) => b.high));
  const lo = Math.min(...bars.map((b) => b.low));
  const range = Math.max(hi - lo, tick);
  const binSize = Math.max(tick, Math.round((range / 40) / tick) * tick);
  const hasVolume = bars.some((b) => (b.volume || 0) > 0);
  const bins = new Map();
  for (const b of bars) {
    const w = hasVolume ? (b.volume || 0) : 1;
    if (!w) continue;
    // spread weight across bins the bar traded through (proxy, not footprint)
    const from = Math.floor(b.low / binSize), to = Math.floor(b.high / binSize);
    const n = Math.max(1, to - from + 1);
    for (let i = from; i <= to; i++)
      bins.set(i, (bins.get(i) || 0) + w / n);
  }
  if (!bins.size) return null;
  const sorted = [...bins.entries()].sort((a, b) => a[0] - b[0]);
  const total = sorted.reduce((a, [, w]) => a + w, 0);
  const pocIdx = sorted.reduce((m, e) => (e[1] > m[1] ? e : m), sorted[0])[0];
  let loI = pocIdx, hiI = pocIdx, acc = bins.get(pocIdx);
  while (acc < total * 0.7) {
    const up = bins.get(hiI + 1) || 0, dn = bins.get(loI - 1) || 0;
    if (!up && !dn) break;
    if (up >= dn) { hiI++; acc += up; } else { loI--; acc += dn; }
  }
  const px = (i) => r2(i * binSize + binSize / 2);
  return { poc: px(pocIdx), vah: r2((hiI + 1) * binSize), val: r2(loI * binSize),
    bin_size: binSize,
    method: hasVolume ? "VOLUME_AT_PRICE_PROXY" : "TIME_AT_PRICE_PROXY_NO_VOLUME" };
}

export function analyzeHyperscalp(candles, symbol = "ES") {
  const spec = SPEC[symbol] || SPEC.ES;
  const base = { symbol, observe_only: true, can_place_orders: false,
    execution: "NONE", delayed: true, regime: "NO_DATA", plan: null,
    no_level_no_trade: true,
    labels: { profile: "PROXY_NOT_FOOTPRINT", delta: "ESTIMATED_NOT_TRUE_DELTA" } };
  const barsAll = (candles || []).filter(valid).sort((a, b) => a.time - b.time);
  if (barsAll.length < 40) return { ...base, state: "NO_DATA" };
  const day = etDate(barsAll[barsAll.length - 1].time);
  let bars = barsAll.filter((b) => etDate(b.time) === day);
  if (bars.length < 40) bars = barsAll.slice(-240);
  const last = bars[bars.length - 1];
  const price = last.close;
  const a = atr(bars.slice(-60)) || spec.tick * 4;

  // --- Regime classifier: efficiency ratio + EMA8/21 crosses ---
  const win = bars.slice(-60);
  const net = Math.abs(win[win.length - 1].close - win[0].close);
  const path = win.slice(1).reduce((s, b, i) =>
    s + Math.abs(b.close - win[i].close), 0) || 1;
  const efficiency = net / path;
  const closes = bars.map((b) => b.close);
  const e8 = emaSeries(closes, 8), e21 = emaSeries(closes, 21);
  let crosses = 0;
  for (let i = bars.length - 59; i < bars.length; i++)
    if (i > 0 && Math.sign(e8[i] - e21[i]) !== Math.sign(e8[i - 1] - e21[i - 1]))
      crosses++;
  const trendDir = e8[e8.length - 1] >= e21[e21.length - 1] ? "UP" : "DOWN";
  const regime = efficiency >= 0.4 && crosses <= 2 ? "TREND"
    : efficiency < 0.22 || crosses >= 4 ? "CHOPPY" : "BALANCE";

  // --- Level-first profile + VWAP ---
  const prof = profile(bars, spec.tick);
  const vol = bars.reduce((s, b) => s + (b.volume || 0), 0);
  const vwap = vol > 0
    ? bars.reduce((s, b) => s + ((b.high + b.low + b.close) / 3) * (b.volume || 0), 0) / vol
    : bars.reduce((s, b) => s + b.close, 0) / bars.length;
  const sessHi = Math.max(...bars.map((b) => b.high));
  const sessLo = Math.min(...bars.map((b) => b.low));
  const levels = prof ? [
    { name: "POC", price: prof.poc }, { name: "VAH", price: prof.vah },
    { name: "VAL", price: prof.val }, { name: "VWAP", price: r2(vwap) },
    { name: "SESSION_HIGH", price: sessHi }, { name: "SESSION_LOW", price: sessLo },
  ] : [];
  const nearest = levels.length ? levels.reduce((m, l) =>
    Math.abs(l.price - price) < Math.abs(m.price - price) ? l : m) : null;
  const distTicks = nearest ? Math.abs(price - nearest.price) / spec.tick : null;
  const tolTicks = Math.max(4, Math.round((a * 0.5) / spec.tick));
  const atLevel = distTicks !== null && distTicks <= tolTicks;
  const inMiddle = prof ? price < prof.vah && price > prof.val && !atLevel : true;
  const noLevelNoTrade = !atLevel;

  // --- Delta proxy (ESTIMATED) + absorption proxy (effort, no result) ---
  const recent = bars.slice(-15);
  const deltaProxy = recent.reduce((s, b) => {
    const rng = Math.max(b.high - b.low, spec.tick);
    return s + (b.volume || 0) * ((b.close - b.open) / rng);
  }, 0);
  const avgVol = bars.slice(-60).reduce((s, b) => s + (b.volume || 0), 0) /
    Math.min(60, bars.length);
  const effort = recent.slice(-5);
  const effortVol = effort.reduce((s, b) => s + (b.volume || 0), 0) / effort.length;
  const effortMove = Math.abs(effort[effort.length - 1].close - effort[0].open);
  const absorption = avgVol > 0 && effortVol >= avgVol * 1.4 &&
    effortMove <= a * 0.8
    ? (price <= (prof ? prof.poc : price) ? "BUYING_ABSORPTION_PROXY"
       : "SELLING_ABSORPTION_PROXY")
    : "NONE";

  // --- Display-only scalp plan (only at a level; middle = no trade) ---
  let plan = null, state = inMiddle ? "MIDDLE_NO_LEVEL_NO_TRADE"
    : atLevel ? "AT_LEVEL_WATCH" : "BETWEEN_LEVELS_WAIT";
  if (atLevel && prof) {
    const fadeLong = nearest.name === "VAL" || nearest.name === "SESSION_LOW" ||
      (nearest.name === "POC" && absorption === "BUYING_ABSORPTION_PROXY") ||
      (nearest.name === "VWAP" && trendDir === "UP");
    const fadeShort = nearest.name === "VAH" || nearest.name === "SESSION_HIGH" ||
      (nearest.name === "POC" && absorption === "SELLING_ABSORPTION_PROXY") ||
      (nearest.name === "VWAP" && trendDir === "DOWN");
    const dir = regime === "TREND"
      ? (trendDir === "UP" && fadeLong ? "LONG"
         : trendDir === "DOWN" && fadeShort ? "SHORT" : null)
      : fadeLong ? "LONG" : fadeShort ? "SHORT" : null;
    if (dir) {
      const entry = nearest.price;
      const stopTicks = Math.max(4, Math.round((a * 0.75) / spec.tick));
      const stop = r2(dir === "LONG" ? entry - stopTicks * spec.tick
                                     : entry + stopTicks * spec.tick);
      const target = dir === "LONG"
        ? (nearest.name === "VAL" ? prof.poc : prof.vah)
        : (nearest.name === "VAH" ? prof.poc : prof.val);
      const targetTicks = Math.round(Math.abs(target - entry) / spec.tick);
      const frictionUsd = FEES_RT + 2 * spec.tickUsd; // fees + 1 tick slip/side
      const breakevenTicks = Math.ceil(frictionUsd / spec.tickUsd);
      plan = { direction: dir, level: nearest.name, entry: r2(entry), stop,
        target: r2(target), stop_ticks: stopTicks, target_ticks: targetTicks,
        risk_usd_per_contract: r2(stopTicks * spec.tickUsd + frictionUsd),
        target_gross_usd: r2(targetTicks * spec.tickUsd),
        target_net_usd: r2(targetTicks * spec.tickUsd - frictionUsd),
        friction_usd_est: r2(frictionUsd), breakeven_ticks: breakevenTicks,
        over_369: stopTicks * spec.tickUsd + frictionUsd > 369,
        confirm: absorption !== "NONE" ? absorption
          : "WAIT_REJECTION_OR_ABSORPTION_PROXY" };
      state = absorption !== "NONE" ? "HYPERSCALP_WATCH_AT_LEVEL"
        : "AT_LEVEL_WAIT_CONFIRMATION";
    }
  }

  return { ...base, state, regime, trend_dir: trendDir,
    efficiency: r2(efficiency), ema_crosses_60: crosses, price: r2(price),
    atr_1m: r2(a), profile: prof, vwap: r2(vwap),
    vwap_method: vol > 0 ? "VWAP" : "TWAP_FALLBACK_NO_VOLUME",
    levels, nearest_level: nearest, dist_ticks: distTicks === null ? null
      : Math.round(distTicks), tol_ticks: tolTicks, at_level: atLevel,
    in_middle: inMiddle, no_level_no_trade: noLevelNoTrade,
    absorption_proxy: absorption,
    delta_proxy_est: Math.round(deltaProxy),
    delta_label: "ESTIMATED_NOT_TRUE_DELTA", plan };
}

export function summarizeHS(a, lang = "en") {
  const es = lang === "es";
  if (!a || a.regime === "NO_DATA")
    return es ? `${a?.symbol || ""} sin datos retrasados suficientes`
              : `${a?.symbol || ""} insufficient delayed data`;
  const mid = a.no_level_no_trade
    ? (es ? " · SIN NIVEL = NO OPERAR (medio)" : " · NO LEVEL = NO TRADE (middle)")
    : "";
  const lvl = a.nearest_level
    ? ` · ${a.nearest_level.name} ${a.nearest_level.price} (${a.dist_ticks}t)` : "";
  const prof = a.profile
    ? ` · POC ${a.profile.poc} VAH ${a.profile.vah} VAL ${a.profile.val} [${a.profile.method}]` : "";
  return `${a.symbol} ${a.regime}${a.regime === "TREND" ? " " + a.trend_dir : ""}` +
    ` @ ${a.price}${lvl}${prof} · Δest ${a.delta_proxy_est}` +
    ` · ${a.absorption_proxy}${mid} · ${a.state}`;
}
