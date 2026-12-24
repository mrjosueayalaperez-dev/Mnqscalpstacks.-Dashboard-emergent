/**
 * Shared character voice profiles + conversational voice-loop logic
 * (founder Dec 19, 2026): TEACHER (navy/gold, warmer) and THE
 * ENFORCER (emerald, deeper/firmer) are two distinct characters
 * integrated side by side in one dock.
 *
 * Capabilities, both characters, EN/ES parity:
 *  - SpeechRecognition en-US / es-MX in, speechSynthesis out.
 *  - Conversational loop: listen -> think -> speak -> listen again
 *    (hands-free toggle, clear mic state, typed fallback).
 *  - Barge-in: tapping the mic (or saying stop) interrupts speech.
 *  - Meta voice commands: repeat / slower / faster / stop.
 *  - Wake greeting on open, suggested follow-up chips (spoken when
 *    auto-speak/hands-free is on).
 * Pure logic, CommonJS for node --test. No keys, no paid service.
 */

const VOICE_PROFILES = {
  // Warmer, classroom pace — matches the University teacher widget.
  teacher: { pitch: 1.02, rate: 0.95, recognitionLang: { en: "en-US", es: "es-MX" },
             synthesisLang: { en: "en-US", es: "es-MX" } },
  // Founder Dec 24 device test: Enforcer sounded SAME as Teacher
  // (Teacher voice approved, leave it). Enforcer now markedly
  // deeper + slower: pitch 0.58 / rate 0.84 vs Teacher 1.02/0.95.
  // Android Chrome TTS honors pitch 0.5-2; 0.58 stays intelligible.
  // Distinct voice selection below also forces a different device
  // voice than the Teacher whenever one exists.
  enforcer: { pitch: 0.58, rate: 0.84, recognitionLang: { en: "en-US", es: "es-MX" },
              synthesisLang: { en: "en-US", es: "es-MX" } },
};

function voiceProfile(character) {
  return VOICE_PROFILES[character] || VOICE_PROFILES.enforcer;
}

/** Meta commands that control speech itself, never a question. */
function parseVoiceMetaCommand(input) {
  const q = String(input || "").trim().toLowerCase().replace(/[.!¡!¿?]+$/g, "");
  if (!q) return null;
  if (/^(stop|stop speaking|be quiet|silence|enough|detener|detén|deten|para de hablar|silencio|basta)$/.test(q)) return "stop";
  if (/^(repeat|repeat that|say it again|again|repetir|repítelo|repitelo|otra vez|dilo otra vez)$/.test(q)) return "repeat";
  if (/^(slower|speak slower|slow down|más despacio|mas despacio|habla más despacio|habla mas despacio|despacio)$/.test(q)) return "slower";
  if (/^(faster|speak faster|speed up|más rápido|mas rapido|habla más rápido|habla mas rapido)$/.test(q)) return "faster";
  if (/^(hands free|hands-free|hands free on|manos libres|activa manos libres)$/.test(q)) return "hands_free_on";
  if (/^(hands free off|stop hands free|manos libres off|desactiva manos libres)$/.test(q)) return "hands_free_off";
  return null;
}

/** Next speech rate after slower/faster, clamped to a sane range. */
function adjustedRate(baseRate, factor) {
  const r = (Number(baseRate) || 1) * (Number(factor) || 1);
  return Math.min(1.3, Math.max(0.6, Math.round(r * 100) / 100));
}

