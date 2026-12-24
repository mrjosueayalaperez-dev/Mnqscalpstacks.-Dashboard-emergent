/**
 * Journal-derived P&L session counters — frontend mirror of
 * backend/pnl_sessions.py (founder directive Dec 23, 2026).
 * Day / overnight / calendar are separate counters derived from
 * execution-journal EXIT rows, never from an in-memory total, so
 * deploys/restarts cannot lose, duplicate, or reset them.
 * Boundaries ET: day flatten 15:30, evening 18:00–04:00 flatten
 * (04:00 exit belongs to the overnight session started the prior
 * evening, and to its own calendar date). Paper only, 1 MNQ,
 * $369/trade, -$600 daily. CommonJS for node --test.
 */
const LIMITS = { paperOnly: true, canPlaceOrders: false, contracts: 1,
  maxPlannedRiskPerTrade: 369, dailyMaxLoss: -600 };

const etParts = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/New_York", year: "numeric", month: "2-digit",
  day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});

function etOf(stamp) {
  const d = stamp instanceof Date ? stamp : new Date(stamp);
  if (Number.isNaN(d.getTime())) return null;
  const p = {};
  for (const part of etParts.formatToParts(d)) p[part.type] = part.value;
  const date = `${p.year}-${p.month}-${p.day}`;
  return { date, minutes: Number(p.hour) * 60 + Number(p.minute) };
}

function prevDate(iso) {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() - 1);
  return d.toISOString().slice(0, 10);
}

function recordedAttribution(entry, stamp) {
  // Recorded deadline/session wins over the exit clock: delayed
  // 04:00 flatten (04:00:09 ET) or restart-recovery late exit still
  // belongs to the overnight session started the prior evening.
  for (const name of ["time_exit", "late_exit_exception", "recovery"]) {
    const b = entry && entry[name];
    if (!b || !b.session_date || !(b.deadline_et || b.deadline)) continue;
    const dl = etOf(b.deadline_et || b.deadline);
    const cal = etOf(stamp);
    if (!dl || !cal) continue;
    const sess = String(b.session_date).slice(0, 10);
    return dl.minutes <= 4 * 60
      ? { bucket: "overnight", sessionDate: sess, calendarDate: cal.date, lateDayExit: false }
      : { bucket: "day", sessionDate: sess, calendarDate: cal.date, lateDayExit: true };
  }
  const reason = String((entry && (entry.exit_reason || entry.order_type)) || "").toUpperCase();
  const et = etOf(stamp);
  if (et && (reason === "TIME_EXIT" || reason === "LATE_EXIT_EXCEPTION")) {
    if (et.minutes > 4 * 60 && et.minutes <= 5 * 60 + 30)
      return { bucket: "overnight", sessionDate: prevDate(et.date), calendarDate: et.date, lateDayExit: false };
    if (et.minutes > 15 * 60 + 30 && et.minutes < 18 * 60)
      return { bucket: "day", sessionDate: et.date, calendarDate: et.date, lateDayExit: true };
  }
  return null;
}

function classifyExit(stamp) {
  const et = etOf(stamp);
  if (!et) return null;
  const m = et.minutes;
  if (m >= 18 * 60) return { bucket: "overnight", sessionDate: et.date, calendarDate: et.date, lateDayExit: false };
  if (m <= 4 * 60) return { bucket: "overnight", sessionDate: prevDate(et.date), calendarDate: et.date, lateDayExit: false };
  return { bucket: "day", sessionDate: et.date, calendarDate: et.date, lateDayExit: m > 15 * 60 + 30 };
}

function exitRows(rows) {
  const seen = new Set();
  const out = [];
  for (const row of rows || []) {
    if (!row || typeof row !== "object") continue;
    const entry = row.entry && typeof row.entry === "object" ? row.entry : row;
    const kind = String(row.kind || entry.action || "").toUpperCase();
    const pnl = entry.exit_pnl ?? entry.realized_pnl ?? entry.pnl;
    if (typeof pnl !== "number" || !Number.isFinite(pnl)) continue;
    if (!kind.includes("EXIT") && entry.exit_reason == null) continue;
    const stamp = entry.ts || row.ts || entry.timestamp || row.timestamp;
    const cls = recordedAttribution(entry, stamp) || classifyExit(stamp);
    if (!cls) continue;
    const signalId = row.signal_id || (entry.bridge && entry.bridge.signal_id) || entry.signal_id || null;
    const key = signalId ? `${signalId}|${stamp}|${pnl}` : `${entry.id || stamp}|${pnl}`;
    if (seen.has(key)) continue; // duplicate journaling never double-counts
    seen.add(key);
    out.push({ pnl: Math.round(pnl * 100) / 100, signalId, ...cls });
  }
  return out;
}

const stats = (list) => ({
  trades: list.length, exits: list.length,
  wins: list.filter((e) => e.pnl > 0).length,
  winRate: list.length ? Math.round((list.filter((e) => e.pnl > 0).length / list.length) * 10000) / 10000 : null,
  losses: list.filter((e) => e.pnl < 0).length,
  flat: list.filter((e) => e.pnl === 0).length,
  pnl: Math.round(list.reduce((a, e) => a + e.pnl, 0) * 100) / 100,
});

/** Counters for one ET date (default: today ET). `overnight` ended
 * that morning; `overnightStarting` begins that evening. */
function pnlSessionSummary(rows, dateEt) {
  const exits = exitRows(rows);
  const date = dateEt || etOf(new Date()).date;
  const prev = prevDate(date);
  const day = exits.filter((e) => e.bucket === "day" && e.sessionDate === date);
  const overEnd = exits.filter((e) => e.bucket === "overnight" && e.sessionDate === prev);
  const overStart = exits.filter((e) => e.bucket === "overnight" && e.sessionDate === date);
  const calendar = exits.filter((e) => e.calendarDate === date);
  return {
    dateEt: date, timezone: "America/New_York",
    source: "execution_journal_exit_rows", derivedFromJournal: true,
    daySession: { ...stats(day), sessionDate: date,
      lateExits: day.filter((e) => e.lateDayExit).length },
    overnightSession: { ...stats(overEnd), sessionDate: prev },
    overnightStarting: { ...stats(overStart), sessionDate: date },
    calendarDay: { ...stats(calendar), date },
    exitsConsidered: exits.length, ...LIMITS,
  };
}

const PNL_COPY = {
  en: { title: "Paper P&L — journal counters (ET)",
    day: "Day session", overnight: "Overnight (ended 4:00 AM)",
    overnightStarting: "Overnight (starting tonight)",
    calendar: "Calendar day", trades: "trades", bridge: "Bridge risk counter (not session profit)", winRate: "win rate",
    note: "Derived from execution-journal exits at read time — survives deploys/restarts, duplicates counted once, resets never erase history. Paper only · 1 MNQ · $369 / -$600." },
  es: { title: "P&L paper — contadores del diario (ET)",
    day: "Sesión del día", overnight: "Nocturna (terminó 4:00 AM)",
    overnightStarting: "Nocturna (empieza esta noche)",
    calendar: "Día calendario", trades: "operaciones", bridge: "Contador de riesgo del bridge (no es ganancia de sesión)", winRate: "tasa de ganancia",
    note: "Derivado de las salidas del diario al leer — sobrevive despliegues/reinicios, duplicados cuentan una vez, los reinicios nunca borran el historial. Solo paper · 1 MNQ · $369 / -$600." },
};

module.exports = { LIMITS, PNL_COPY, classifyExit, recordedAttribution, exitRows, pnlSessionSummary };
