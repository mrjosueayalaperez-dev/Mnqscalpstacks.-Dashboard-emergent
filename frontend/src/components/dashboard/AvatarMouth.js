import React, { useEffect, useState } from "react";
import { expressionFor, faceAnchors } from "./facialIntelligence";
import {
  voiceProfile,
  adjustedRate,
  pickVoice,
  chunkForSpeech,
  visemeAtChar,
  visemeTimeline,
  REST_VISEME,
  VISEMES,
} from "./characterVoice";
import {
  classifySyncSource,
  frameMsForRate,
  smoothViseme,
  syncLabel,
} from "./dualAvatarMimic";

/**
 * Realistic no-cost lip-sync + audible TTS for TEACHER and THE
 * ENFORCER (founder Dec 20, 2026: "mouths move", "I got no voice").
 *
 * Speech: browser speechSynthesis only — no paid service, no key.
 *  - unlockSpeech() must run inside a user gesture (tap/Enter) so
 *    autoplay policies cannot silently swallow the first answer.
 *  - Stuck/paused synthesis is cancelled + resumed before speaking;
 *    long answers are chunked (Chrome stalls on long utterances).
 *  - Male EN/ES voice is selected when the device offers one,
 *    volume is pinned to 1, voices are awaited via voiceschanged.
 *  - A watchdog retries once if onstart never fires, then reports
 *    a VISIBLE error through onError instead of failing silently.
 *
 * Lip-sync: utterance onboundary anchors the mouth to the exact
 * word being spoken; when a browser sends no boundary events, a
 * timed viseme timeline derived from the text drives the mouth.
 * Idle / listening / thinking / speaking mouths are distinct.
 */

let activeToken = 0;

export function unlockSpeech() {
  try {
    const synth = window.speechSynthesis;
    if (!synth) return false;
    synth.resume();
    synth.getVoices();
    return true;
  } catch (e) {
    return false;
  }
}

export function stopCharacterSpeech() {
  activeToken += 1;
  try {
    window.speechSynthesis?.cancel();
  } catch (e) {
    /* noop */
  }
}

function awaitVoices(synth, timeoutMs) {
  return new Promise((resolve) => {
    const have = synth.getVoices() || [];
    if (have.length) return resolve(have);
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      try {
        synth.removeEventListener?.("voiceschanged", finish);
      } catch (e) {
        /* noop */
      }
      resolve(synth.getVoices() || []);
    };
    try {
      synth.addEventListener?.("voiceschanged", finish);
    } catch (e) {
      /* noop */
    }
    window.setTimeout(finish, timeoutMs || 700);
  });
}

/**
 * Speak `text` as `character` ("teacher" | "enforcer").
 * Callbacks: onViseme(viseme), onError(kind), onEnd().
 * kind: "unsupported" | "blocked" | utterance error string.
 */
