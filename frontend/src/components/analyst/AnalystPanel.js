import React from "react";
import { Activity, BookOpen, Brain, Shield } from "lucide-react";

// AnalystPanel — read-only display of ONE Analyst Intelligence result
// (the analyst_intelligence.analyze() output shape) alongside the
// paper-bridge status (the GET /api/paper-bridge/status shape built
// by backend/paper_bridge_api.py: a `risk` block carrying
// automation_paused / kill_switch / risk_approval_status, and a
// `paper` block carrying position / executions / journal_entries /
// fills_source).
//
// INTENDED INTEGRATION POINT (not wired by this change): import this
// component in the dashboard view that already renders
// operator/PaperBridgePanel and mount it as
//   <AnalystPanel analysis={analysis} bridgeStatus={bridgeStatus} />
// with both objects supplied by the parent. This component performs
// NO data fetching of its own and is deliberately not mounted in
// App.js or any route yet — integration stays isolated until the
// Analyst endpoint that supplies `analysis` is reviewed.
//
// Hard rules for this surface:
// - Intelligence only — not an order. A proposal is a proposal: it is
//   never rendered as a trade, and section 1 contains no fill or
//   execution language at all.
// - No order buttons, no order-related handlers, no fetch calls, no
//   secrets — this file only renders the two props it is given.
// - Paper/simulated state is labeled PAPER / SIMULATED wherever a
//   position or a fill is shown, exactly as the payload states it.

const fmt = (v, digits = 2) =>
  typeof v === "number" && Number.isFinite(v) ? v.toFixed(digits) : "—";

const text = (v) =>
  v === null || v === undefined || v === "" ? "—" : String(v);

// A timeframe assessment / context field may arrive as a plain string
// ("LONG") or as an object ({bias, direction, status, ...}); render
// the first recognizable label, never "[object Object]".
const labelOf = (v) => {
  if (v === null || v === undefined) return "—";
  if (typeof v === "string" || typeof v === "number") return String(v);
  if (typeof v === "object") {
    return text(
      v.bias ?? v.direction ?? v.label ?? v.state ?? v.status ??
        v.relationship ?? v.position ?? v.summary
    );
  }
  return "—";
};

const Row = ({ label, children, testId }) => (
  <div className="flex items-center justify-between gap-2" data-testid={testId}>
    <span className="text-zinc-500 shrink-0">{label}</span>
    <span className="font-mono text-zinc-200 text-right truncate">{children}</span>
  </div>
);

const SectionTitle = ({ children, testId }) => (
  <h4
    className="text-[0.55rem] font-black uppercase tracking-wider text-zinc-500 mb-1"
    data-testid={testId}
  >
    {children}
  </h4>
);

const REC_STYLES = {
  PROPOSE_FOR_REVIEW:
    "bg-[#FFCC00]/15 border-[#FFCC00]/40 text-[#FFCC00]",
  WAIT: "bg-white/5 border-white/15 text-zinc-300",
  OBSERVE: "bg-[#007AFF]/15 border-[#007AFF]/40 text-[#7db8ff]",
};

