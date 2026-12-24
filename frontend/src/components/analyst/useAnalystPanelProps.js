import { useEffect, useState } from "react";

// useAnalystPanelProps — supplies AnalystPanel's two props in the
// operator cockpit.
//
// bridgeStatus: the live GET /api/paper-bridge/status payload (the same
// endpoint PaperBridgePanel renders), refetched on the cockpit's behalf
// so the Analyst panel's risk-gate and paper-bridge sections show the
// real operator state.
//
// analysis: NO Analyst endpoint exists yet — the Analyst Intelligence
// service (backend/analyst_intelligence) is not wired into the running
// server, by design, until its endpoint is reviewed. Until then this
// hook returns null and AnalystPanel renders its designed
// "No analysis available" state for the intelligence section while its
// risk-gate / paper-bridge sections keep showing live data. Returning
// null is the honest state; fabricating an analysis object here would
// misrepresent a disconnected service as connected.

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

export default function useAnalystPanelProps(refreshMs = 15000) {
  const [bridgeStatus, setBridgeStatus] = useState(null);

  useEffect(() => {
    let live = true;
    let inFlight = false; // never stack polls on a saturated backend
    const load = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const res = await fetch(`${API}/paper-bridge/status`);
        if (!res.ok) throw new Error(`status ${res.status}`);
        const data = await res.json();
        if (live) setBridgeStatus(data);
      } catch {
        if (live) setBridgeStatus(null);
      } finally {
        inFlight = false;
      }
    };
    load();
    const id = setInterval(load, refreshMs);
    return () => {
      live = false;
      clearInterval(id);
    };
  }, [refreshMs]);

  return { analysis: null, bridgeStatus };
}
