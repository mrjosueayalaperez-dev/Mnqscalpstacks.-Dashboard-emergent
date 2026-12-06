/**
 * Copy-integrity + mount tests for the Free-vs-$30,000 banner
 * (frontend/src/components/dashboard/FreeBanner.js +
 *  frontend/src/components/dashboard/freeBannerCopy.js).
 * Run with: node --test frontend/tests/freeBanner.test.js
 * No dependencies beyond Node builtins.
 *
 * The expected strings below are the founder-approved locked copy from
 * the preview Space `dashboard-banner-preview-free-vs-30-000` (banner
 * element, locked EN/ES copy cards, and the futures risk disclosure),
 * transcribed from that Space's rendered audit text. They pin the copy
 * so any future wording drift fails loudly instead of shipping quietly.
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const { BANNER, LOCKED_COPY, RISK_DISCLOSURE } = require('../src/components/dashboard/freeBannerCopy');

describe('BANNER copy — verbatim from the approved preview', () => {
  it('headline band strings', () => {
    assert.equal(BANNER.ariaLabel, 'Free versus thirty thousand dollars comparison banner');
    assert.equal(BANNER.kicker, 'M&Q University · MNQ Scalp Stacks');
    assert.equal(BANNER.headlineBefore, 'They Charge ~$30,000.');
    assert.equal(BANNER.headlineDash, '—');
    assert.equal(BANNER.headlineAfter, 'We Teach It Free.');
    assert.equal(
      `${BANNER.headlineBefore} ${BANNER.headlineDash} ${BANNER.headlineAfter}`,
      'They Charge ~$30,000. — We Teach It Free.'
    );
    assert.equal(
      BANNER.sub,
      'The same futures knowledge — theirs behind a license, ours open to every student.'
    );
  });

  it('Them · Vincere Portfolios side', () => {
    assert.equal(BANNER.them.kicker, 'Them · Vincere Portfolios');
    assert.equal(BANNER.them.price, '$30,000');
    assert.equal(BANNER.them.priceSub, 'for one license');
    assert.equal(BANNER.them.who, 'One person. One seat. Plus platform fees on top.');
    assert.deepEqual(BANNER.them.points, [
      'Automated algo suite — the system trades, you watch',
      'Returns shown are hypothetical, backtested results — not live client money',
      'When it stops working, you own a license — not the knowledge',
    ]);
  });

  it('VS medallion and Us · M&Q University side', () => {
    assert.equal(BANNER.vs, 'VS');
    assert.equal(BANNER.free.kicker, 'Us · M&Q University');
    assert.equal(BANNER.free.price, 'FREE');
    assert.equal(BANNER.free.priceSub, '$0 — for every student');
    assert.equal(BANNER.free.who, 'Open to everyone. No license, no seat limit, no paywall.');
    assert.deepEqual(BANNER.free.points, [
      'Learn MNQ futures step by step — ranges, VWAP, EMA, risk first',
      'Paper practice before performance — understand it yourself',
      'Knowledge stays with you for life — in English and Spanish',
    ]);
  });

  it('motto foot and CTA', () => {
    assert.equal(BANNER.mottoBefore, 'Knowledge is the legacy.');
    assert.equal(BANNER.mottoAfter, 'We don’t chase burning candles.');
    assert.equal(BANNER.footSub, 'Built for 33,699 students — free, accessible, and in our own hands.');
    assert.equal(BANNER.cta, 'Start learning — free');
  });
});

describe('LOCKED_COPY — the exact words for the live dashboard, EN + ES', () => {
  it('English block', () => {
    assert.equal(LOCKED_COPY.en.langLabel, 'English · Banner copy');
    assert.equal(LOCKED_COPY.en.headline, 'They charge ~$30,000. We teach it free.');
    assert.equal(
      LOCKED_COPY.en.body,
      'One license, one person, hypothetical results — that’s the $30,000 offer. M&Q University teaches the same futures knowledge free, to every student: risk first, paper before performance, no profit promises ever.'
    );
    assert.equal(LOCKED_COPY.en.ctaLine, 'CTA: Start learning — free · Motto: Knowledge is the legacy.');
  });

  it('Spanish block', () => {
    assert.equal(LOCKED_COPY.es.langLabel, 'Español · Texto del banner');
    assert.equal(LOCKED_COPY.es.headline, 'Ellos cobran ~$30,000. Nosotros lo enseñamos gratis.');
    assert.equal(
      LOCKED_COPY.es.body,
      'Una licencia, una persona, resultados hipotéticos — esa es la oferta de $30,000. M&Q University enseña el mismo conocimiento de futuros gratis, a cada estudiante: el riesgo primero, práctica en papel antes del rendimiento, sin promesas de ganancias, nunca.'
    );
    assert.equal(LOCKED_COPY.es.ctaLine, 'CTA: Empieza a aprender — gratis · Lema: El conocimiento es el legado.');
  });

  it('both languages carry every field (no partial translation ships)', () => {
    for (const lang of ['en', 'es']) {
      for (const field of ['langLabel', 'headline', 'body', 'ctaLine']) {
        assert.equal(typeof LOCKED_COPY[lang][field], 'string', `${lang}.${field} must be a string`);
        assert.ok(LOCKED_COPY[lang][field].length > 0, `${lang}.${field} must be non-empty`);
      }
    }
  });
});

describe('RISK_DISCLOSURE — full futures risk disclosure, small print', () => {
  it('matches the approved disclosure verbatim', () => {
    assert.equal(RISK_DISCLOSURE.label, 'Futures risk disclosure:');
    assert.equal(
      RISK_DISCLOSURE.body,
      'Futures trading involves substantial risk of loss and is not suitable for all investors. Past performance is not indicative of future results. Hypothetical or backtested performance has inherent limitations and does not represent actual trading. M&Q University and MNQ Scalp Stacks provide education only — nothing on this banner or the dashboard is financial advice, a signal to trade live, or a promise of profit.'
    );
  });

  it('carries the required honesty markers', () => {
    const text = `${RISK_DISCLOSURE.label} ${RISK_DISCLOSURE.body}`;
    assert.ok(text.includes('substantial risk of loss'));
    assert.ok(text.includes('does not represent actual trading'));
    assert.ok(text.includes('education only'));
    assert.ok(text.includes('nothing on this banner or the dashboard is financial advice'));
    assert.ok(text.includes('or a promise of profit'));
  });
});

describe('rendering + mount integrity', () => {
  const componentSrc = fs.readFileSync(
    path.join(__dirname, '../src/components/dashboard/FreeBanner.js'),
    'utf8'
  );
  const dashboardSrc = fs.readFileSync(path.join(__dirname, '../src/pages/Dashboard.js'), 'utf8');

  it('component renders from the copy module (no forked wording)', () => {
    assert.ok(componentSrc.includes('from "./freeBannerCopy"'));
    assert.ok(componentSrc.includes('data-testid="free-banner"'));
    assert.ok(componentSrc.includes('BANNER.headlineBefore'));
    assert.ok(componentSrc.includes('LOCKED_COPY.en'));
    assert.ok(componentSrc.includes('LOCKED_COPY.es'));
    assert.ok(componentSrc.includes('RISK_DISCLOSURE.body'));
    // The component must not hardcode a divergent headline of its own.
    assert.ok(!componentSrc.includes('They Charge ~$30,000. — We Teach It Free.</h3>'));
  });

  it('Dashboard mounts the banner above the execution strip and the chart', () => {
    assert.ok(dashboardSrc.includes('import FreeBanner from "@/components/dashboard/FreeBanner";'));
    const bannerAt = dashboardSrc.indexOf('<FreeBanner />');
    const execAt = dashboardSrc.indexOf('id="exec-top"');
    const chartAt = dashboardSrc.indexOf('id="chart-section"');
    assert.ok(bannerAt > -1, 'FreeBanner must be rendered in Dashboard');
    assert.ok(execAt > -1 && chartAt > -1, 'landmark sections must exist');
    assert.ok(bannerAt < execAt, 'banner sits above the execution strip');
    assert.ok(bannerAt < chartAt, 'banner sits above the chart area');
  });
});
