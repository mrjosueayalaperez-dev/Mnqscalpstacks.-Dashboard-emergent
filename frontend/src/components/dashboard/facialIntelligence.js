/**
 * Facial intelligence V4 (founder Dec 22, 2026): pure expression
 * logic layered over the existing portrait + MouthOverlay.
 * Blink/gaze/brow/head cues per state and character. Teacher is
 * warmer (brows up, gaze toward student); Enforcer is firmer
 * (brows level/down in watch, gaze steady). No paid service, no
 * camera, no facial recognition — deterministic animation only.
 * CommonJS for node --test.
 */
const STATES = ["idle", "listening", "thinking", "speaking", "confirm"];

function normalizeState(state) {
  return STATES.includes(state) ? state : "idle";
}

/** Deterministic blink: closed for ~140ms every 2.4–4.8s.
 * `nowMs` + `seed` (per character) so the pair never blink in
 * lockstep. Reduced-motion callers pass reduced=true. */
function blinkAt(nowMs, seed, reduced) {
  if (reduced) return 0;
  const t = Math.max(0, Number(nowMs) || 0) + (Number(seed) || 0) * 977;
  const cycle = 2600 + ((Number(seed) || 0) % 3) * 500; // 2.6–3.6s
  const phase = t % cycle;
  // 220ms window: visible on Android at a 50ms render tick
  // (founder Dec 24: face looked frozen — 140ms blink was missed).
  if (phase < 110) return phase / 110; // closing
  if (phase < 220) return 1 - (phase - 110) / 110; // opening
  return 0;
}

/** Gaze direction -1..1. Listening locks on the speaker,
 * thinking looks up-aside, speaking holds eye contact with
 * small natural drift, idle wanders slowly. */
function gazeFor(state, nowMs, seed) {
  const s = normalizeState(state);
  const t = (Number(nowMs) || 0) / 1000 + (Number(seed) || 0);
  if (s === "listening") return { x: 0.08 * Math.sin(t * 0.9), y: 0.05 };
  if (s === "thinking" || s === "confirm") return { x: 0.45, y: -0.4 };
  if (s === "speaking") return { x: 0.18 * Math.sin(t * 0.7), y: 0.1 * Math.sin(t * 0.5 + 1) };
  return { x: 0.35 * Math.sin(t * 0.23), y: 0.15 * Math.sin(t * 0.31 + 2) };
}

/** Brow pose: lift -1..1 (up positive), angle deg (inner-down
 * positive = firmer). Character identity preserved. */
function browFor(state, character) {
  const s = normalizeState(state);
  const enforcer = character === "enforcer";
  if (s === "listening") return { lift: enforcer ? 0.25 : 0.55, angle: enforcer ? 4 : -3 };
  if (s === "thinking" || s === "confirm") return { lift: enforcer ? -0.35 : -0.1, angle: enforcer ? 10 : 5 };
  if (s === "speaking") return { lift: enforcer ? 0.1 : 0.4, angle: enforcer ? 6 : -2 };
  return { lift: enforcer ? 0 : 0.2, angle: enforcer ? 5 : 0 };
}

/** Head cue layered on avatar-alive sway: tilt/turn deg. */
function headFor(state, character, visemeOpen, nowMs) {
  const s = normalizeState(state);
  const open = Math.max(0, Math.min(1, Number(visemeOpen) || 0));
  const firm = character === "enforcer" ? 0.75 : 1;
  const t = (Number(nowMs) || 0) / 1000;
  // Continuous natural sway (founder Dec 24: face must visibly
  // move, not frozen) — gentle, never cartoonish.
  const sway = Math.sin(t * 0.9) * 1.6 * firm;
  const bob = Math.sin(t * 1.7) * 0.7 * firm;
  if (s === "listening") return { tilt: 3 * firm + sway, turn: Math.sin(t * 0.6) * 1.2, nod: bob };
  if (s === "thinking" || s === "confirm") return { tilt: -4 * firm + sway * 0.6, turn: 5 * firm, nod: bob * 0.5 };
  if (s === "speaking") return { tilt: 1.5 * firm + sway, turn: Math.sin(t * 1.3) * 1.4 * firm, nod: open * 3 * firm + bob };
  return { tilt: sway, turn: Math.sin(t * 0.5) * 1.1 * firm, nod: bob * 0.6 };
}

function expressionFor({ state, character, viseme, nowMs, reducedMotion }) {
  const seed = character === "teacher" ? 3 : 7;
  return {
    state: normalizeState(state),
    character: character === "teacher" ? "teacher" : "enforcer",
    blink: blinkAt(nowMs, seed, reducedMotion),
    gaze: gazeFor(state, nowMs, seed),
    brow: (() => { const b = browFor(state, character);
      if (reducedMotion) return b;
      const t = (Number(nowMs) || 0) / 1000;
      const pulse = normalizeState(state) === "speaking" ? Math.sin(t * 3.1) * 0.22
        : normalizeState(state) === "listening" ? Math.sin(t * 1.8) * 0.18 : Math.sin(t * 0.8) * 0.08;
      return { lift: b.lift + pulse, angle: b.angle + pulse * 4 }; })(),
    head: headFor(state, character, viseme && viseme.open, reducedMotion ? 0 : nowMs),
  };
}

/**
 * Portrait face anchors (founder device test Dec 24, 2026).
 * Percentages of the square avatar wrapper, measured per portrait
 * + crop. The old shared guess (eyes 27%/62% x, 34% y; brows 27% y;
 * mouth pinned to the wrapper bottom) put black pupil dots on the
 * Enforcer's cheeks, brow bars across his forehead and the mouth
 * on his chest. Teacher source is 768x1152: object-top square crop
 * shows y 0-768, center crop shows y 192-960, so anchors differ.
 * Enforcer source is square 384x384: crop does not move anchors.
 * If a future portrait has no measured anchors, callers must hide
 * the overlay rather than draw a wrong face (see AvatarMouth).
 */
const FACE_ANCHORS = {
  enforcer: {
    top:    { eyeY: 37.5, eyeLX: 41, eyeRX: 57, browY: 32, browLX: 35, browRX: 56, browW: 12,
              mouthX: 49.5, mouthY: 55, mouthW: 11 },
    center: { eyeY: 37.5, eyeLX: 41, eyeRX: 57, browY: 32, browLX: 35, browRX: 56, browW: 12,
              mouthX: 49.5, mouthY: 55, mouthW: 11 },
  },
  teacher: {
    top:    { eyeY: 43.8, eyeLX: 33, eyeRX: 56, browY: 39.6, browLX: 28, browRX: 49, browW: 12,
              mouthX: 46.5, mouthY: 61.1, mouthW: 15 },
    center: { eyeY: 18.8, eyeLX: 33, eyeRX: 56, browY: 14.6, browLX: 28, browRX: 49, browW: 12,
              mouthX: 46.5, mouthY: 36.1, mouthW: 15 },
  },
};

function faceAnchors(character, crop) {
  const byCrop = FACE_ANCHORS[character];
  if (!byCrop) return null;
  return byCrop[crop === "center" ? "center" : "top"] || null;
}

module.exports = { STATES, normalizeState, blinkAt, gazeFor, browFor, headFor, expressionFor, FACE_ANCHORS, faceAnchors };
