// MNQ Living Intelligence Upgrade — Enforcer + Teacher avatars.
// Preserves existing portraits, appearance, colors and personalities:
// this module layers expression, audio ownership, interruption, panel
// state and shared-evidence handoff ON TOP of the existing FaceOverlay /
// MouthOverlay / speakCharacter (AvatarMouth.js) and characterVoice
// profiles. It replaces no identity and redesigns no layout. Neither
// character can place trades or modify risk rules. Paper only.
const LIMITS = { paperOnly: true, canPlaceOrders: false,
  tradePermission: false, canModifyRisk: false, canModifyStrategy: false,
  maxPlannedRiskPerTrade: 369, dailyMaxLoss: -600, contracts: 1,
  portraitsPreserved: true, layoutPreserved: true,
  oneSpeakerAtATime: true, micPermissionOnlyOnActivation: true,
  staticFallbackRequired: true };
const CHARACTERS = {
  enforcer: { id: 'enforcer', name: 'THE ENFORCER', portrait: 'existing',
    voiceProfile: 'enforcer', // existing characterVoice profile, unchanged
    role: 'Operational intelligence: market evidence, Strategy B, paper execution records, risk protection, agent coordination',
    expressions: ['firm', 'alert', 'focused', 'concerned', 'confirming'] },
  teacher: { id: 'teacher', name: 'THE TEACHER', portrait: 'existing',
    voiceProfile: 'teacher', // existing characterVoice profile, unchanged
    role: 'Educational intelligence: chart explanations, interactive lessons, student questions, multilingual instruction',
    expressions: ['warm', 'encouraging', 'curious', 'explaining', 'celebrating'] },
};
const CONTEXT_EXPRESSION = {
  risk_warning: { enforcer: 'alert', teacher: 'concerned' },
  missed_entry: { enforcer: 'focused', teacher: 'curious' },
  validated_finding: { enforcer: 'confirming', teacher: 'encouraging' },
  lesson: { enforcer: 'focused', teacher: 'explaining' },
  greeting: { enforcer: 'firm', teacher: 'warm' },
  discrepancy: { enforcer: 'concerned', teacher: 'curious' },
};
const clamp = (n, lo, hi) => Math.max(lo, Math.min(hi, n));

// --- 1. Expressive, subtle, identity-preserving expression --------------
// Bounded amplitudes: no exaggerated movement. Reduced motion or an
// animation failure returns the static-avatar fallback, labeled as such.
function expressionForContext({ character, context, state, reducedMotion, animationFailed } = {}) {
  const c = CHARACTERS[character];
  if (!c) return { status: 'UNKNOWN_CHARACTER', character: character || null };
  if (animationFailed || reducedMotion) return { status: 'STATIC_FALLBACK',
    character, expression: 'rest', blink: 0, browLift: 0, gaze: { x: 0, y: 0 },
    headTiltDeg: 0, mouthIntensity: 0, animated: false,
    reason: animationFailed ? 'animation failed — static portrait shown'
      : 'prefers-reduced-motion — static portrait shown' };
  const expression = (CONTEXT_EXPRESSION[context] || {})[character]
    || (state === 'listening' ? 'attentive' : state === 'thinking' ? 'focused' : c.expressions[0]);
  const speaking = state === 'speaking';
  return { status: 'ANIMATED', character, expression, animated: true,
    blink: state === 'idle' ? 'natural' : 'attentive',
    browLift: clamp(expression === 'alert' ? 0.5 : expression === 'curious' ? 0.35 : 0.15, 0, 0.6),
    gaze: state === 'listening' || speaking ? { x: 0, y: 0 } : { x: 0.15, y: 0.05 },
    headTiltDeg: clamp(character === 'teacher' ? 1.5 : 0.8, 0, 2),
    mouthIntensity: speaking ? 0.7 : 0, exaggerated: false };
}

// --- 2. Audio ownership: exactly one speaker, barge-in interrupt --------
function createAudioArbiter() {
  let owner = null; const log = [];
  return {
    request(character) {
      if (!CHARACTERS[character]) return { granted: false, reason: 'UNKNOWN_CHARACTER', owner };
      const stopped = owner && owner !== character ? owner : null;
      if (stopped) log.push({ event: 'PREEMPTED', stopped, by: character });
      owner = character; log.push({ event: 'GRANTED', character });
      return { granted: true, owner, stopped,
        action: stopped ? 'STOP_OTHER_IMMEDIATELY_THEN_SPEAK' : 'SPEAK' };
    },
    // User begins speaking: playback + animation stop immediately.
    interruptByUser() {
      const stopped = owner; owner = null;
      log.push({ event: 'USER_INTERRUPT', stopped });
      return { stopped, action: stopped ? 'STOP_PLAYBACK_AND_ANIMATION_NOW' : 'NOTHING_PLAYING',
        listening: true };
    },
    stop(character) {
      if (owner !== character) return { stopped: null, owner };
      owner = null; log.push({ event: 'STOPPED', character });
      return { stopped: character, owner };
    },
    state() { return { owner, simultaneousAudioPossible: false, log: log.slice() }; },
  };
}

// --- 3. Lip-sync honesty --------------------------------------------------
// Actual audio/phoneme timing is used only when supplied with timestamps;
// otherwise the plan is labeled an estimated text timeline — never
// presented as measured audio sync.
function visemeSyncPlan({ text, audioTiming } = {}) {
  if (Array.isArray(audioTiming) && audioTiming.length
      && audioTiming.every(f => f && f.viseme && Number.isFinite(f.atMs))) {
    return { syncSource: 'AUDIO_TIMING', frames: audioTiming.slice(),
      label: 'Lip-sync from supplied audio/phoneme timing' };
  }
  const words = String(text || '').split(/\s+/).filter(Boolean);
  return { syncSource: 'ESTIMATED_TEXT_TIMELINE',
    frames: words.map((w, i) => ({ viseme: 'from-text', word: w, atMs: i * 320 })),
    label: 'Estimated viseme timeline from text — not measured audio sync' };
}

