// Phase XI — Integrated Super Intelligence Command Center wiring logic.
// Pure mapping from live backend payloads (operator/state, agent-context,
// agent-reports, paper-bridge/journal, deployment, paper-bridge/status)
// into the props the already-built panels consume. Supplied evidence only:
// missing sources stay null/empty so panels render their honest
// NO_*_SUPPLIED / UNVERIFIABLE defaults. Nothing is fabricated, delayed or
// proxy data is never labeled real-time CME, and no panel gains order or
// risk authority. Paper only: 1 MNQ, $369/trade, -$600 daily (founder
// Dec 17, 2026 ruling; the old $300 host value was corrected in PR #124).
const LIMITS = { maxPlannedRiskPerTrade: 369, dailyMaxLoss: -600, contracts: 1,
  paperOnly: true, canPlaceOrders: false, canModifyRisk: false,
  tradePermission: false, autoApply: false };

const PANELS_WIRED = [
  'OpportunityCenterV5', 'CoordinatedIntelligencePanel', 'Phase6BriefingPanel',
  'IntelligenceCorePanel', 'ResearchLabPanel', 'MissionControlPanel',
  'ScenarioEnginePanel', 'ChartTeachPanel', 'LivingIntelligencePanel',
];

function journalEntries(payload) {
  const j = payload && payload.journal;
  if (Array.isArray(j)) return j;
  if (j && Array.isArray(j.entries)) return j.entries;
  if (j && j.journal && Array.isArray(j.journal.entries)) return j.journal.entries;
  return [];
}
const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const kindOf = (e) => String((e && (e.kind || e.event || e.action)) || '').toUpperCase();

// The backend journal wraps each row as {seq, ts, signal_id, kind,
// entry: {...}} (paper_bridge_api.read_journal_rows). Reading fill/
// pnl/instrument off the wrapper silently produced MNQ/null values
// in Phase VI / Intelligence Core / Decision Center. Unwrap once,
// wrapper kind/ts/signal_id win, entry fields fill the rest.
function unwrapJournalRow(row) {
  if (!row || typeof row !== 'object') return null;
  const inner = row.entry && typeof row.entry === 'object' ? row.entry : {};
  const { entry: _wrapped, ...flat } = row;
  return { ...flat, ...inner,
    entry_price: inner.entry_price ?? (typeof row.entry === 'number' ? row.entry : flat.entry_price),
    kind: row.kind ?? inner.kind ?? inner.event ?? inner.action,
    ts: row.ts ?? inner.ts ?? inner.timestamp ?? inner.time,
    seq: row.seq ?? inner.seq ?? null,
    signal_id: row.signal_id ?? inner.signal_id ?? null };
}
function journalTotal(payload) {
  const j = payload && payload.journal;
  const total = j && (j.total ?? (j.journal && j.journal.total));
  return Number.isSafeInteger(total) && total >= 0 ? total : null;
}

// Map journal rows to the overnight shape Phase VI / Intelligence Core /
// Coordinated Intelligence consume. Entry/stop/target come only from the
// journal's own fill/sl/tp fields; TP2 is not a journal field and is never
// invented here (analytical/display-only elsewhere).
function overnightFromJournal(entries) {
  const executions = [], exits = [], rejections = [];
  (entries || []).forEach((row) => {
    const e = unwrapJournalRow(row);
    if (!e) return;
    const k = kindOf(e);
    const time = e.ts || e.time || e.timestamp || null;
    if (/EXECUTION|ENTRY|FILL/.test(k) && !/EXIT/.test(k)) {
      executions.push({ time, instrument: e.instrument || e.symbol || null,
        side: e.side || e.action || null, qty: num(e.qty),
        entry: num(e.fill_price ?? e.entry_price),
        stop: num(e.sl_price ?? e.stop_loss ?? e.stop),
        target: num(e.tp_price ?? e.target),
        operativeWidth: num(e.operative_width ?? e.operativeWidth),
        signalTime: e.signal_ts || e.signalTime || null });
    } else if (/EXIT/.test(k)) {
      exits.push({ time, reason: e.reason || e.exit_reason || k,
        pnl: num(e.exit_pnl ?? e.pnl ?? e.realized_pnl), price: num(e.fill_price ?? e.exit_price),
        targetReached: typeof e.target_reached === 'boolean' ? e.target_reached : null,
        stopReached: typeof e.stop_reached === 'boolean' ? e.stop_reached : null });
    } else if (/REJECT/.test(k)) {
      rejections.push({ time, qualified: e.qualified === true,
        reason: e.reason || e.rejection_reason || k,
        instrument: e.instrument || e.symbol || null });
    }
  });
  return { executions, exits, rejections,
    evidence: (entries || []).map((row) => { const e = unwrapJournalRow(row);
      return { kind: kindOf(e) || '?', time: (e && e.ts) || null,
        seq: e ? e.seq : null, signalId: e ? e.signal_id : null }; }) };
}