const VOICE_COPY = {
  en: {
    handsFree: "Hands-free voice loop",
    pressAvatar: "Press my face to talk",
    pressAvatarStop: "Press my face again to stop",
    talkHint: "Press my face and just talk. I greet you, listen, answer aloud, and listen again — press my face again to stop.",
    handsFreeOn: "I am listening — I answer aloud, then listen again. Press my face or say stop anytime.",
    handsFreeOff: "Conversation stopped — press my face when you want to talk.",
    micDenied: "Microphone permission was denied — no problem, type your question below and I will still speak the answer.",
    micUnsupported: "Voice input is not supported in this browser — type your question; I can still speak answers aloud.",
    micError: "I did not catch that — tap the mic and try again, or type it.",
    bargeIn: "Interrupted — listening to you now.",
    repeat: "Repeating,",
    slower: "Slower now.",
    faster: "Faster now.",
    stopped: "Stopped. Press my face or type when ready.",
    followUpSpoken: "You can ask:",
    micState: { idle: "Ready", listening: "Listening", thinking: "Thinking…", speaking: "Speaking" },
    voiceTest: "Test voice",
    voiceTestLine: "Enforcer here. Voice check — firm, clear, and watching the board. Ask me what needs attention.",
    voiceError: "Voice could not play in this browser — tap Test voice, check volume, or read the answer above.",
    voiceBlocked: "The browser blocked voice until a tap — tap Test voice once, then ask again.",
    gatewayFallback: "Live gateway did not answer — showing the labeled scripted answer below, nothing invented.",
  },
  es: {
    handsFree: "Manos libres (bucle de voz)",
    pressAvatar: "Presiona mi cara para hablar",
    pressAvatarStop: "Presiona mi cara otra vez para detener",
    talkHint: "Presiona mi cara y habla. Te saludo, escucho, respondo en voz alta y vuelvo a escuchar — presiona mi cara otra vez para detener.",
    handsFreeOn: "Te escucho — respondo en voz alta y vuelvo a escuchar. Presiona mi cara o di detener cuando quieras.",
    handsFreeOff: "Conversación detenida — presiona mi cara cuando quieras hablar.",
    micDenied: "El permiso de micrófono fue denegado — sin problema, escribe tu pregunta abajo y aún leeré la respuesta en voz alta.",
    micUnsupported: "La entrada por voz no es compatible con este navegador — escribe tu pregunta; aún puedo leer las respuestas en voz alta.",
    micError: "No lo capté — toca el micrófono e inténtalo de nuevo, o escríbelo.",
    bargeIn: "Interrumpido — te escucho ahora.",
    repeat: "Repitiendo,",
    slower: "Más despacio ahora.",
    faster: "Más rápido ahora.",
    stopped: "Detenido. Presiona mi cara o escribe cuando estés listo.",
    followUpSpoken: "Puedes preguntar:",
    micState: { idle: "Listo", listening: "Escuchando", thinking: "Pensando…", speaking: "Hablando" },
    voiceTest: "Probar voz",
    voiceTestLine: "Ejecutor presente. Prueba de voz — firme, claro y vigilando el panel. Pregúntame qué necesita atención.",
    voiceError: "La voz no pudo sonar en este navegador — toca Probar voz, revisa el volumen o lee la respuesta arriba.",
    voiceBlocked: "El navegador bloqueó la voz hasta un toque — toca Probar voz una vez y pregunta de nuevo.",
    gatewayFallback: "La pasarela en vivo no respondió — muestro la respuesta guionada etiquetada abajo, nada inventado.",
  },
};

/** Pure restart decision for the conversational loop (unit-tested).
 * Restart listening only while the founder-enabled conversation is
 * still open/active and the character is neither thinking nor
 * speaking. Permission denial and an explicit stop never restart. */
function shouldRelisten({ handsFree, active, busy, speaking, denied, stopped }) {
  return Boolean(handsFree && active && !busy && !speaking && !denied && !stopped);
}


/** ---- Lip-sync + TTS voice selection (founder Dec 20, 2026) ----
 * No-cost, no service: mouth shape is driven by the words being
 * spoken. Utterance boundary events (when the browser provides
 * them) anchor the viseme to the exact word; otherwise a timed
 * viseme timeline derived from the text runs in sync with speech.
 * A viseme is { label, open 0..1, width 0..1, round 0..1 }. */
