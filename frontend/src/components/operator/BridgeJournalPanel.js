import React, { useCallback, useEffect, useState } from "react";
import axios from "axios";
import { BookOpen } from "lucide-react";

// Bridge Journal panel — renders GET /api/paper-bridge/journal and
// nothing else. This is the durable paper-bridge journal (signal
// rejections, Analyst range proposals, executions, exits), NOT the
// operator order journal above it. Display-only: the panel fetches
// with GET, holds no controls, and can change no state — the endpoint
// itself is read-only (mode=ro SQLite) on the server side.
//
// Truth-in-labeling, same rules as the bridge status panel: the
// environment is PAPER, entries are shown newest-first exactly as the
// endpoint returns them, and if the endpoint has not returned data the
// panel shows an explicit unavailable state instead of figures.

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const KINDS = [
  "",
  "REJECTION",
  "ANALYST_RANGE_PROPOSAL",
  "EXECUTION",
  "EXIT",
  "HELD",
  "DUPLICATE",
];

const shortId = (id) => (id ? `${id.slice(0, 12)}…` : "—");

const fmtTime = (iso) => {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? "—"
    : d.toLocaleTimeString("en-US", { hour12: false });
};

// One-line summary from the entry payload, using only fields the
// payload itself carries — never invented. Falls back to a truncated
// raw preview so an unfamiliar entry kind still shows something true.
const summarize = (entry) => {
  if (entry == null) return "";
  if (typeof entry === "string") return entry.slice(0, 140);
  const detail = (entry.risk_decision || {}).detail || {};
  const parts = [];
  const reason =
    entry.reason ||
    (entry.risk_decision || {}).reason ||
    detail.reason ||
    entry.status ||
    "";
  if (reason) parts.push(String(reason));
  const qual = detail.qualification_status || detail.classification;
  if (qual && !String(reason).includes(qual)) parts.push(String(qual));
  const proposal = entry.proposal || entry;
  const hi = proposal.range_high;
  const lo = proposal.range_low;
  if (typeof hi === "number" && typeof lo === "number") {
    parts.push(`range ${lo} – ${hi}`);
  }
  if (parts.length) return parts.join(" · ").slice(0, 140);
  try {
    return JSON.stringify(entry).slice(0, 140);
  } catch {
    return "";
  }
};

const kindColor = (kind) => {
  if (kind === "EXECUTION") return "#34C759";
  if (kind === "EXIT") return "#FFCC00";
  if (kind === "ANALYST_RANGE_PROPOSAL") return "#FFCC00";
  if (kind === "REJECTION") return "#FF3B30";
  return "#9ca3af";
};

export default function BridgeJournalPanel() {
  const [journal, setJournal] = useState(null);
  const [kind, setKind] = useState("");

  const refresh = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/paper-bridge/journal`, {
        params: { limit: 50, ...(kind ? { kind } : {}) },
      });
      setJournal(res.data?.journal || null);
    } catch (e) {
      // Endpoint unreachable: drop any prior payload so stale entries
      // can never be mistaken for the current journal.
      setJournal(null);
      console.warn("[BridgeJournal] refresh failed:", e?.message || e);
    }
  }, [kind]);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 15000);
    return () => clearInterval(t);
  }, [refresh]);

  const entries = journal?.entries || [];

  return (
    <div
      className="bg-[#121212] border border-white/10 rounded-sm p-3"
      data-testid="bridge-journal-panel"
    >
      <h3 className="text-[0.6rem] font-black uppercase tracking-wider text-zinc-500 mb-2 flex items-center gap-1.5">
        <BookOpen className="w-3.5 h-3.5 text-[#FFCC00]" />
        Paper Bridge Journal — History
        <span className="px-1 py-0 text-[0.5rem] font-black tracking-wider rounded bg-[#FFCC00]/15 text-[#FFCC00]">
          PAPER
        </span>
        {typeof journal?.total === "number" && (
          <span className="text-zinc-600 normal-case tracking-normal">
            {journal.total} entries total
          </span>
        )}
        <select
          value={kind}
          onChange={(e) => setKind(e.target.value)}
          data-testid="bridge-journal-kind"
          className="ml-auto bg-white/[0.03] border border-white/10 rounded-sm text-[0.55rem] text-zinc-300 px-1 py-0.5"
        >
          {KINDS.map((k) => (
            <option key={k || "all"} value={k}>
              {k || "All kinds"}
            </option>
          ))}
        </select>
      </h3>

      {journal === null && (
        <div
          className="text-center py-3 text-[0.55rem] text-zinc-600 italic"
          data-testid="bridge-journal-unavailable"
        >
          Journal endpoint unavailable — no entries shown rather than
          stale ones.
        </div>
      )}
      {journal !== null && entries.length === 0 && (
        <div
          className="text-center py-3 text-[0.55rem] text-zinc-600 italic"
          data-testid="bridge-journal-empty"
        >
          No journal entries recorded yet.
        </div>
      )}
      <div className="space-y-1 max-h-64 overflow-y-auto">
        {entries.map((e, i) => (
          <div
            key={e.seq ?? i}
            className="bg-white/[0.02] rounded-sm px-2 py-1.5 text-[0.55rem]"
            data-testid={`bridge-journal-entry-${i}`}
          >
            <div className="flex items-center gap-2 min-w-0">
              <span className="text-zinc-600 font-mono shrink-0">
                {fmtTime(e.ts)}
              </span>
              <span
                className="font-black tracking-wider shrink-0"
                style={{ color: kindColor(e.kind) }}
              >
                {e.kind || "—"}
              </span>
              <span
                className="font-mono text-zinc-500 truncate"
                title={e.signal_id || undefined}
              >
                {shortId(e.signal_id)}
              </span>
              <span className="text-zinc-400 truncate">
                {summarize(e.entry)}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
