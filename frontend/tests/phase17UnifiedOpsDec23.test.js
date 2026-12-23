"use strict";
const test = require("node:test");
const assert = require("node:assert");
const m = require("../src/components/dashboard/phase17UnifiedOps");
const P = { source: "journal", timestamp: "2026-12-23T15:00:00Z" };

test("boundaries paper $369/-$600 no authority", () => {
  assert.equal(m.BOUNDARIES.maxPlannedRiskPerTrade, 369);
  assert.equal(m.BOUNDARIES.dailyMaxLoss, -600);
  assert.equal(m.BOUNDARIES.canPlaceOrders, false);
  assert.equal(m.BOUNDARIES.canModifyRisk, false);
  assert.equal(m.BOUNDARIES.canModifyStrategy, false);
});

test("monitoring: awaiting without snapshots, ES monitor-only", () => {
  const none = m.monitorInstruments([]);
  assert.equal(none.status, "NO_SNAPSHOTS_SUPPLIED");
  assert.equal(none.mnq.price, null);
  const r = m.monitorInstruments([
    { symbol: "MNQ", price: 27789, ...P },
    { symbol: "ES", price: 7345.5, ...P },
  ]);
  assert.equal(r.mnq.status, "DELAYED_LABELED");
  assert.match(r.mnq.label, /never real-time CME/);
  assert.equal(r.es.role, "MONITOR_TEACH_ONLY");
  const approved = m.monitorInstruments(
    [{ symbol: "ES", price: 1, ...P }], { esRiskApproved: true });
  assert.equal(approved.es.role, "PAPER_ELIGIBLE");
});

test("engines: missing named, disagreement withheld, guardian blocks", () => {
  assert.equal(m.threeEngines([]).status, "NO_FINDINGS_SUPPLIED");
  const all = ["SCOUT", "ANALYST", "GUARDIAN"].map((engine) => ({
    engine, evidenceId: "e1", conclusion: "WAIT", ...P }));
  assert.equal(m.threeEngines(all).consolidated, "PROPOSAL_FOR_FOUNDER");
  const clash = [...all.slice(0, 2),
    { engine: "GUARDIAN", evidenceId: "e1", conclusion: "REJECT", ...P }];
  const r = m.threeEngines(clash);
  assert.equal(r.disagreements.length, 1);
  assert.equal(r.consolidated, "WITHHELD_PENDING_INVESTIGATION");
});

test("agents: partial named, no trade permission", () => {
  const r = m.nineAgents([{ agent: "A8", ...P }, { agent: "A9", ...P }]);
  assert.equal(r.status, "PARTIAL_AGENTS");
  assert.equal(r.missing.length, 7);
  assert.equal(r.tradePermission, false);
});

test("characters: validated shared evidence only, one speaker", () => {
  assert.equal(m.characters({}).status, "NO_VALIDATED_EVIDENCE_SUPPLIED");
  const r = m.characters({ validationStatus: "VALIDATED", evidenceId: "e1", ...P });
  assert.equal(r.status, "SHARED_VALIDATED_EVIDENCE");
  assert.equal(r.oneSpeakerAtATime, true);
});

test("oversight counts traceable missions only", () => {
  const r = m.connectOversight([
    { id: "1", state: "PROPOSED", ...P },
    { id: "2", state: "VALIDATED", ...P },
    { id: "3", state: "REJECTED", ...P },
    { id: "4", state: "PROPOSED" },
  ]);
  assert.deepEqual([r.proposed, r.validated, r.rejected, r.untraceable],
    [1, 1, 1, 1]);
});

test("learning: verified paper + validated only, no self-modify", () => {
  const r = m.continuousLearning([
    { verified: true, paper: true, validatedBy: "A8",
      finding: "late entry", outcome: "missed", riskLimit: 999, ...P },
    { verified: false, paper: true, validatedBy: "A8", ...P },
    { verified: true, paper: false, validatedBy: "A8", ...P },
  ]);
  assert.equal(r.accepted, 1);
  assert.equal(r.rejectedUnverified, 2);
  assert.equal(r.knowledge[0].riskLimit, undefined);
  assert.equal(r.apply().ok, false);
});

test("section EN/ES honest defaults", () => {
  const en = m.phase17Section({});
  assert.match(en.title, /Phase XVII/);
  assert.equal(en.statuses.monitoring, "NO_SNAPSHOTS_SUPPLIED");
  const es = m.phase17Section({ lang: "es" });
  assert.match(es.title, /Fase XVII/);
  assert.match(es.feed, /nunca CME/);
});
