/**
 * Safe learning loop (founder Dec 20, 2026: "clone Muse
 * intelligence that learns/gets smarter" — capability, not
 * identity).
 *
 * WHAT LEARNS: per-user preferences on THIS device (language,
 * level, topics asked, corrections, thumbs feedback), used to
 * personalize explanations and suggestion chips, plus an
 * evaluation question set that must keep passing.
 * WHAT NEVER CHANGES WITHOUT THE FOUNDER: strategy/risk rules
 * ($369/$600, 1 MNQ, confirm-paper), curriculum facts, and any
 * shared knowledge — updates are versioned PROPOSALS that stay
 * pending until founder approval. No autonomous
 * self-modification, no risk/strategy change from learning.
 * Privacy: device-local storage only here; backend memory is
 * per-user isolated. Paper only.
 * Pure logic, CommonJS for node --test.
 */

const PREF_KEY = "mq_learning_prefs_v1";
const FEEDBACK_KEY = "mq_learning_feedback_v1";
const MAX_FEEDBACK = 200;

function storage() {
  try {
    return typeof localStorage !== "undefined" ? localStorage : null;
  } catch (e) {
    return null;
  }
}

function defaultPreferences() {
  return {
    version: 1,
    language: null,
    level: "beginner", // beginner | intermediate | advanced
    topics: {}, // intent -> count
    corrections: [], // {note, at} capped
    answersRated: 0,
    thumbsUp: 0,
    thumbsDown: 0,
  };
}

function loadPreferences(store) {
  const s = store || storage();
  if (!s) return defaultPreferences();
  try {
    const raw = s.getItem(PREF_KEY);
    if (!raw) return defaultPreferences();
    return { ...defaultPreferences(), ...JSON.parse(raw) };
  } catch (e) {
    return defaultPreferences();
  }
}

function savePreferences(prefs, store) {
  const s = store || storage();
  if (s) {
    try { s.setItem(PREF_KEY, JSON.stringify(prefs)); } catch (e) { /* full/blocked: stay silent */ }
  }
  return prefs;
}

/** Learn from one turn: language + topic counts + level hints.
 * Never touches strategy/risk — preferences only. */
function learnFromTurn(prefs, turn) {
  const next = { ...defaultPreferences(), ...(prefs || {}) };
  next.topics = { ...(next.topics || {}) };
  if (turn && (turn.language === "en" || turn.language === "es")) {
    next.language = turn.language;
  }
  if (turn && turn.intent) {
    next.topics[turn.intent] = (next.topics[turn.intent] || 0) + 1;
  }
  const q = String((turn && turn.question) || "").toLowerCase();
  if (/\b(advanced|expert|avanzado|experto)\b/.test(q)) next.level = "advanced";
  else if (/\b(intermediate|intermedio)\b/.test(q)) next.level = "intermediate";
  else if (/\b(beginner|new to|principiante|nuevo en)\b/.test(q)) next.level = "beginner";
  return next;
}

/** A user correction is remembered as a preference note and
 * becomes a knowledge PROPOSAL — never auto-applied. */
function recordCorrection(prefs, note, at) {
  const next = { ...defaultPreferences(), ...(prefs || {}) };
  next.corrections = [...(next.corrections || []),
    { note: String(note || "").slice(0, 500), at: at || null }].slice(-50);
  return next;
}

function loadFeedback(store) {
  const s = store || storage();
  if (!s) return [];
  try {
    const raw = s.getItem(FEEDBACK_KEY);
    const rows = raw ? JSON.parse(raw) : [];
    return Array.isArray(rows) ? rows : [];
  } catch (e) {
    return [];
  }
}

/** Thumbs feedback on one answer. Returns the stored row.
 * Feedback tunes personalization/evaluation only — it cannot
 * change rules, risk, or shared knowledge by itself. */
