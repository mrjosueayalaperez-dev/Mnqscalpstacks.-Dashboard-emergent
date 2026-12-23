import React from 'react';
const { CAPABILITIES, operationsSection } = require('./missionOrchestrator');
// Phase IX Mission Control panel: supplied evidence only; defaults honest
// NO_*_SUPPLIED. Not wired into Dashboard.js in this PR. Autonomy is
// analysis/investigation only — no orders, no risk changes, paper only.
export default function MissionControlPanel({ missions, diagnostic, decisions, feed, lang }) {
  const s = operationsSection({ missions, diagnostic, decisions, feed, lang });
  const es = lang === 'es';
  return (
    <section aria-label="Autonomous Intelligence Operations Center">
      <h3>{s.title}</h3>
      <p>{s.feed} · PAPER · $369 / -$600 · {s.note}</p>
      <p>{es ? 'Misiones' : 'Missions'}: {s.missions}
        {' '}· {es ? 'diagnóstico' : 'diagnostic'}: {s.diagnosticStatus}
        {' '}· {es ? 'decisiones del fundador' : 'founder decisions'}: {s.decisionsAwaiting}</p>
      <ul>{CAPABILITIES.map(c => <li key={c.id}>{c.name} — {c.status}</li>)}</ul>
    </section>
  );
}