// --- 4. Floating conversation panel state --------------------------------
// Charts stay visible/usable; panel moves (clamped), minimizes, closes.
// Microphone permission is requested only when voice input is activated.
function panelReducer(state, action) {
  const s = Object.assign({ open: false, minimized: false, character: null,
    x: 24, y: 96, muted: false, micPermission: 'NOT_REQUESTED',
    chartsVisible: true, layout: 'desktop' }, state || {});
  const a = action || {};
  switch (a.type) {
    case 'OPEN': return Object.assign({}, s, { open: true, minimized: false,
      character: CHARACTERS[a.character] ? a.character : s.character,
      layout: a.layout === 'mobile' ? 'mobile' : 'desktop', chartsVisible: true });
    case 'CLOSE': return Object.assign({}, s, { open: false, minimized: false,
      stopSpeaking: true, micPermission: s.micPermission });
    case 'MINIMIZE': return Object.assign({}, s, { minimized: true, chartsVisible: true });
    case 'RESTORE': return Object.assign({}, s, { minimized: false, open: true });
    case 'MOVE': return Object.assign({}, s, {
      x: clamp(Number(a.x) || 0, 0, Math.max(0, (a.viewportW || 1280) - 320)),
      y: clamp(Number(a.y) || 0, 0, Math.max(0, (a.viewportH || 800) - 240)),
      chartsVisible: true });
    case 'ACTIVATE_MIC': return Object.assign({}, s, { micPermission: 'REQUEST_NOW' });
    case 'MIC_RESULT': return Object.assign({}, s,
      { micPermission: a.granted ? 'GRANTED' : 'DENIED_TEXT_FALLBACK' });
    case 'TOGGLE_MUTE': return Object.assign({}, s, { muted: !s.muted });
    case 'STOP_SPEAKING': return Object.assign({}, s, { stopSpeaking: true });
    default: return s;
  }
}
const PANEL_CONTROLS = ['microphone', 'text-input', 'mute', 'stop-speaking',
  'move', 'minimize', 'close'];

// --- 5. Shared conversation awareness ------------------------------------
// Findings move Enforcer <-> Teacher only with their original evidence
// and validation status attached. Unverified stays labeled unverified;
// nothing is upgraded in transit, nothing invented.
function evidenceLabel(f) {
  if (!f || !f.evidence) return 'MISSING_EVIDENCE';
  if (f.validationStatus === 'VALIDATED') return 'VERIFIED';
  if (f.validationStatus === 'ESTIMATE') return 'ESTIMATE';
  return 'UNVERIFIED';
}
function sharedHandoff({ from, to, findings } = {}) {
  if (!CHARACTERS[from] || !CHARACTERS[to] || from === to)
    return { status: 'INVALID_HANDOFF', findings: [] };
  const carried = (findings || []).map(f => ({
    summary: (f && f.summary) || null, evidence: (f && f.evidence) || null,
    source: (f && f.source) || null, timestamp: (f && f.timestamp) || null,
    validationStatus: (f && f.validationStatus) || 'UNVERIFIED',
    label: evidenceLabel(f) }));
  return { status: 'HANDOFF_READY', from, to, findings: carried,
    validated: carried.filter(f => f.label === 'VERIFIED').length,
    unresolved: carried.filter(f => f.label !== 'VERIFIED').length,
    oneSpeakerAtATime: true,
    note: 'Original evidence and validation status carried unchanged; ' +
      'retrieval through MNQ AI Connect, authorized evidence only.' };
}

// --- 6. Performance / reliability budget ---------------------------------
function performanceBudget({ deviceClass, reducedMotion, documentHidden, animationFailed } = {}) {
  if (animationFailed || reducedMotion) return { mode: 'STATIC_FALLBACK',
    fpsCap: 0, pauseWhenHidden: true, gpu: 'none' };
  return { mode: documentHidden ? 'PAUSED_HIDDEN' : 'ANIMATED',
    fpsCap: deviceClass === 'mobile' ? 24 : 30, pauseWhenHidden: true,
    gpu: 'compositor-transforms-only',
    note: 'Transform/opacity animation only; no layout thrash, battery-aware caps.' };
}

// --- 7. Acceptance demonstration checklist -------------------------------
// Evaluates supplied step results only; an unrun step is NOT_RUN, never
// passed. Zelator verdict is recorded, not manufactured here.
function acceptanceDemo({ steps, zelatorVerdict } = {}) {
  const required = ['enforcer-opens-eye-contact-speaks', 'user-interrupts-enforcer',
    'teacher-explains-same-verified-event', 'voices-expressions-mouth-match',
    'dashboard-remains-responsive'];
  const results = required.map(id => ({ id,
    result: steps && steps[id] === true ? 'PASS' : steps && steps[id] === false ? 'FAIL' : 'NOT_RUN' }));
  return { results,
    complete: results.every(r => r.result === 'PASS'),
    zelatorVerdict: zelatorVerdict || 'PENDING',
    deployReady: results.every(r => r.result === 'PASS') && zelatorVerdict === 'PASS' };
}

module.exports = { LIMITS, CHARACTERS, CONTEXT_EXPRESSION, PANEL_CONTROLS,
  expressionForContext, createAudioArbiter, visemeSyncPlan, panelReducer,
  evidenceLabel, sharedHandoff, performanceBudget, acceptanceDemo };
