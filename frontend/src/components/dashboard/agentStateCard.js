// Agent click card from ACTUAL state only (Dec 22, 2026). No fabricated
// confidence/expressions: facial state derives from real agent status.
export function facialStateFor(agent) {
  if (!agent) return 'unavailable';
  if (agent.speaking) return 'speaking';
  if (agent.thinking) return 'thinking';
  if (agent.listening) return 'listening';
  return 'idle';
}
export function agentStateCard(agent, lang = 'en') {
  if (!agent) return { available: false, note: lang === 'es' ? 'Sin evidencia disponible — no es validación.' : 'No evidence available — not validation.' };
  return {
    available: true, id: agent.id, identity: agent.identity || agent.id,
    responsibility: agent.responsibility || null,
    status: agent.status || 'UNKNOWN', facialState: facialStateFor(agent),
    latestAnalysis: agent.latest_analysis || null,
    evidence: agent.evidence || [], updatedAt: agent.updated_at || null,
    missing: agent.missing || [], warnings: agent.warnings || [],
    decision: agent.decision || null, // APPROVED/REJECTED/WITHHELD + why
    decisionWhy: agent.decision_why || null,
    nextVerification: agent.next_verification || null,
    tradePermission: false,
  };
}
