import React from 'react';
const { CAPABILITIES, labSection } = require('./researchLab');
// Phase VII Research Lab panel: supplied evidence only; defaults honest
// NO_*_SUPPLIED. Isolated section for the Command Center; not wired into
// Dashboard.js in this PR. Paper only, no orders, no adoption.
export default function ResearchLabPanel({ discovery, backtestResult, regimes, challenger, council, feed, lang }) {
  const s = labSection({ discovery, backtestResult, regimes, challenger, council, feed, lang });
  const es = lang === 'es';
  return (
    <section aria-label="MNQ Strategy Research and Development Laboratory">
      <h3>{s.title}</h3>
      <p>{s.feed} · PAPER · $369 / -$600 · {s.note}</p>
      <p>{es ? 'Experimentos' : 'Experiments'}: {s.experiments}
        {' '}· {es ? 'hipótesis listas' : 'hypotheses ready'}: {s.hypothesesReady}
        {' '}· backtest: {s.backtestStatus}
        {' '}· {es ? 'regímenes medidos' : 'regimes measured'}: {s.regimesMeasured}</p>
      <p>Challenger: {s.challengerVerdict}</p>
      <p>{es ? 'Consejo de Investigación' : 'Research Council'}: {s.councilAction}</p>
      <ul>{CAPABILITIES.map(c => <li key={c.id}>{c.name} — {c.status}</li>)}</ul>
    </section>
  );
}
