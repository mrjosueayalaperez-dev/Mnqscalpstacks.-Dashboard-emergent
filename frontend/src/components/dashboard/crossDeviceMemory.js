/**
 * Cross-device memory V4 (founder Dec 22, 2026): merge local
 * preferences/history with the authenticated server copy so
 * Teacher/Enforcer continuity survives phone <-> desktop.
 * Preferences + conversation only. Strategy/risk/permission keys
 * are stripped on both sides — learning can never change them.
 * Pure logic, CommonJS for node --test.
 */
const FORBIDDEN = /risk|strategy|permission|broker|live|trade|order|kill|cap|limit|password|secret|token|key/i;
const LEVELS = ["beginner", "intermediate", "advanced"];

function sanitizePreferences(p) {
  const src = p && typeof p === "object" ? p : {};
  const topics = {};
  for (const [k, v] of Object.entries(src.topics || {})) {
    if (!FORBIDDEN.test(k) && Number.isFinite(Number(v))) topics[String(k).slice(0, 40)] = Math.max(0, Number(v));
  }
  return {
    language: src.language === "es" || src.language === "en" ? src.language : null,
    level: LEVELS.includes(src.level) ? src.level : "beginner",
    topics,
    corrections: (Array.isArray(src.corrections) ? src.corrections : [])
      .slice(-50).map((c) => ({ note: String((c && c.note) || "").slice(0, 500), at: (c && c.at) || null })),
    answersRated: Math.max(0, Number(src.answersRated) || 0),
    thumbsUp: Math.max(0, Number(src.thumbsUp) || 0),
    thumbsDown: Math.max(0, Number(src.thumbsDown) || 0),
    updated_at: src.updated_at || null,
  };
}

function sanitizeHistory(h) {
  return (Array.isArray(h) ? h : []).slice(-12).map((t) => ({
    q: String((t && t.q) || "").slice(0, 500),
    a: String((t && t.a) || "").slice(0, 1000),
    who: (t && t.who) === "teacher" ? "teacher" : "enforcer",
    at: (t && t.at) || null,
  })).filter((t) => t.q || t.a);
}

/** Merge: topic counts take max (no double-count on re-sync),
 * counters take max, newer updated_at wins language/level,
 * corrections/history union by content, capped. */
function mergeMemory(local, remote) {
  const l = { preferences: sanitizePreferences(local && local.preferences), history: sanitizeHistory(local && local.history) };
  const r = { preferences: sanitizePreferences(remote && remote.preferences), history: sanitizeHistory(remote && remote.history) };
  const newer = String(r.preferences.updated_at || "") > String(l.preferences.updated_at || "") ? r.preferences : l.preferences;
  const topics = { ...l.preferences.topics };
  for (const [k, v] of Object.entries(r.preferences.topics)) topics[k] = Math.max(topics[k] || 0, v);
  const corrSeen = new Set();
  const corrections = [...l.preferences.corrections, ...r.preferences.corrections]
    .filter((c) => { const k = c.note + "|" + (c.at || ""); if (corrSeen.has(k)) return false; corrSeen.add(k); return true; })
    .slice(-50);
  const histSeen = new Set();
  const history = [...r.history, ...l.history]
    .filter((t) => { const k = t.q + "|" + t.a.slice(0, 80); if (histSeen.has(k)) return false; histSeen.add(k); return true; })
    .slice(-12);
  return {
    preferences: {
      language: newer.language, level: newer.level, topics, corrections,
      answersRated: Math.max(l.preferences.answersRated, r.preferences.answersRated),
      thumbsUp: Math.max(l.preferences.thumbsUp, r.preferences.thumbsUp),
      thumbsDown: Math.max(l.preferences.thumbsDown, r.preferences.thumbsDown),
      updated_at: newer.updated_at,
    },
    history,
    never_auto_changes: ["strategy", "risk limits $369/-$600", "trading permissions", "founder rules"],
  };
}

module.exports = { FORBIDDEN, sanitizePreferences, sanitizeHistory, mergeMemory };
