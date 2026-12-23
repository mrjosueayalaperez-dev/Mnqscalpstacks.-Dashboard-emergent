# MNQ Living Intelligence Upgrade — 2026-12-23

Enforcer + Teacher expressive avatars, layered on the existing portraits,
FaceOverlay/MouthOverlay/speakCharacter and characterVoice profiles.
No identity replacement, no Command Center redesign. Paper only; neither
character can place trades or modify risk rules ($369 / -$600 unchanged).

## Built
- `livingIntelligence.js` — character registry (existing portrait + voice
  profile per character), context expressions (bounded/subtle, static
  fallback on animation failure or reduced motion), audio arbiter
  (exactly one speaker; preemption stops the other; user barge-in stops
  playback + animation immediately), viseme sync plan (AUDIO_TIMING only
  when phoneme timing is supplied, otherwise labeled
  ESTIMATED_TEXT_TIMELINE), floating panel reducer (move clamped,
  minimize/close, charts stay visible, mic permission only on
  activation, text fallback if denied), shared-evidence handoff
  (original evidence + validation status carried unchanged, unverified
  stays labeled), performance budget (fps caps, pause when hidden,
  compositor transforms only), acceptance-demo checklist.
- `LivingIntelligencePanel.js` — floating panel over the dashboard with
  existing portrait, face/mouth overlays, microphone / text / mute /
  stop-speaking / minimize / close controls, EN/ES labels.

## Honest gaps
- Panel not wired into Dashboard.js in this PR (avoids overwriting
  concurrent dashboard work); wiring + live ask/voice feed follow-up.
- True audio-driven lip-sync needs supplied phoneme timing from the
  speech engine; browser TTS boundary events remain the live anchor and
  the estimated timeline is labeled as estimated.
- Low-latency streaming speech / natural turn-taking beyond the existing
  browser TTS is not built; no paid voice service added.
- Acceptance demonstration (interrupt, Teacher explains same verified
  event, responsiveness) and Zelator independent verdict are owed —
  `acceptanceDemo` reports NOT_RUN until actually run on device.
- Screenshots / desktop + Android device acceptance owed.

Status: BUILT yes · TESTED unit · DEPLOYED no · VALIDATED no.
Knowledge Is the Legacy.
