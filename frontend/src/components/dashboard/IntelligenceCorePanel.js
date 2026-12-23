import React from 'react';
const { HIERARCHY, CAPABILITIES, founderBriefing } = require('./intelligenceCore');
// Intelligence Core panel: supplied evidence only; defaults honest
// UNVERIFIABLE / zero counts. Not wired into Dashboard.js in this PR.
export default function IntelligenceCorePanel({ overnight, reasoning, evolution, feed, date, lang }) {
  const b = founderBriefing({ overnight: overnight || {}, reasoning, evolution, feed, date });
  const es = lang === 'es';
  return (
    <section aria-label="MNQ Intelligence Core">
      <h3>{es ? 'Núcleo de Inteligencia MNQ — Informe del fundador'
        : 'MNQ Intelligence Core — Founder Briefing'}</h3>
      <p>{es ? b.greetingEs : b.greetingEn}</p>
      <p>{b.feed} · PAPER · $369 / -$600 · {es ? 'sin órdenes, sin automodificación'
        : 'no orders, no self-modification'}</p>
      <p>{es ? 'Hallazgos validados' : 'Validated findings'}: {b.validatedFindings}
        {' '}· {es ? 'sin resolver' : 'unresolved'}: {b.unresolvedItems}
        {' '}· {es ? 'entradas perdidas' : 'missed entries'}: {b.missedEntries.length}</p>
      <ul>{CAPABILITIES.map(c => <li key={c.id}>{c.name} — {c.status}</li>)}</ul>
      <ul>{HIERARCHY.map(h => <li key={h.layer}>{h.layer} — {h.role}</li>)}</ul>
      <ul>{b.teacherLessons.map((l, i) => <li key={i}>{l.lesson} ({es ? 'solo simulado' : 'simulated only'})</li>)}</ul>
      <ul>{b.recommendations.map((r, i) => <li key={i}>{r.proposal} ({es ? 'requiere aprobación del fundador' : 'founder approval required'})</li>)}</ul>
    </section>
  );
}
