const { test } = require('node:test');
const assert = require('node:assert');
const li = require('../src/components/dashboard/livingIntelligence');

test('limits paper, no orders/risk changes, identities preserved', () => {
  assert.strictEqual(li.LIMITS.canPlaceOrders, false);
  assert.strictEqual(li.LIMITS.canModifyRisk, false);
  assert.strictEqual(li.LIMITS.portraitsPreserved, true);
  assert.strictEqual(li.CHARACTERS.enforcer.portrait, 'existing');
  assert.strictEqual(li.CHARACTERS.teacher.voiceProfile, 'teacher');
  assert.notStrictEqual(li.CHARACTERS.enforcer.voiceProfile, li.CHARACTERS.teacher.voiceProfile);
});
test('expression subtle, context-aware, static fallback labeled', () => {
  const e = li.expressionForContext({ character: 'enforcer', context: 'risk_warning', state: 'speaking' });
  assert.strictEqual(e.expression, 'alert'); assert.strictEqual(e.exaggerated, false);
  assert.ok(e.headTiltDeg <= 2 && e.browLift <= 0.6);
  const s = li.expressionForContext({ character: 'teacher', animationFailed: true });
  assert.strictEqual(s.status, 'STATIC_FALLBACK'); assert.strictEqual(s.animated, false);
  assert.strictEqual(li.expressionForContext({ character: 'teacher', reducedMotion: true }).status, 'STATIC_FALLBACK');
});
test('audio arbiter: one speaker, preempt and user interrupt', () => {
  const a = li.createAudioArbiter();
  assert.strictEqual(a.request('enforcer').granted, true);
  const g = a.request('teacher');
  assert.strictEqual(g.stopped, 'enforcer'); assert.strictEqual(g.owner, 'teacher');
  assert.strictEqual(a.state().simultaneousAudioPossible, false);
  const i = a.interruptByUser();
  assert.strictEqual(i.stopped, 'teacher');
  assert.strictEqual(i.action, 'STOP_PLAYBACK_AND_ANIMATION_NOW');
  assert.strictEqual(a.state().owner, null);
});
test('viseme sync honest: audio timing only when supplied', () => {
  assert.strictEqual(li.visemeSyncPlan({ text: 'wait for engulfing' }).syncSource, 'ESTIMATED_TEXT_TIMELINE');
  const p = li.visemeSyncPlan({ text: 'wait', audioTiming: [{ viseme: 'W', atMs: 0 }] });
  assert.strictEqual(p.syncSource, 'AUDIO_TIMING');
});
test('panel: charts visible, move clamped, mic only on activation', () => {
  let s = li.panelReducer(null, { type: 'OPEN', character: 'teacher', layout: 'mobile' });
  assert.strictEqual(s.chartsVisible, true); assert.strictEqual(s.micPermission, 'NOT_REQUESTED');
  s = li.panelReducer(s, { type: 'MOVE', x: 99999, y: -5, viewportW: 1280, viewportH: 800 });
  assert.ok(s.x <= 960 && s.y === 0);
  s = li.panelReducer(s, { type: 'ACTIVATE_MIC' });
  assert.strictEqual(s.micPermission, 'REQUEST_NOW');
  s = li.panelReducer(s, { type: 'MIC_RESULT', granted: false });
  assert.strictEqual(s.micPermission, 'DENIED_TEXT_FALLBACK');
  assert.deepStrictEqual(li.PANEL_CONTROLS,
    ['microphone', 'text-input', 'mute', 'stop-speaking', 'move', 'minimize', 'close']);
});
test('shared handoff carries evidence + validation unchanged', () => {
  const h = li.sharedHandoff({ from: 'enforcer', to: 'teacher', findings: [
    { summary: 'missed entry', evidence: 'journal seq 1', source: 'journal', timestamp: 't', validationStatus: 'VALIDATED' },
    { summary: 'guess', validationStatus: 'VALIDATED' }] });
  assert.strictEqual(h.validated, 1); assert.strictEqual(h.unresolved, 1);
  assert.strictEqual(h.findings[1].label, 'MISSING_EVIDENCE');
  assert.strictEqual(li.sharedHandoff({ from: 'teacher', to: 'teacher', findings: [] }).status, 'INVALID_HANDOFF');
});
test('performance budget caps fps, pauses hidden, static fallback', () => {
  assert.strictEqual(li.performanceBudget({ deviceClass: 'mobile' }).fpsCap, 24);
  assert.strictEqual(li.performanceBudget({ documentHidden: true }).mode, 'PAUSED_HIDDEN');
  assert.strictEqual(li.performanceBudget({ animationFailed: true }).mode, 'STATIC_FALLBACK');
});
test('acceptance demo: unrun is NOT_RUN, deploy needs Zelator PASS', () => {
  const d = li.acceptanceDemo({ steps: { 'enforcer-opens-eye-contact-speaks': true } });
  assert.strictEqual(d.complete, false); assert.strictEqual(d.deployReady, false);
  assert.strictEqual(d.results[1].result, 'NOT_RUN');
  const all = {}; d.results.forEach(r => { all[r.id] = true; });
  assert.strictEqual(li.acceptanceDemo({ steps: all }).deployReady, false);
  assert.strictEqual(li.acceptanceDemo({ steps: all, zelatorVerdict: 'PASS' }).deployReady, true);
});