function ReasonList({ title, items, testId }) {
  const list = Array.isArray(items) ? items : [];
  return (
    <div data-testid={testId}>
      <SectionTitle>{title}</SectionTitle>
      {list.length === 0 && (
        <div className="text-zinc-600 italic">None recorded.</div>
      )}
      {list.length > 0 && (
        <ul className="space-y-0.5">
          {list.map((r, i) => (
            <li key={i} className="font-mono text-zinc-300">
              {typeof r === "string" ? r : labelOf(r)}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function AnalystPanel({ analysis, bridgeStatus }) {
  // Bridge status: accept the real nested status shape
  // ({risk: {...}, paper: {...}}) and, defensively, a flat risk block.
  const status = bridgeStatus || {};
  const risk = status.risk || status || {};
  const paper = status.paper || {};
  const position = paper.position || {};
  const executions = Array.isArray(paper.executions) ? paper.executions : [];
  const journalCount =
    typeof paper.journal_entries === "number" ? paper.journal_entries : null;

  const riskGate = (
    <div data-testid="analyst-risk-gate">
      <SectionTitle>
        <span className="flex items-center gap-1">
          <Shield className="w-3 h-3 text-[#FF3B30]" /> Strategy B Risk Gate
        </span>
      </SectionTitle>
      <div className="space-y-0.5 rounded-sm border border-[#FF3B30]/30 bg-[#FF3B30]/[0.04] px-2 py-1.5">
        <Row label="Risk approval status">
          {text(risk.risk_approval_status)}
        </Row>
        <Row label="Automation paused">
          {typeof risk.automation_paused === "boolean"
            ? risk.automation_paused
              ? "PAUSED"
              : "NOT PAUSED"
            : "—"}
        </Row>
        <Row label="Kill switch">
          {typeof risk.kill_switch === "boolean"
            ? risk.kill_switch
              ? "ON"
              : "OFF"
            : "—"}
        </Row>
        {risk.automated_entries && (
          <Row label="Automated entries">{text(risk.automated_entries)}</Row>
        )}
      </div>
    </div>
  );

  const hasPosition = !!position.side;
  const paperBridge = (
    <div data-testid="analyst-paper-bridge">
      <SectionTitle>
        <span className="flex items-center gap-1">
          <BookOpen className="w-3 h-3 text-[#a855f7]" /> Paper Bridge /
          Simulated Execution — SIMULATED
        </span>
      </SectionTitle>
      <div className="space-y-0.5">
        <Row label="Position (SIM)">
          {hasPosition
            ? `${position.side} x${text(position.qty)} @ ${fmt(position.avg_entry)}`
            : "No open paper position"}
        </Row>
        {hasPosition && (
          <Row label="Stop / Target (SIM)">
            {fmt(position.sl_price)} / {fmt(position.tp_price)}
          </Row>
        )}
        <Row label="Journal entries">
          {journalCount === null ? "—" : journalCount}
        </Row>
        <Row label="Bridge records">{executions.length}</Row>
        <Row label="Fills source">{text(paper.fills_source || "SIMULATED")}</Row>
      </div>
      {executions.length > 0 && (
        <div className="space-y-1 mt-1 max-h-32 overflow-y-auto">
          {executions.map((e, i) => (
            <div
              key={e.signal_id || i}
              className="bg-white/[0.02] rounded-sm px-2 py-1 font-mono text-zinc-400"
              data-testid={`analyst-execution-${i}`}
            >
              {(e.strategy_id || "—") + " · " + (e.status || "—")}
              {e.reason ? ` · ${e.reason}` : ""}
              {e.order && typeof e.order.fill_price === "number"
                ? ` · fill (SIMULATED) @ ${e.order.fill_price.toFixed(2)}`
                : ""}
            </div>
          ))}
        </div>
      )}
    </div>
  );

  if (!analysis || typeof analysis !== "object") {
    return (
      <div
        className="bg-[#121212] border border-white/10 rounded-sm p-3"
        data-testid="analyst-panel"
      >
        <h3 className="text-[0.6rem] font-black uppercase tracking-wider text-zinc-500 mb-2 flex items-center gap-1.5">
          <Brain className="w-3.5 h-3.5 text-[#007AFF]" />
          Analyst Intelligence · PAPER
        </h3>
        <div
          className="text-center py-3 text-[0.55rem] text-zinc-500 italic"
          data-testid="analyst-unavailable"
        >
          No analysis available.
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-[0.55rem] mt-2">
          {riskGate}
          {paperBridge}
        </div>
      </div>
    );
  }

  const dq = analysis.data_quality || {};
  const range = analysis.range || {};
  const rangeValid =
    typeof range.high === "number" && typeof range.low === "number";
  const vwap = analysis.vwap_context;
  const tf = analysis.tf_assessments || {};
  const tfKeys = ["15m", "5m", "1m"].filter((k) => tf[k] !== undefined);
  const tfLabels = tfKeys.map((k) => labelOf(tf[k]).toUpperCase());
  const tfUnique = [...new Set(tfLabels.filter((x) => x !== "—"))];
  const tfAgreement =
    tfLabels.length === 0 || tfUnique.length === 0
      ? null
      : tfUnique.length === 1
        ? `AGREEMENT — all timeframes ${tfUnique[0]}`
        : "CONFLICT — timeframes disagree; WAIT posture";
  const confidence = analysis.confidence || {};
  const rec = analysis.recommendation || "—";
  const swingsHigh = Array.isArray(analysis.swing_highs)
    ? analysis.swing_highs.length
    : null;
  const swingsLow = Array.isArray(analysis.swing_lows)
    ? analysis.swing_lows.length
    : null;

  return (
    <div
      className="bg-[#121212] border border-white/10 rounded-sm p-3"
      data-testid="analyst-panel"
    >
      <h3 className="text-[0.6rem] font-black uppercase tracking-wider text-zinc-500 mb-2 flex items-center gap-1.5">
        <Brain className="w-3.5 h-3.5 text-[#007AFF]" />
        Analyst Intelligence
        <span className="px-1 py-0 text-[0.5rem] font-black tracking-wider rounded bg-white/10 text-zinc-300">
          {text(analysis.instrument)}
        </span>
        <span
          className={`px-1.5 py-0.5 rounded-sm border text-[0.5rem] font-black tracking-wider ${
            REC_STYLES[rec] || REC_STYLES.WAIT
          }`}
          data-testid="analyst-recommendation"
        >
          {rec}
        </span>
      </h3>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-[0.55rem]">
        {/* (1) ANALYST INTELLIGENCE */}
        <div data-testid="analyst-intelligence">
          <SectionTitle>
            <span className="flex items-center gap-1">
              <Activity className="w-3 h-3 text-[#007AFF]" /> Analyst
              Intelligence
            </span>
          </SectionTitle>
          <div className="text-[#FFCC00] font-bold mb-1">
            Intelligence only — not an order
          </div>
          <div className="space-y-0.5">
            <Row label="Analyst status">{text(analysis.analyst_status)}</Row>
            <Row label="Data quality / connection">
              {text(dq.status ?? dq.label)}
            </Row>
            <Row label="Analysis time">{text(analysis.timestamp)}</Row>
            <Row label="Market structure">
              {labelOf(analysis.market_structure)}
            </Row>
            <Row label="Range state">{text(range.state)}</Row>
            {rangeValid && (
              <Row label="Range high / low">
                {fmt(range.high)} / {fmt(range.low)}
              </Row>
            )}
            <Row label="Touches high / low">
              {text(range.touches_high)} / {text(range.touches_low)}
            </Row>
            <Row label="VWAP context">{labelOf(vwap)}</Row>
            {typeof (vwap || {}).value === "number" && (
              <Row label="VWAP value">{fmt(vwap.value)}</Row>
            )}
            {(swingsHigh !== null || swingsLow !== null) && (
              <Row label="Swing highs / lows">
                {swingsHigh === null ? "—" : swingsHigh} /{" "}
                {swingsLow === null ? "—" : swingsLow}
              </Row>
            )}
            <Row label="Directional context">
              {labelOf(analysis.directional_context)}
            </Row>
            <Row label="Confidence score">
              {typeof confidence.score === "number"
                ? fmt(confidence.score)
                : "—"}
            </Row>
            {confidence.calculation && (
              <div className="text-zinc-500">
                Confidence basis
                <div className="font-mono text-zinc-300 break-words">
                  {labelOf(confidence.calculation)}
                </div>
              </div>
            )}
          </div>

          <div className="mt-2">
            <SectionTitle>Timeframe Biases</SectionTitle>
            <div className="space-y-0.5">
              {tfKeys.length === 0 && (
                <div className="text-zinc-600 italic">
                  No timeframe assessments recorded.
                </div>
              )}
              {tfKeys.map((k) => (
                <Row key={k} label={k}>
                  {labelOf(tf[k])}
                </Row>
              ))}
            </div>
            {tfAgreement && (
              <div
                className={`mt-1 px-2 py-1 rounded-sm border font-black tracking-wider ${
                  tfAgreement.startsWith("CONFLICT")
                    ? "border-[#FF3B30]/40 bg-[#FF3B30]/10 text-[#FF3B30]"
                    : "border-[#34C759]/40 bg-[#34C759]/10 text-[#34C759]"
                }`}
                data-testid="analyst-tf-agreement"
              >
                {tfAgreement}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 gap-2 mt-2">
            <ReasonList
              title="Reasons For"
              items={analysis.reasons_for}
              testId="analyst-reasons-for"
            />
            <ReasonList
              title="Reasons Against"
              items={analysis.reasons_against}
              testId="analyst-reasons-against"
            />
            <ReasonList
              title="Invalidating Conditions"
              items={analysis.invalidating_conditions}
              testId="analyst-invalidating"
            />
          </div>
        </div>

        {/* (2) STRATEGY B RISK GATE */}
        {riskGate}

        {/* (3) PAPER BRIDGE / SIMULATED EXECUTION */}
        {paperBridge}
      </div>
    </div>
  );
}