export function speakCharacter({
  character,
  lang,
  text,
  rateFactor,
  onViseme,
  onError,
  onEnd,
  onSyncSource,
  onStart,
}) {
  const token = ++activeToken;
  // Honest lip-sync source (Dec 23, 2026): browser TTS supplies no
  // phoneme timing, so this starts ESTIMATED_TEXT_TIMELINE and only
  // upgrades to BOUNDARY_ANCHORED_ESTIMATE if word-boundary events
  // actually fire. AUDIO_TIMING is never claimed from TTS.
  let syncSource = classifySyncSource({});
  const reportSync = () => {
    if (token === activeToken && onSyncSource) onSyncSource(syncSource);
  };
  reportSync();
  let lastViseme = null;
  const emit = (v, instant) => {
    if (token !== activeToken || !onViseme) return;
    lastViseme = instant ? v : smoothViseme(lastViseme, v);
    onViseme(lastViseme);
  };
  const finish = () => {
    emit(REST_VISEME, true);
    if (token === activeToken && onEnd) onEnd();
  };
  let synth = null;
  try {
    synth = window.speechSynthesis;
  } catch (e) {
    synth = null;
  }
  const chunks = chunkForSpeech(text, 180);
  if (!synth || typeof SpeechSynthesisUtterance === "undefined") {
    if (onError) onError("unsupported");
    finish();
    return;
  }
  if (!chunks.length) {
    finish();
    return;
  }
  // Clear a stuck queue / paused engine before speaking.
  try {
    if (synth.speaking || synth.pending || synth.paused) synth.cancel();
    synth.resume();
  } catch (e) {
    /* noop */
  }
  const profile = voiceProfile(character);
  const rate = adjustedRate(profile.rate, rateFactor || 1);

  awaitVoices(synth, 250).then((voices) => {
    if (token !== activeToken) return;
    const voice = pickVoice(voices, lang, character);
    let index = 0;
    let retried = false;

    const speakChunk = () => {
      if (token !== activeToken) return;
      if (index >= chunks.length) {
        finish();
        return;
      }
      const chunk = chunks[index];
      const utter = new SpeechSynthesisUtterance(chunk);
      utter.lang = profile.synthesisLang[lang] || "en-US";
      utter.pitch = profile.pitch;
      utter.rate = rate;
      utter.volume = 1;
      if (voice) utter.voice = voice;

      const frames = visemeTimeline(chunk);
      let frame = 0;
      let timer = null;
      let resumeTimer = null;
      let started = false;
      const markStarted = () => {
        if (started) return;
        started = true;
        // Speaking UI may only claim "Speaking..." from here:
        // audio actually started (founder Dec 24: Enforcer panel
        // said Speaking with no voice).
        if (token === activeToken && onStart) onStart();
        startMouth();
      };
      const stopTimers = () => {
        if (timer) window.clearInterval(timer);
        if (resumeTimer) window.clearInterval(resumeTimer);
        timer = null;
        resumeTimer = null;
      };
      const startMouth = () => {
        if (timer) return;
        timer = window.setInterval(() => {
          if (token !== activeToken) return stopTimers();
          emit(frames[Math.min(frame, frames.length - 1)] || REST_VISEME);
          frame += 1;
        }, frameMsForRate(rate)); // scaled to actual speech rate
        // Chrome can pause long speech; nudge it back to life.
        resumeTimer = window.setInterval(() => {
          try {
            if (synth.paused) synth.resume();
          } catch (e) {
            /* noop */
          }
        }, 4000);
      };

      utter.onstart = () => { markStarted(); };
      utter.onboundary = (event) => {
        // Word-anchored estimate: mouth shape of the word being
        // spoken, timeline re-anchored to it. Still not phoneme
        // timing — the sync label says so (Dec 23, 2026).
        if (syncSource === "ESTIMATED_TEXT_TIMELINE") {
          syncSource = classifySyncSource({ boundaryEventsSeen: true });
          reportSync();
        }
        markStarted();
        emit(visemeAtChar(chunk, event.charIndex || 0));
        const ratio = chunk.length
          ? (event.charIndex || 0) / chunk.length
          : 0;
        frame = Math.max(frame, Math.floor(ratio * frames.length));
      };
      utter.onend = () => {
        if (token !== activeToken) return;
        stopTimers();
        index += 1;
        speakChunk();
      };
      utter.onerror = (event) => {
        if (token !== activeToken) return;
        stopTimers();
        const kind = (event && event.error) || "error";
        if (kind === "interrupted" || kind === "canceled") {
          if (token === activeToken) finish();
          return;
        }
        if (onError) onError(kind);
        finish();
      };

      try {
        synth.resume();
        synth.speak(utter);
      } catch (e) {
        if (onError) onError("blocked");
        finish();
        return;
      }
      // Watchdog: if speech never starts (autoplay block / stuck
      // engine), retry once after cancel+resume, then say so.
      window.setTimeout(() => {
        if (token !== activeToken || started) return;
        if (synth.speaking) { markStarted(); return; }
        if (!retried) {
          retried = true;
          stopTimers();
          try {
            synth.cancel();
            synth.resume();
          } catch (e) {
            /* noop */
          }
          speakChunk();
          window.setTimeout(() => {
            if (token !== activeToken || started) return;
            if (synth.speaking) { markStarted(); return; }
            stopTimers();
            if (onError) onError("blocked");
            finish();
          }, 3000);
        } else {
          stopTimers();
          if (onError) onError("blocked");
          finish();
        }
      }, 3000);
    };
    speakChunk();
  });
}

/**
 * Mouth overlay pinned over the avatar portrait. `state` is
 * idle | listening | thinking | speaking | confirm; `viseme`
 * drives the speaking shape frame by frame.
 */
