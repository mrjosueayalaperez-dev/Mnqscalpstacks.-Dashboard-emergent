import React from "react";
import { selectOpportunity, explainDecision } from "./opportunitySelectorV5";

/**
 * V5 Dual-Market Opportunity Center — top-of-dashboard prototype panel.
 * Defaults to AWAITING DATA / WAIT (not connected to live data by itself);
 * renders only supplied candidate values, labels feed class honestly.
 * Paper only; no order controls.
 */
function MarketCard({ m }) {
  const dash = "—";
  const row = (label, value) => (
    <div style={{ display: "flex", justifyContent: "space-between" }}>
      <span>{label}</span><span>{value == null ? dash : value}</span>
    </div>
  );
  return (
    <div data-testid={`v5-${m.instrument.toLowerCase()}`} style={{ flex: 1, minWidth: 220 }}>
      <h3>{m.instrument}</h3>
      <div>{m.status}</div>
      {row("Feed", m.feedClass)}
      {row("Market bias", m.bias)}
      {row("INNER / OUTER", m.tier)}
      {row("Volume confirmation",
        m.volumeConfirmed ? `${m.volumeSource}` : dash)}
      {row("Entry", m.entry)}{row("Stop", m.stop)}
      {row("TP1", m.tp1)}{row("TP2", m.tp2)}
      <div>{m.qualified ? "QUALIFIED" : "WAIT"}</div>
      {m.reasons.length > 0 && <div>{m.reasons.join(", ")}</div>}
    </div>
  );
}

export default function OpportunityCenterV5({ mnq, es, openPosition, dailyPnl, esRiskApproved, lang }) {
  const decision = selectOpportunity({ mnq, es, openPosition, dailyPnl, esRiskApproved });
  return (
    <section data-testid="opportunity-center-v5">
      <h2>MNQ COMMAND CENTER</h2>
      <div>STRATEGY B · INTELLIGENCE V5</div>
      <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
        <MarketCard m={decision.mnq} />
        <MarketCard m={decision.es} />
      </div>
      <div>ENFORCER — RISK CONTROL: Maximum one paper position across both markets</div>
      <div>OPPORTUNITY SELECTOR: {explainDecision(decision, lang)}</div>
      <div>MNQ and ES evaluated independently. Paper only — no live execution.</div>
    </section>
  );
}