// Normalize agent-reports payloads to [{agent, status, signed, timestamp}].
function agentReportsFrom(payload) {
  const raw = payload && payload.agentReports;
  const list = Array.isArray(raw) ? raw
    : (raw && Array.isArray(raw.reports)) ? raw.reports
    : (raw && typeof raw === 'object') ? Object.entries(raw).map(([agent, r]) =>
        ({ agent, ...(r && typeof r === 'object' ? r : { status: r }) }))
    : [];
  return list.filter((r) => r && (r.agent_id || r.agent || r.id)).map((r) => ({
    agent: r.agent_id || r.agent || r.id,
    status: r.report?.status || r.status || 'UNKNOWN',
    signed: r.signed === true,
    timestamp: r.report?.generated_at || r.timestamp || r.generated_at || null,
    records: num(r.report?.record_count ?? r.records ?? r.record_count) }));
}

// Feed descriptor panels label from: deployment payload wins; never CME-live
// unless the backend itself says live_cme true with a CME source.
function feedFrom(payload) {
  const d = (payload && payload.deployment) || {};
  const label = d.feed_label || d.feed || null;
  if (d.live_cme === true) return { source: 'CME', liveCme: true, label };
  if (label && /SPX500|proxy|CFD/i.test(String(label)))
    return { source: 'SPX500 CFD proxy', liveCme: false, label };
  if (label || d.git_commit) return { source: 'supplied tape (delayed)', liveCme: false, label };
  return null; // panels render FEED UNVERIFIED
}

// Coordinated Intelligence consumes flat {timestamp, instrument,
// kind, qualified} events, {id, status, signed, timestamp} agent
// reports and feed.feedClass. Phase XI previously passed the raw
// wrapped journal rows, {agent} reports and {source} feed, so the
// panel always rendered NO_EVIDENCE / NO_REPORT / FEED_STATE missing
// even when evidence was supplied. Map shapes here; values are the
// supplied ones only, feed class never upgrades to cme_realtime
// unless the backend itself reported live CME.
function coordinatedProps(payload) {
  const feed = feedFrom(payload);
  return {
    journalEvents: journalEntries(payload).map((row) => {
      const e = unwrapJournalRow(row);
      if (!e) return null;
      const decision = e.bridge && e.bridge.risk_decision;
      const qualification = decision && decision.detail
        && decision.detail.qualification_status;
      return { timestamp: e.ts || null, kind: kindOf(e) || null,
        instrument: e.instrument || e.symbol || null,
        qualified: e.qualified === true || qualification === 'qualified'
          || qualification === 'qualified_alert_reported',
        seq: e.seq, signalId: e.signal_id };
    }).filter(Boolean),
    agentReports: agentReportsFrom(payload).map((r) => ({
      id: r.agent, status: r.status, signed: r.signed,
      timestamp: r.timestamp })),
    feed: feed ? { feedClass: feed.liveCme ? 'cme_realtime'
      : /proxy/i.test(feed.source) ? 'proxy' : 'delayed',
      source: feed.source } : null,
  };
}

