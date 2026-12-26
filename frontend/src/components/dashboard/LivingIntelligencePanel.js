import React, { useReducer, useRef, useState } from 'react';
import { FaceOverlay, MouthOverlay, stopCharacterSpeech } from './AvatarMouth';
const { CHARACTERS, PANEL_CONTROLS, createAudioArbiter, panelReducer,
  expressionForContext, performanceBudget } = require('./livingIntelligence');
// Living Intelligence floating conversation panel. Existing portraits are
// passed in unchanged (portraitSrc); FaceOverlay/MouthOverlay animate over
// them. Charts stay visible behind the floating panel. One speaker at a
// time via the audio arbiter; user speech / Stop halts playback at once.
// Microphone permission is requested only on mic activation. Not wired
// into Dashboard.js in this PR; device acceptance owed. Paper only.
export default function LivingIntelligencePanel({ character, portraitSrc, lang, onAsk, reducedMotion }) {
  const [panel, dispatch] = useReducer(panelReducer,
    { open: true, character: character || 'enforcer', chartsVisible: true });
  const [text, setText] = useState('');
  const arbiter = useRef(createAudioArbiter());
  const es = lang === 'es';
  const c = CHARACTERS[panel.character] || CHARACTERS.enforcer;
  const budget = performanceBudget({ reducedMotion,
    deviceClass: typeof window !== 'undefined' && window.innerWidth < 720 ? 'mobile' : 'desktop' });
  const expr = expressionForContext({ character: c.id, state: 'idle', reducedMotion });
  if (!panel.open) return null;
  const stop = () => { arbiter.current.interruptByUser(); stopCharacterSpeech(); dispatch({ type: 'STOP_SPEAKING' }); };
  return (
    <section aria-label={c.name} data-testid="living-intelligence-panel"
      data-controls={PANEL_CONTROLS.join(',')} data-charts-visible={panel.chartsVisible}
      style={{ position: 'fixed', left: panel.x, top: panel.y, zIndex: 60, width: 320,
        maxWidth: '92vw', background: 'rgba(8,12,20,0.94)', borderRadius: 16, padding: 12 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <strong>{c.name}</strong>
        <span>
          <button type="button" aria-label={es ? 'Minimizar' : 'Minimize'}
            onClick={() => dispatch({ type: panel.minimized ? 'RESTORE' : 'MINIMIZE' })}>–</button>
          <button type="button" aria-label={es ? 'Cerrar' : 'Close'}
            onClick={() => { stop(); dispatch({ type: 'CLOSE' }); }}>×</button>
        </span>
      </div>
      {!panel.minimized && (
        <div>
          <div style={{ position: 'relative', width: 160, height: 160, margin: '8px auto' }}>
            {portraitSrc
              ? <img src={portraitSrc} alt={c.name} style={{ width: '100%', height: '100%', objectFit: 'cover', objectPosition: 'top', borderRadius: 12 }} />
              : <div aria-label={c.name} data-testid="living-portrait-unavailable"
                  style={{ width: '100%', height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#fbbf24', fontSize: 12, textAlign: 'center' }}>
                  {es ? 'Retrato no disponible' : 'Portrait unavailable'}
                </div>}
            {budget.mode === 'ANIMATED' && expr.animated && (
              <span>
                <FaceOverlay character={c.id} crop="center" state="idle" testId="living-face" />
                <MouthOverlay character={c.id} crop="center" state="idle" testId="living-mouth" />
              </span>)}
          </div>
          <p>{expr.status === 'STATIC_FALLBACK'
            ? (es ? 'Retrato estático (respaldo).' : 'Static portrait fallback.')
            : c.role}</p>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            <button type="button" disabled={!onAsk}
              onClick={() => dispatch({ type: 'ACTIVATE_MIC' })}>
              {es ? 'Micrófono' : 'Microphone'}</button>
            <button type="button" onClick={() => dispatch({ type: 'TOGGLE_MUTE' })}>
              {panel.muted ? (es ? 'Activar sonido' : 'Unmute') : (es ? 'Silenciar' : 'Mute')}</button>
            <button type="button" onClick={stop}>{es ? 'Detener voz' : 'Stop speaking'}</button>
          </div>
          <div style={{ display: 'flex', gap: 6, marginTop: 8 }}>
            <input value={text} onChange={e => setText(e.target.value)}
              aria-label={es ? 'Pregunta' : 'Question'}
              placeholder={es ? 'Pregunta…' : 'Ask…'} style={{ flex: 1 }} />
            <button type="button" disabled={!onAsk} onClick={() => {
              const grant = arbiter.current.request(c.id);
              if (grant.stopped) stopCharacterSpeech();
              if (onAsk) onAsk({ character: c.id, text, grant });
            }}>{es ? 'Enviar' : 'Send'}</button>
          </div>
          {!onAsk && (
            <p data-testid="living-ask-unavailable" style={{ color: '#fbbf24', fontSize: 12 }}>
              {es
                ? 'Conversación no conectada en este panel — usa el Teacher/Enforcer del dock. Nada se envía desde aquí.'
                : 'Conversation is not wired in this panel — use the dock Teacher/Enforcer. Nothing is sent from here.'}
            </p>)}
          <p>PAPER · $369 / -$600 · {es ? 'sin autoridad de órdenes' : 'no order authority'}</p>
        </div>)}
    </section>
  );
}
