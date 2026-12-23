import React from 'react';
const { ROADMAP, morningBriefing } = require('./phase6Intelligence');
// Phase VI panel: supplied evidence only; defaults honest UNVERIFIABLE.
export default function Phase6BriefingPanel({ overnight, agentReports, feed, date, lang }) {
  const b = morningBriefing({ overnight: overnight || {}, agentReports: agentReports || [], feed, date });
  const es = lang === 'es';
  return (
    <section aria-label="Phase VI morning briefing">
      <h3>{es ? 'Fase VI — Informe de la mañana' : 'Phase VI — Morning Briefing'}</h3>
      <p>{es ? b.greetingEs : b.greetingEn}</p>
      <p>{b.feed} · PAPER · $369 / -$600 · {es ? 'sin órdenes' : 'no orders'}</p>
      <p>{es ? 'Ejecuciones' : 'Executions'}: {b.overnight.executions} · {es ? 'Salidas' : 'Exits'}: {b.overnight.exits}
        {' '}· P&amp;L: ${b.overnight.realizedPnl} ({b.overnight.pnlSource})</p>
      <p>A8: {es ? 'perdidas' : 'missed'} {b.a8Review.counts.missedEntries} · {es ? 'tarde' : 'late'} {b.a8Review.counts.lateEntries}
        {' '}· {es ? 'objetivos inválidos' : 'invalid targets'} {b.a8Review.counts.invalidTargets}
        {' '}· {es ? 'no verificable' : 'unverifiable'} {b.a8Review.counts.unverifiable}</p>
      <p>Connect: {b.agentPerformance.connectVerification}
        {b.agentPerformance.flags.length ? ' · ' + b.agentPerformance.flags.join(', ') : ''}</p>
      <ul>{b.recommendations.map((r, i) => <li key={i}>{r.proposal} — {r.evidence} ({es ? 'requiere aprobación del fundador' : 'founder approval required'})</li>)}</ul>
      <ul>{ROADMAP.map(r => <li key={r.id}>{r.id} {r.name} — {r.owner} — {r.status}</li>)}</ul>
    </section>
  );
}