// Founder Decision Center summary: counts only from supplied payloads,
// pending decisions named, no unsupported PASS.
function decisionCenter(payload, lang) {
  const op = (payload && payload.operator) || null;
  const bridge = (payload && payload.bridge) || null;
  const entries = journalEntries(payload);
  const overnight = overnightFromJournal(entries);
  const reports = agentReportsFrom(payload);
  const es = lang === 'es';
  const pending = [];
  if (!bridge || bridge.sim101_connected !== true)
    pending.push(es
      ? 'Compilar NinjaTrader Sim101 + handshake (Windows del fundador)'
      : 'NinjaTrader Sim101 compile + handshake (founder Windows machine)');
  pending.push(es ? 'PASS/FAIL independiente de Zelator (Fases VI-XI)'
    : 'Zelator independent PASS/FAIL (Phases VI-XI)');
  pending.push(es ? 'Aceptación con sesión iniciada (escritorio + Android)'
    : 'Signed-in device acceptance (desktop + Android)');
  return { capability: 'phase11-founder-decision-center',
    paperOnly: true, dailyPnl: op ? num(op.daily_pnl) : null,
    positionFlat: op ? (op.position_flat ?? null) : null,
    journalEntries: entries.length,
    journalTotal: journalTotal(payload),
    journalCoverage: journalTotal(payload) === null ? 'UNKNOWN'
      : journalTotal(payload) > entries.length ? 'BOUNDED_TAIL'
      : 'ALL_ROWS_REPORTED',
    journalSource: 'GET /api/paper-bridge/journal?limit=200 (observed rows only)',
    executions: overnight.executions.length, exits: overnight.exits.length,
    agentsReporting: reports.map((r) => r.agent),
    sim101: bridge ? { compiled: bridge.sim101_compiled === true,
      connected: bridge.sim101_connected === true } : 'UNVERIFIABLE',
    pendingDecisions: pending, autoExecute: false, ...LIMITS };
}

// Acceptance checklist status as wired in this PR — honest states only.
function acceptanceStatus() {
  return [
    { id: 1, item: 'Three intelligences analyze one setup', status: 'WIRED_PANEL_EVIDENCE_SUPPLIED_ONLY' },
    { id: 2, item: 'Nine agents via MNQ AI Connect', status: 'WIRED_AGENT_CONTEXT_AND_OVERSIGHT' },
    { id: 3, item: 'A8 verifies an execution', status: 'WIRED_JOURNAL_EVIDENCE' },
    { id: 4, item: 'A9 rejects invalid risk', status: 'LOGIC_TESTED_DEVICE_OWED' },
    { id: 5, item: 'Stale-target reproduced + corrected', status: 'DONE_PR122_AUDIT_10_INVALID_10_VALID' },
    { id: 6, item: '20 audit examples classified', status: 'DONE_FAR_TARGET_AUDIT_DEC23' },
    { id: 7, item: 'NinjaTrader Sim101 reconciles', status: 'BLOCKED_SIM101_COMPILE' },
    { id: 8, item: 'Entry/stop/TP1/TP2 markers', status: 'WIRED_SIX_CHART_TP2_ANALYTICAL' },
    { id: 9, item: 'Enforcer/Teacher consistent evidence', status: 'WIRED_SHARED_EVIDENCE' },
    { id: 10, item: 'Avatar interrupt + audio ownership', status: 'WIRED_TOGGLE_DEVICE_OWED' },
    { id: 11, item: 'Persistent memory survives restart', status: 'NOT_PROVEN_DURABLE_STORE_FOLLOWUP' },
    { id: 12, item: 'Delayed data cannot masquerade as real-time', status: 'ENFORCED_FEED_LABELS' },
    { id: 13, item: 'Founder authorization controls intact', status: 'ENFORCED_NO_ORDER_AUTHORITY' },
    { id: 14, item: 'Desktop + mobile usable', status: 'DEVICE_ACCEPTANCE_OWED' },
    { id: 15, item: 'Live-money execution unavailable', status: 'ENFORCED_PAPER_ONLY' },
  ];
}

module.exports = { LIMITS, PANELS_WIRED, journalEntries, journalTotal,
  unwrapJournalRow, overnightFromJournal, coordinatedProps,
  agentReportsFrom, feedFrom, decisionCenter, acceptanceStatus };