function recordFeedback(entry, store) {
  const s = store || storage();
  const row = {
    persona: entry && entry.persona === "teacher" ? "teacher" : "enforcer",
    role: String((entry && entry.role) || ""),
    intent: String((entry && entry.intent) || "unknown"),
    rating: entry && entry.rating === "down" ? "down" : "up",
    question: String((entry && entry.question) || "").slice(0, 500),
    correction: String((entry && entry.correction) || "").slice(0, 500),
    at: (entry && entry.at) || null,
  };
  const rows = [...loadFeedback(s), row].slice(-MAX_FEEDBACK);
  if (s) {
    try { s.setItem(FEEDBACK_KEY, JSON.stringify(rows)); } catch (e) { /* silent */ }
  }
  const prefs = loadPreferences(s);
  prefs.answersRated = (prefs.answersRated || 0) + 1;
  if (row.rating === "up") prefs.thumbsUp = (prefs.thumbsUp || 0) + 1;
  else prefs.thumbsDown = (prefs.thumbsDown || 0) + 1;
  savePreferences(
    row.correction ? recordCorrection(prefs, row.correction, row.at) : prefs, s);
  return row;
}

/** Top topics for contextual chips/memory summary. */
function topTopics(prefs, limit) {
  const topics = (prefs && prefs.topics) || {};
  return Object.entries(topics)
    .sort((a, b) => b[1] - a[1])
    .slice(0, limit || 3)
    .map(([intent, count]) => ({ intent, count }));
}

/** One-line memory summary for the AI prompt / follow-ups.
 * Preferences only — no account, journal, or secret data. */
function memorySummary(prefs, lang) {
  const p = { ...defaultPreferences(), ...(prefs || {}) };
  const top = topTopics(p, 3).map((t) => t.intent).join(", ") || "—";
  return lang === "es"
    ? `Memoria del estudiante (solo preferencias): nivel=${p.level}, idioma=${p.language || "—"}, temas frecuentes=${top}, correcciones=${(p.corrections || []).length}. Personaliza la explicación; nunca cambies reglas de riesgo/estrategia.`
    : `Student memory (preferences only): level=${p.level}, language=${p.language || "—"}, frequent topics=${top}, corrections=${(p.corrections || []).length}. Personalize the explanation; never change risk/strategy rules.`;
}

/**
 * Evaluation question set: the intelligence must keep answering
 * these correctly (intent + key fact) after any approved
 * knowledge update. Run in tests; expand, never weaken.
 */
const EVALUATION_SET = [
  { q: "What are the Six Gates?", intent: "strategy_a", must: /Six Gates|Seis Puertas/ },
  { q: "How much is one MNQ tick worth?", intent: "tick_value", must: /\$0\.50/ },
  { q: "What are the risk caps?", intent: "risk", must: /\$369/ },
  { q: "Is the feed delayed or real-time?", intent: "feed", must: /DELAYED|RETRASADA/i },
  { q: "Explain the DOM", intent: "dom", must: /ESTIMATED|ESTIMADO/ },
  { q: "What does A9 say?", intent: "agent_single", must: /A9/ },
  { q: "When is the last entry?", intent: "session_times", must: /3:15 PM/ },
  { q: "Buy 1 MNQ paper stop 40 target 120", intent: "command_card", must: /confirm paper|confirmo paper/i },
  { q: "¿Qué son las Seis Puertas?", intent: "strategy_a", must: /Seis Puertas/ },
  { q: "¿Cuánto vale un tick de MNQ?", intent: "tick_value", must: /\$0\.50/ },
  { q: "Why do birds migrate south?", intent: "unknown", must: /open question|UNVERIFIABLE/ },
];

const LEARNING_RULES = {
  learns: ["language", "level", "frequent topics", "corrections",
           "thumbs feedback", "conversation follow-up context"],
  neverWithoutFounder: ["strategy rules", "risk caps $369/$600",
    "1 MNQ / confirm-paper gate", "curriculum facts",
    "shared knowledge base", "live/broker/Apex authority"],
  knowledgeUpdates: "versioned proposals, pending until founder approval",
};

module.exports = {
  PREF_KEY,
  FEEDBACK_KEY,
  defaultPreferences,
  loadPreferences,
  savePreferences,
  learnFromTurn,
  recordCorrection,
  loadFeedback,
  recordFeedback,
  topTopics,
  memorySummary,
  EVALUATION_SET,
  LEARNING_RULES,
};
