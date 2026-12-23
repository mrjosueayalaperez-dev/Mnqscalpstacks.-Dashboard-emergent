import React from 'react';
const { CAPABILITIES, scenarioSection } = require('./scenarioEngine');
// Phase X Predictive Intelligence panel: supplied evidence only; defaults
// honest NO_*_SUPPLIED. Not wired into Dashboard.js in this PR. Forecasts
// are possibilities, never confirmed signals or order authority. Paper only.
export default function ScenarioEnginePanel({ scenarios, probabilities, scoreboard, feed, lang }) {
  const s = scenarioSection({ scenarios, probabilities, scoreboard, feed, lang });
  const es = lang === 'es';
  return (
    <section aria-label="Predictive Intelligence and Market Simulation">
      <h3>{s.title}</h3>
      <p>{s.feed} · PAPER · $369 / -$600 · {s.note}</p>
      <p>{es ? 'Escenarios' : 'Scenarios'}: {s.scenarioStatus}
        {' '}· {es ? 'probabilidad' : 'probability'}: {s.probabilityStatus}
        {' '}· {es ? 'marcador' : 'scoreboard'}: {s.scoreboardStatus}</p>
      <ul>{CAPABILITIES.map(c => <li key={c.id}>{c.name} — {c.status}</li>)}</ul>
    </section>
  );
}
