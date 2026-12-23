/**
 * Dual Avatar Mimic layer (founder directive Dec 23, 2026).
 * NOTE: dual_avatar_mimic.zip had not been received when this was
 * built, so this layers on the existing avatar foundation already in
 * the repo (FaceOverlay/MouthOverlay, characterVoice profiles,
 * facialIntelligence, livingIntelligence one-speaker arbiter) and
 * preserves portraits, placement, colors and personalities.
 *
 * What it adds:
 *  1. Honest lip-sync source classification. Browser TTS provides no
 *     phoneme timing, so AUDIO_TIMING is claimed ONLY when real
 *     timestamped phoneme/audio frames are supplied. Word-boundary
 *     events anchor an estimate (BOUNDARY_ANCHORED_ESTIMATE); with
 *     neither, the mouth follows an ESTIMATED_TEXT_TIMELINE. The UI
 *     label says which — never a false phoneme-sync claim.
 *  2. Mouth frame timing scaled to the actual speech rate, and
 *     viseme blending so shapes melt instead of snapping.
 *  3. Mimic state: the selected character comes alive (blink/gaze/
 *     brow/head via facialIntelligence), only the speaker's mouth
 *     moves, the other stays calm; interrupt returns both to rest.
 *  4. Role guidance EN/ES: Teacher = guided education + simulator
 *     navigation; Enforcer = explains dashboard/agents. Neither has
 *     trading authority (canPlaceOrders=false). Paper only.
 * CommonJS for node --test.
 */
const LIMITS = { paperOnly: true, canPlaceOrders: false,
  tradePermission: false, canModifyRisk: false, canModifyStrategy: false,
  contracts: 1, maxPlannedRiskPerTrade: 369, dailyMaxLoss: -600,
  portraitsPreserved: true, layoutPreserved: true, oneSpeakerAtATime: true };

const SYNC_SOURCES = ["AUDIO_TIMING", "BOUNDARY_ANCHORED_ESTIMATE",
  "ESTIMATED_TEXT_TIMELINE"];

const SYNC_LABEL = {
  en: {
    AUDIO_TIMING: "Lip-sync: measured audio/phoneme timing",
    BOUNDARY_ANCHORED_ESTIMATE: "Lip-sync: estimated, anchored to spoken words",
    ESTIMATED_TEXT_TIMELINE: "Lip-sync: estimated from text (browser gives no phoneme timing)",
  },
  es: {
    AUDIO_TIMING: "Sincronía labial: tiempo de audio/fonemas medido",
    BOUNDARY_ANCHORED_ESTIMATE: "Sincronía labial: estimada, anclada a las palabras habladas",
    ESTIMATED_TEXT_TIMELINE: "Sincronía labial: estimada desde el texto (el navegador no da tiempo de fonemas)",
  },
};

/** Classify honestly. phonemeTiming must be timestamped frames;
 * boundaryEventsSeen means utterance onboundary fired at least once. */
function classifySyncSource({ phonemeTiming, boundaryEventsSeen } = {}) {
  if (Array.isArray(phonemeTiming) && phonemeTiming.length
      && phonemeTiming.every((f) => f && f.viseme && Number.isFinite(f.atMs))) {
    return "AUDIO_TIMING";
  }
  if (boundaryEventsSeen) return "BOUNDARY_ANCHORED_ESTIMATE";
  return "ESTIMATED_TEXT_TIMELINE";
}

function syncLabel(source, lang) {
  const table = SYNC_LABEL[lang === "es" ? "es" : "en"];
  return table[source] || table.ESTIMATED_TEXT_TIMELINE;
}

/** Mouth frame interval scaled to the real TTS rate: the viseme
 * timeline was authored at ~85ms/frame for rate 1.0, so slower
 * speech (Enforcer 0.92, Teacher 0.93) stretches frames instead of
 * the mouth finishing before the voice. Clamped for sanity. */
function frameMsForRate(rate) {
  const r = Number(rate) > 0 ? Number(rate) : 1;
  return Math.round(Math.min(160, Math.max(55, 85 / r)));
}

/** Rough spoken duration estimate for planning/labels only. */
function estimatedDurationMs(text, rate, lang) {
  const words = String(text || "").trim().split(/\s+/).filter(Boolean).length;
  const wpm = (lang === "es" ? 145 : 155) * (Number(rate) > 0 ? Number(rate) : 1);
  return Math.round((words / wpm) * 60000);
}

/** Blend two visemes (open/width/round) so the mouth melts between
 * shapes; label follows the stronger frame. t in 0..1. */
function blendViseme(a, b, t) {
  const k = Math.max(0, Math.min(1, Number(t) || 0));
  const mix = (x, y) => Math.round(((Number(x) || 0) * (1 - k)
    + (Number(y) || 0) * k) * 1000) / 1000;
  return { label: k < 0.5 ? (a && a.label) : (b && b.label),
    open: mix(a && a.open, b && b.open),
    width: mix(a && a.width, b && b.width),
    round: mix(a && a.round, b && b.round) };
}

/** One smoothing step toward the target viseme (per emitted frame). */
function smoothViseme(prev, target, strength) {
  if (!prev) return target;
  return blendViseme(prev, target,
    strength == null ? 0.55 : Math.max(0, Math.min(1, strength)));
}

/**
 * Mimic state for the pair. Selected character is alive; only the
 * speaker's mouth moves; interrupt/stop returns the speaker to rest
 * immediately (barge-in). Reduced motion => static fallback, labeled.
 */
function mimicState({ selected, speaker, state, interrupted,
                      reducedMotion } = {}) {
  const alive = (c) => selected === c || speaker === c;
  const face = (c) => {
    if (reducedMotion) return "idle";
    if (interrupted) return alive(c) ? "listening" : "idle";
    if (speaker === c) return "speaking";
    if (selected === c) return state === "thinking" ? "thinking" : "listening";
    return "idle";
  };
  return {
    teacher: { character: "teacher", faceState: face("teacher"),
      mouthMoves: !interrupted && speaker === "teacher",
      alive: !reducedMotion && alive("teacher") },
    enforcer: { character: "enforcer", faceState: face("enforcer"),
      mouthMoves: !interrupted && speaker === "enforcer",
      alive: !reducedMotion && alive("enforcer") },
    oneSpeakerAtATime: true,
    staticFallback: Boolean(reducedMotion),
    ...LIMITS,
  };
}

const ROLE_GUIDANCE = {
  en: {
    teacher: "Teacher: guided education and simulator navigation — lessons, chart reading, practice. The student presses every trade.",
    enforcer: "Enforcer: explains the dashboard, agents and risk state. Explains and warns only — no trading authority.",
  },
  es: {
    teacher: "Maestro: educación guiada y navegación del simulador — lecciones, lectura del gráfico, práctica. El estudiante presiona cada operación.",
    enforcer: "Ejecutor: explica el panel, los agentes y el estado de riesgo. Solo explica y advierte — sin autoridad de operaciones.",
  },
};

module.exports = { LIMITS, SYNC_SOURCES, SYNC_LABEL, ROLE_GUIDANCE,
  classifySyncSource, syncLabel, frameMsForRate, estimatedDurationMs,
  blendViseme, smoothViseme, mimicState };
