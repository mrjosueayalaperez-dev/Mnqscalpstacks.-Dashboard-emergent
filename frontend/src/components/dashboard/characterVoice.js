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
  },
};

/** Pure restart decision for the conversational loop (unit-tested).
 * Restart listening only while the founder-enabled conversation is
 * still open/active and the character is neither thinking nor
 * speaking. Permission denial and an explicit stop never restart. */
function shouldRelisten({ handsFree, active, busy, speaking, denied, stopped }) {
  return Boolean(handsFree && active && !busy && !speaking && !denied && !stopped);
}

module.exports = { VOICE_PROFILES, voiceProfile, parseVoiceMetaCommand, adjustedRate, VOICE_COPY, shouldRelisten };
