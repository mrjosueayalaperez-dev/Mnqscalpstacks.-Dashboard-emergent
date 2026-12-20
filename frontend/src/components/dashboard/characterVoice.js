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
  teacher: { pitch: 0.92, rate: 0.92, recognitionLang: { en: "en-US", es: "es-MX" },
             synthesisLang: { en: "en-US", es: "es-MX" } },
  // Deeper and firmer than the Teacher — command-center character.
  enforcer: { pitch: 0.68, rate: 0.97, recognitionLang: { en: "en-US", es: "es-MX" },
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
    talk: "Talk hands-free",
    stopTalk: "Stop conversation",
    talkHint: "One tap: allow the microphone once, then just talk. I listen, answer aloud, and listen again — no pressing each turn.",
    handsFreeOn: "Hands-free ON — I listen, answer, then listen again. Say stop anytime.",
    handsFreeOff: "Hands-free OFF — tap the mic when you want to talk.",
    micDenied: "Microphone permission was denied — no problem, type your question below and I will still speak the answer.",
    micUnsupported: "Voice input is not supported in this browser — type your question; I can still speak answers aloud.",
    micError: "I did not catch that — tap the mic and try again, or type it.",
    bargeIn: "Interrupted — listening to you now.",
    repeat: "Repeating,",
    slower: "Slower now.",
    faster: "Faster now.",
    stopped: "Stopped. Tap the mic or type when ready.",
    followUpSpoken: "You can ask:",
    micState: { idle: "Mic off", listening: "Mic ON — listening", thinking: "Thinking…", speaking: "Speaking — tap mic to interrupt" },
    voiceTest: "Test voice",
    voiceTestLine: "Voice check. I can speak, and my mouth moves with the words.",
    voiceError: "Voice could not play in this browser — tap Test voice, check volume, or read the answer above.",
    voiceBlocked: "The browser blocked voice until a tap — tap Test voice once, then ask again.",
    gatewayFallback: "Live gateway did not answer — showing the labeled scripted answer below, nothing invented.",
  },
  es: {
    handsFree: "Manos libres (bucle de voz)",
    talk: "Hablar manos libres",
    stopTalk: "Detener conversación",
    talkHint: "Un toque: permite el micrófono una vez y habla. Escucho, respondo en voz alta y vuelvo a escuchar — sin presionar en cada turno.",
    handsFreeOn: "Manos libres ACTIVADO — escucho, respondo y vuelvo a escuchar. Di detener cuando quieras.",
    handsFreeOff: "Manos libres DESACTIVADO — toca el micrófono cuando quieras hablar.",
    micDenied: "El permiso de micrófono fue denegado — sin problema, escribe tu pregunta abajo y aún leeré la respuesta en voz alta.",
    micUnsupported: "La entrada por voz no es compatible con este navegador — escribe tu pregunta; aún puedo leer las respuestas en voz alta.",
    micError: "No lo capté — toca el micrófono e inténtalo de nuevo, o escríbelo.",
    bargeIn: "Interrumpido — te escucho ahora.",
    repeat: "Repitiendo,",
    slower: "Más despacio ahora.",
    faster: "Más rápido ahora.",
    stopped: "Detenido. Toca el micrófono o escribe cuando estés listo.",
    followUpSpoken: "Puedes preguntar:",
    micState: { idle: "Micrófono apagado", listening: "Micrófono ENCENDIDO — escuchando", thinking: "Pensando…", speaking: "Hablando — toca el micrófono para interrumpir" },
    voiceTest: "Probar voz",
    voiceTestLine: "Prueba de voz. Puedo hablar, y mi boca se mueve con las palabras.",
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

const MALE_VOICE_RE = /\b(male|david|daniel|christopher|eric|guy|george|james|john|mark|paul|richard|jorge|diego|carlos|miguel|ra[uú]l|pablo|juan|enrique|andrés|andres|álvaro|alvaro)\b/i;
const FEMALE_VOICE_RE = /\b(female|zira|samantha|victoria|karen|moira|fiona|luc[ií]a|paulina|m[oó]nica|elena|sof[ií]a|isabela|francisca|mar[ií]a)\b/i;

/** Pick a male voice in the requested language when the device has
 * one (both characters are male); never return a wrong-language
 * voice when a right-language one exists. */
function pickVoice(voices, lang) {
  const list = Array.isArray(voices) ? voices.filter(Boolean) : [];
  if (!list.length) return null;
  const want = lang === "es" ? "es" : "en";
  const score = (v) => {
    let s = 0;
    const vl = String(v.lang || "").toLowerCase().replace("_", "-");
    if (vl.startsWith(want + "-")) s += 40;
    else if (vl.startsWith(want)) s += 30;
    else s -= 60;
    if (want === "en" && vl === "en-us") s += 6;
    if (want === "es" && (vl === "es-mx" || vl === "es-us")) s += 6;
    if (MALE_VOICE_RE.test(v.name || "")) s += 25;
    if (FEMALE_VOICE_RE.test(v.name || "")) s -= 25;
    if (/google|microsoft|natural|neural/i.test(v.name || "")) s += 4;
    if (v.localService) s += 2;
    if (v.default) s += 1;
    return s;
  };
  return list.slice().sort((a, b) => score(b) - score(a))[0] || null;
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

module.exports = { VOICE_PROFILES, voiceProfile, parseVoiceMetaCommand, adjustedRate, VOICE_COPY, shouldRelisten, REST_VISEME, VISEMES, visemeForChar, visemeForWord, visemeAtChar, visemeTimeline, chunkForSpeech, pickVoice, gatewayErrorLabel };