const REST_VISEME = { label: "rest", open: 0.06, width: 0.55, round: 0 };
const VISEMES = {
  rest: REST_VISEME,
  closed: { label: "closed", open: 0.02, width: 0.6, round: 0 },   // m b p
  teeth: { label: "teeth", open: 0.16, width: 0.85, round: 0 },    // f v s z
  wide: { label: "wide", open: 0.34, width: 1, round: 0 },         // e i
  open: { label: "open", open: 0.9, width: 0.72, round: 0.15 },    // a
  round: { label: "round", open: 0.55, width: 0.38, round: 1 },    // o u w
  mid: { label: "mid", open: 0.45, width: 0.7, round: 0.1 },       // t d n l r
  listen: { label: "listen", open: 0.22, width: 0.42, round: 0.7 },
  think: { label: "think", open: 0.05, width: 0.48, round: 0 },
};

function visemeForChar(ch) {
  const c = String(ch || "").toLowerCase();
  if ("aáà".includes(c)) return VISEMES.open;
  if ("eéèiíìy".includes(c)) return VISEMES.wide;
  if ("oóòuúùw".includes(c)) return VISEMES.round;
  if ("mbp".includes(c)) return VISEMES.closed;
  if ("fvszcjx".includes(c)) return VISEMES.teeth;
  if ("tdnlrñgkq".includes(c)) return VISEMES.mid;
  if (" .,;:!?¡¿-—".includes(c)) return REST_VISEME;
  return VISEMES.mid;
}

/** Dominant mouth shape for a word: bilabial onset closes first,
 * then the strongest vowel carries the shape. */
function visemeForWord(word) {
  const w = String(word || "").toLowerCase().replace(/[^a-záéíóúñü]/g, "");
  if (!w) return REST_VISEME;
  // V4 phoneme digraphs: shape follows sound, not just letters.
  if (/^(sh|ch|j|g[eéií])/.test(w)) return VISEMES.round;
  if (/^th/.test(w)) return VISEMES.teeth;
  if (/^(oo|ou|ow)/.test(w)) return VISEMES.round;
  if (/^(ee|ea)/.test(w)) return VISEMES.wide;
  if (/^[bp]/.test(w)) return VISEMES.closed;
  let best = null;
  for (const ch of w) {
    const v = visemeForChar(ch);
    if ("aáeéiíoóuú".includes(ch) && (!best || v.open > best.open)) best = v;
  }
  return best || visemeForChar(w[0]);
}

