// LOCAL TEST FIXTURES for AnalystPanel rendering tests (Final Execution
// Directive §4). NOT production data and never fetched by production
// code paths — the only importer is AnalystLocalTestPage.
//
// analysis-live.json: REAL output of backend/analyst_intelligence
// core.analyze() run on the Fix Loop #1 range-oscillation fixture
// (recommendation PROPOSE_FOR_REVIEW, range ACTIVE 110.25 / 99.75).
// analysis-stale.json: the same object with its timestamp moved to
// 2026-12-01 so the stale-data rendering can be inspected.
// bridge-status.json: a REAL captured GET /api/paper-bridge/status
// payload (Dec 2, 2026, ~04:31 ET; executions trimmed to the first 3).

import analysisLive from "./testdata/analysis-live.json";
import analysisStale from "./testdata/analysis-stale.json";
import bridgeStatusCaptured from "./testdata/bridge-status.json";

export function getLocalAnalystProps(state) {
  switch (state) {
    case "loading":
      // Nothing has arrived yet: panel must show its unavailable state
      // for intelligence while bridge sections render empty.
      return { analysis: null, bridgeStatus: null };
    case "error":
      // Malformed analysis object + missing bridge status: the panel
      // must degrade to placeholders, never crash.
      return { analysis: { unexpected: "shape" }, bridgeStatus: null };
    case "stale":
      return { analysis: analysisStale, bridgeStatus: bridgeStatusCaptured };
    case "live":
    default:
      return { analysis: analysisLive, bridgeStatus: bridgeStatusCaptured };
  }
}