export function MouthOverlay({ state, viseme, testId, small, syncSource, lang, character, crop }) {
  const anchors = faceAnchors(character || "enforcer", crop);
  if (!anchors) return null; // no measured anchors: hide, never draw a wrong face
  const v =
    state === "speaking"
      ? viseme || REST_VISEME
      : state === "listening"
        ? VISEMES.listen
        : state === "thinking" || state === "confirm"
          ? VISEMES.think
          : REST_VISEME;
  // Width/height as % of the square wrapper so dock (44px) and
  // immersive (160-224px) share the measured mouth anchor. The old
  // fixed bottom:11px put the mouth on the chest at large sizes.
  const widthPct = Math.max(5, anchors.mouthW * (0.55 + v.width * 0.75) * (1 - v.round * 0.3));
  const heightPct = Math.max(1.6, 1.8 + v.open * 6.2); // visible jaw movement on Android
  return (
    <span
      aria-hidden="true"
      data-testid={testId}
      data-mouth-state={state}
      data-viseme={v.label}
      data-sync-source={syncSource || "ESTIMATED_TEXT_TIMELINE"}
      title={syncLabel(syncSource || "ESTIMATED_TEXT_TIMELINE", lang)}
      className="avatar-alive-mouth pointer-events-none absolute overflow-hidden rounded-full"
      style={{
        left: `${anchors.mouthX}%`,
        top: `${anchors.mouthY}%`,
        width: `${widthPct}%`,
        height: `${heightPct}%`,
        transform: `translate(-50%, -50%) translateY(${(v.open * 0.8).toFixed(2)}%) scaleY(${(0.78 + v.open * 0.5).toFixed(3)})`,
        background:
          "radial-gradient(ellipse at 50% 35%, #7a2e2e 0%, #4a1414 55%, #1a0505 100%)",
        boxShadow:
          "inset 0 1px 1px rgba(255,255,255,0.55), 0 0 0 1px rgba(0,0,0,0.35)",
        transition: "width 70ms ease-out, height 70ms ease-out, transform 70ms ease-out",
      }}
    >
      <span
        className="absolute left-[12%] right-[12%] top-0 rounded-b-full bg-white/85"
        style={{ height: "32%" }}
      />
    </span>
  );
}

/**
 * V4 face overlay: blink lids, gaze pupils, brows, head cue over
 * the portrait. Sits beside MouthOverlay inside the same
 * relative avatar wrapper; pointer-events none; reduced-motion
 * respected. Positions are percentages so dock + immersive
 * sizes share one component.
 */
export function FaceOverlay({ state, character, viseme, testId, crop }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 50); // 20fps face tick: blink/sway visible
    return () => window.clearInterval(id);
  }, []);
  const reduced = typeof window !== "undefined" && window.matchMedia
    && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const anchors = faceAnchors(character, crop);
  if (!anchors) return null; // unmeasured portrait: hide, never a wrong face
  const ex = expressionFor({ state, character, viseme, nowMs: now, reducedMotion: reduced });
  const lid = Math.round(ex.blink * 100);
  // Blink lid only, tinted like skin shadow and clipped to the
  // measured eye line. No drawn pupils/eye-whites: the portrait's
  // own eyes stay visible (Dec 24 dots sat on the cheeks).
  const eye = (cx) => (
    <span key={cx} aria-hidden="true" className="absolute overflow-hidden rounded-full"
      style={{ left: `${cx}%`, top: `${anchors.eyeY}%`, width: "9%", height: "4.5%",
               transform: "translate(-50%, -50%)" }}>
      <span className="absolute inset-x-0 top-0 bg-black/55"
        style={{ height: `${lid}%`, transition: "height 40ms linear" }} />
    </span>
  );
  const brow = (left, flip) => (
    <span key={left} aria-hidden="true" className="absolute rounded-full bg-black/45"
      style={{ left: `${left}%`, top: `${anchors.browY - ex.brow.lift * 1.1}%`,
               width: `${anchors.browW}%`, height: "2.1%",
               transform: `rotate(${(flip ? -1 : 1) * ex.brow.angle * 0.6}deg)`,
               transition: "top 160ms, transform 160ms" }} />
  );
  return (
    <span aria-hidden="true" data-testid={testId || "face-overlay-v4"}
      data-face-state={ex.state} data-character={ex.character}
      className="pointer-events-none absolute inset-0"
      style={{ transform: reduced ? "none" : `rotate(${(ex.head.tilt * 0.7).toFixed(2)}deg) translate(${(ex.head.turn * 0.9).toFixed(2)}px, ${(ex.head.nod * 0.9).toFixed(2)}px) scale(1.012)`,
               transition: "transform 60ms linear" }}>
      {brow(anchors.browLX, false)}{brow(anchors.browRX, true)}
      {eye(anchors.eyeLX)}{eye(anchors.eyeRX)}
    </span>
  );
}

export default MouthOverlay;
