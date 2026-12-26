/**
 * Display-only punch labeling (Dec 19, 2026) — pure logic.
 *
 * The ENTRY/STOP/TP1/TP2 levels drawn from GET /api/signals are a
 * display punch (hardcoded backend offsets around entry), NOT a
 * Strategy B journal trade: the journal has a single target and its
 * executions never carried these TP1/TP2 levels. Every surface that
 * draws or lists the punch must say so, with the API's own
 * data_label / is_test / source / status / created_at beside it, so
 * the lines can never be read as an executed trade.
 *
 * CommonJS so node --test loads it exactly as the app bundles it
 * (same convention as chartMatch.js / domLadder.js).
 */

const DISPLAY_LABEL = {
  en: "DISPLAY-ONLY · NOT A JOURNAL TRADE",
  es: "SOLO VISUAL · NO EJECUTADO EN DIARIO",
};

const LINE_TITLES = {
  entry_price: "ENTRY",
  stop_loss: "STOP",
  tp1: "TP1",
  tp2: "TP2",
};

/** Price-line title, e.g. "ENTRY LONG (DISPLAY)", "TP1 (DISPLAY·LAST)". */
function displayLineTitle(key, signal) {
  const base = LINE_TITLES[key] || String(key || "").toUpperCase();
  const side =
    key === "entry_price" && signal && signal.side
      ? ` ${String(signal.side).toUpperCase()}`
      : "";
  const last = signal && signal.status && signal.status !== "active" ? "·LAST" : "";
  return `${base}${side} (DISPLAY${last})`;
}

/** PAPER TEST / DEMO / PAPER from the API's own labeling fields. */
function displayDataLabel(signal) {
  if (!signal) return "PAPER";
  if (signal.is_test || signal.source === "test") return "PAPER TEST";
  const label = String(signal.data_label || "").trim().toUpperCase();
  if (label) return label === "PAPER" ? "PAPER" : label;
  return "PAPER";
}

function formatEt(iso) {
  const t = Date.parse(iso || "");
  if (!Number.isFinite(t)) return null;
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(new Date(t));
  return `${parts} ET`;
}

function formatAge(iso, nowMs) {
  const t = Date.parse(iso || "");
  if (!Number.isFinite(t)) return null;
  const mins = Math.max(0, Math.round(((nowMs || Date.now()) - t) / 60000));
  if (mins < 1) return "<1m ago";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 48) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

/**
 * One-line provenance for the punch, e.g.
 * "PAPER TEST · src:test · LAST · EXPIRED · Dec 19, 06:12 ET (12m ago)".
 * Missing fields are stated, never invented.
 */
function displaySignalMeta(signal, nowMs) {
  if (!signal) return "";
  const status = String(signal.status || "unknown").toUpperCase();
  const statusPart = status === "ACTIVE" ? "ACTIVE" : `LAST · ${status}`;
  const et = formatEt(signal.created_at);
  const age = formatAge(signal.created_at, nowMs);
  const when = et ? `${et}${age ? ` (${age})` : ""}` : "time unknown";
  const stalePart = signal.stale || signal.actionable === false
    ? "STALE — NOT ACTIONABLE" : null;
  const conflictPart = signal.conflicting ? "CONFLICTING — WAIT" : null;
  return [
    displayDataLabel(signal),
    `src:${signal.source || "unknown"}`,
    statusPart,
    stalePart,
    conflictPart,
    when,
  ].filter(Boolean).join(" · ");
}

module.exports = {
  DISPLAY_LABEL,
  LINE_TITLES,
  displayLineTitle,
  displayDataLabel,
  displaySignalMeta,
  formatEt,
  formatAge,
};
