import React from "react";
import AnalystPanel from "./AnalystPanel";
import { getLocalAnalystProps } from "./localTestFixtures";

// AnalystLocalTestPage — LOCAL TEST HARNESS (Final Execution Directive
// §4). Renders the real AnalystPanel inside the real app bundle, in the
// same full-width grid slot the operator cockpit uses, fed by fixture
// props so the rendering states can be exercised in a browser without a
// backend Analyst endpoint:
//   /analyst-local-test?state=live|loading|error|stale
// This page is a test surface, not a product page.

export default function AnalystLocalTestPage() {
  const state =
    new URLSearchParams(window.location.search).get("state") || "live";
  const props = getLocalAnalystProps(state);
  return (
    <div className="min-h-screen bg-[#0a0a0a] p-3">
      <div className="grid grid-cols-12 gap-3">
        <div className="col-span-12">
          <AnalystPanel analysis={props.analysis} bridgeStatus={props.bridgeStatus} />
        </div>
      </div>
      <p className="text-zinc-600 text-[0.6rem] mt-2 font-mono">
        analyst-local-test state={state}
      </p>
    </div>
  );
}