/** Viseme at a character offset — used by utterance onboundary. */
function visemeAtChar(text, charIndex) {
  const t = String(text || "");
  const i = Math.max(0, Math.min(Number(charIndex) || 0, t.length));
  const rest = t.slice(i);
  const m = rest.match(/^\s*([A-Za-zÁÉÍÓÚÜÑáéíóúüñ']+)/);
  return m ? visemeForWord(m[1]) : visemeForChar(t[i] || " ");
}

/** Timed fallback frames (~85ms each) when boundary events are
 * absent: shape follows letters, amplitude varies deterministically,
 * punctuation closes the mouth for a beat. */
function visemeTimeline(text) {
  const frames = [];
  const words = String(text || "").split(/(\s+)/);
  let seed = 7;
  for (const token of words) {
    if (!token) continue;
    if (/^\s+$/.test(token)) { frames.push(REST_VISEME); continue; }
    const letters = token.replace(/[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ]/g, "");
    const steps = Math.max(1, Math.min(6, Math.ceil(letters.length / 2)));
    for (let k = 0; k < steps; k++) {
      seed = (seed * 31 + token.charCodeAt(k % token.length)) % 997;
      const base = k === 0 && /^[mbp]/i.test(letters)
        ? VISEMES.closed
        : visemeForWord(letters.slice(Math.floor((k * letters.length) / steps)) || letters);
      const amp = 0.65 + (seed % 35) / 100; // 0.65..0.99, speech-like
      frames.push({ label: base.label, open: Math.min(1, base.open * amp + 0.08),
                    width: base.width, round: base.round });
    }
    if (/[.!?;:]$/.test(token)) frames.push(REST_VISEME, REST_VISEME);
    else if (/,$/.test(token)) frames.push(REST_VISEME);
  }
  return frames.length ? frames : [REST_VISEME];
}

/** Split speech into short chunks: long utterances stall/pause in
 * Chrome and lose boundary events; <=180 chars stays reliable. */
function chunkForSpeech(text, maxLen) {
  const max = maxLen || 180;
  const clean = String(text || "").replace(/\s+/g, " ").trim();
  if (!clean) return [];
  const sentences = clean.match(/[^.!?¡¿]+[.!?]+["')\]]*\s*|[^.!?¡¿]+$/g) || [clean];
  const chunks = [];
  let cur = "";
  const push = () => { if (cur.trim()) chunks.push(cur.trim()); cur = ""; };
  for (const part of sentences) {
    let piece = part.trim();
    while (piece.length > max) {
      let cut = piece.lastIndexOf(" ", max);
      if (cut < 40) cut = max;
      if (cur) push();
      chunks.push(piece.slice(0, cut).trim());
      piece = piece.slice(cut).trim();
    }
    if ((cur + " " + piece).trim().length > max) push();
    cur = (cur + " " + piece).trim();
  }
  push();
  return chunks;
}

const MALE_VOICE_RE = /(?:\bmale\b|#male|male[_-]\d|\b(david|daniel|christopher|eric|guy|george|james|john|mark|paul|richard|alex|fred|tom|andrew|brian|roger|steffan|ryan|brandon|jason|matthew|jorge|diego|carlos|miguel|ra[uú]l|pablo|juan|enrique|andrés|andres|álvaro|alvaro|héctor|hector|fernando|roberto)\b)/i;
const FEMALE_VOICE_RE = /(?:\bfemale\b|#female|female[_-]\d|\b(zira|samantha|victoria|karen|moira|fiona|aria|jenny|ana|michelle|emma|joanna|salli|amy|luc[ií]a|paulina|m[oó]nica|elena|sof[ií]a|isabela|francisca|mar[ií]a|dalia|renata|camila)\b)/i;
// Character flavor within male natural voices: Teacher warmer,
// Enforcer deeper/firmer. Advanced v2 bug fix: v1 pickVoice took
// no character, so BOTH avatars got the identical device voice and
// only pitch differed — they sounded like the same person.
const TEACHER_VOICE_RE = /\b(daniel|christopher|eric|andrew|brian|alex|jorge|diego|pablo|fernando)\b/i;
const ENFORCER_VOICE_RE = /\b(david|george|james|guy|roger|fred|christopher|eric|miguel|carlos|ra[uú]l|enrique|héctor|hector|jorge)\b/i;

function voiceScore(v, want, character) {
  let s = 0;
  const name = String(v.name || "");
  const vl = String(v.lang || "").toLowerCase().replace("_", "-");
  if (vl.startsWith(want + "-")) s += 40;
  else if (vl.startsWith(want)) s += 30;
  else s -= 60;
  if (want === "en" && vl === "en-us") s += 10;
  if (want === "es" && (vl === "es-mx" || vl === "es-us")) s += 10;
  if (MALE_VOICE_RE.test(name)) s += 25;
  if (FEMALE_VOICE_RE.test(name)) s -= 25;
  if (/natural|neural|premium|enhanced/i.test(name)) s += 10;
  else if (/google|microsoft/i.test(name)) s += 4;
  if (character === "teacher" && TEACHER_VOICE_RE.test(name)) s += 8;
  if (character === "enforcer" && ENFORCER_VOICE_RE.test(name)) s += 8;
  if (v.localService) s += 2;
  if (v.default) s += 1;
  return s;
}

function rankedVoices(voices, lang, character) {
  const list = Array.isArray(voices) ? voices.filter(Boolean) : [];
  const want = lang === "es" ? "es" : "en";
  // Never a wrong-language voice when a right-language one exists.
  const inLang = list.filter((v) =>
    String(v.lang || "").toLowerCase().replace("_", "-").startsWith(want));
  const pool = inLang.length ? inLang : list;
  return pool.slice().sort((a, b) =>
    voiceScore(b, want, character) - voiceScore(a, want, character));
}

/** Pick a male natural voice in-language for THIS character.
 * Founder Dec 24: Enforcer must NOT sound like the Teacher.
 * Android Chrome often lists unnamed voices ("Google US English",
 * en-us-x-...#female_1-local) where name scoring ties and both
 * characters got the identical voice. Rule now: Teacher keeps
 * his approved top pick; the Enforcer takes the best acceptable
 * voice that is NOT the Teacher's pick whenever another
 * in-language, non-female-tagged voice exists (male-named first).
 * Only a device with a single acceptable voice shares it, and
 * pitch/rate (0.58/0.84 vs 1.02/0.95) still separate them.
 * Honest limit: browser TTS only, no paid voice. */
function pickVoice(voices, lang, character) {
  const ranked = rankedVoices(voices, lang, character);
  if (!ranked.length) return null;
  if (character !== "enforcer" && character !== "teacher") return ranked[0];
  const want = lang === "es" ? "es" : "en";
  const acceptable = (v) =>
    String(v.lang || "").toLowerCase().replace("_", "-").startsWith(want) &&
    !FEMALE_VOICE_RE.test(v.name || "") &&
    !FEMALE_VOICE_RE.test(v.voiceURI || "");
  const teacherTop = rankedVoices(voices, lang, "teacher")[0];
  if (character === "teacher") return teacherTop;
  // Enforcer: distinct from Teacher first, quality second.
  const distinct = ranked.filter((v) => v !== teacherTop && acceptable(v));
  if (distinct.length) {
    return distinct.find((v) => MALE_VOICE_RE.test(v.name || "") ||
      MALE_VOICE_RE.test(v.voiceURI || "")) || distinct[0];
  }
  return ranked[0];
}

/** Honest visible label when AI-first fell back to scripted
 * (budget / queue / unavailable) — never a silent canned answer. */
function aiRouteLabel(route, lang) {
  const r = String(route || "");
  if (!r.startsWith("scripted_fallback")) return "";
  if (lang === "es") {
    if (r.includes("budget")) return "IA en el límite de hoy — respuesta guionada con contexto real abajo; los datos exactos siguen actuales.";
    if (r.includes("queue")) return "IA ocupada en la cola — respuesta guionada con contexto real abajo; pregúntame de nuevo en un momento.";
    return "IA no disponible ahora — respuesta guionada etiquetada abajo, nada inventado.";
  }
  if (r.includes("budget")) return "AI is at today's limit — grounded scripted answer below; exact facts are still current.";
  if (r.includes("queue")) return "AI queue is busy — grounded scripted answer below; ask me again in a moment.";
  return "AI unavailable right now — labeled scripted answer below, nothing invented.";
}

/** Honest, visible label for a gateway failure (never silent). */
function gatewayErrorLabel(err, lang) {
  const status = err && err.response && err.response.status;
  const timeout = err && (err.code === "ECONNABORTED" || /timeout/i.test(String(err.message || "")));
  if (lang === "es") {
    if (status === 401 || status === 403) return "pasarela: sesión no autorizada (401)";
    if (status) return `pasarela: error ${status}`;
    if (timeout) return "pasarela: tiempo agotado";
    return "pasarela: sin conexión";
  }
  if (status === 401 || status === 403) return "gateway: not signed in (401)";
  if (status) return `gateway: error ${status}`;
  if (timeout) return "gateway: timed out";
  return "gateway: unreachable";
}

/** V4: classify speech/mic failures so UI copy is honest and
 * specific (denied vs unsupported vs blocked vs interrupted). */
function classifySpeechError(kind) {
  const k = String(kind || "").toLowerCase();
  if (["interrupted", "canceled", "cancelled"].includes(k)) return "interrupted";
  if (k === "not-allowed" || k === "service-not-allowed") return "mic_denied";
  if (k === "unsupported" || k === "audio-capture") return "unsupported";
  if (k === "blocked" || k === "synthesis-unavailable") return "blocked";
  if (k === "no-speech") return "no_speech";
  return "error";
}

module.exports = { VOICE_PROFILES, classifySpeechError, voiceProfile, parseVoiceMetaCommand, adjustedRate, VOICE_COPY, shouldRelisten, REST_VISEME, VISEMES, visemeForChar, visemeForWord, visemeAtChar, visemeTimeline, chunkForSpeech, pickVoice, rankedVoices, aiRouteLabel, gatewayErrorLabel };
