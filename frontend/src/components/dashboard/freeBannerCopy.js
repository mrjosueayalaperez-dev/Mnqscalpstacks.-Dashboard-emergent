/**
 * Locked copy for the Free-vs-$30,000 banner at the top of the dashboard
 * landing page (frontend/src/components/dashboard/FreeBanner.js).
 *
 * Every string in this module is lifted VERBATIM from the founder-approved
 * preview Space `dashboard-banner-preview-free-vs-30-000` (the .banner
 * element, the "locked copy" EN/ES cards, and the preview page's futures
 * risk disclosure). Do not edit the wording here without a new founder
 * approval — the node tests in frontend/tests/freeBanner.test.js pin
 * these strings exactly.
 *
 * CommonJS so the node tests load it exactly as the app bundles it
 * (house pattern of frontend/src/components/dashboard/domLadder.js).
 */

const BANNER = {
  ariaLabel: "Free versus thirty thousand dollars comparison banner",
  kicker: "M&Q University · MNQ Scalp Stacks",
  headlineBefore: "They Charge ~$30,000.",
  headlineDash: "—",
  headlineAfter: "We Teach It Free.",
  sub: "The same futures knowledge — theirs behind a license, ours open to every student.",
  them: {
    kicker: "Them · Vincere Portfolios",
    price: "$30,000",
    priceSub: "for one license",
    who: "One person. One seat. Plus platform fees on top.",
    points: [
      "Automated algo suite — the system trades, you watch",
      "Returns shown are hypothetical, backtested results — not live client money",
      "When it stops working, you own a license — not the knowledge",
    ],
  },
  vs: "VS",
  free: {
    kicker: "Us · M&Q University",
    price: "FREE",
    priceSub: "$0 — for every student",
    who: "Open to everyone. No license, no seat limit, no paywall.",
    points: [
      "Learn MNQ futures step by step — ranges, VWAP, EMA, risk first",
      "Paper practice before performance — understand it yourself",
      "Knowledge stays with you for life — in English and Spanish",
    ],
  },
  mottoBefore: "Knowledge is the legacy.",
  mottoAfter: "We don’t chase burning candles.",
  footSub: "Built for 33,699 students — free, accessible, and in our own hands.",
  cta: "Start learning — free",
};

/**
 * The locked bilingual copy, exactly as designed in the preview's
 * "exact words for the live dashboard" section. The dashboard has no
 * language toggle, so FreeBanner renders both blocks, as the preview
 * presents them.
 */
const LOCKED_COPY = {
  en: {
    langLabel: "English · Banner copy",
    headline: "They charge ~$30,000. We teach it free.",
    body: "One license, one person, hypothetical results — that’s the $30,000 offer. M&Q University teaches the same futures knowledge free, to every student: risk first, paper before performance, no profit promises ever.",
    ctaLine: "CTA: Start learning — free · Motto: Knowledge is the legacy.",
  },
  es: {
    langLabel: "Español · Texto del banner",
    headline: "Ellos cobran ~$30,000. Nosotros lo enseñamos gratis.",
    body: "Una licencia, una persona, resultados hipotéticos — esa es la oferta de $30,000. M&Q University enseña el mismo conocimiento de futuros gratis, a cada estudiante: el riesgo primero, práctica en papel antes del rendimiento, sin promesas de ganancias, nunca.",
    ctaLine: "CTA: Empieza a aprender — gratis · Lema: El conocimiento es el legado.",
  },
};

const RISK_DISCLOSURE = {
  label: "Futures risk disclosure:",
  body: "Futures trading involves substantial risk of loss and is not suitable for all investors. Past performance is not indicative of future results. Hypothetical or backtested performance has inherent limitations and does not represent actual trading. M&Q University and MNQ Scalp Stacks provide education only — nothing on this banner or the dashboard is financial advice, a signal to trade live, or a promise of profit.",
};

module.exports = {
  BANNER,
  LOCKED_COPY,
  RISK_DISCLOSURE,
};
