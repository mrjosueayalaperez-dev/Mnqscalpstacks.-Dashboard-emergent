/**
 * Unit tests for the DOM side panel copy/markers
 * (frontend/src/components/dashboard/domPanelCopy.js) plus wiring
 * assertions for the founder's Dec 19, 2026 ask: DOM in the blue
 * chart-mode list AND an always-visible DomPanel beside the chart.
 * Run with: node --test frontend/tests/domPanel.test.js
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { DOM_PANEL_COPY, positionMarkers } = require('../src/components/dashboard/domPanelCopy');

const read = (rel) => fs.readFileSync(path.join(__dirname, '..', rel), 'utf8');

describe('DOM panel honesty copy EN/ES', () => {
  it('EN title says ESTIMATED TAPE — NOT TRUE DEPTH', () => {
    assert.match(DOM_PANEL_COPY.en.title, /ESTIMATED TAPE/);
    assert.match(DOM_PANEL_COPY.en.title, /NOT TRUE DEPTH/);
  });

  it('ES title says CINTA ESTIMADA — NO PROFUNDIDAD REAL', () => {
    assert.match(DOM_PANEL_COPY.es.title, /CINTA ESTIMADA/);
    assert.match(DOM_PANEL_COPY.es.title, /NO PROFUNDIDAD REAL/);
  });

  it('both languages: supporting-only, no trade permission', () => {
    assert.match(DOM_PANEL_COPY.en.supporting, /Supporting context only/);
    assert.match(DOM_PANEL_COPY.en.supporting, /no trade permission/);
    assert.match(DOM_PANEL_COPY.es.supporting, /Solo contexto de apoyo/);
    assert.match(DOM_PANEL_COPY.es.supporting, /sin permiso para operar/);
  });

  it('neither language claims true depth / Level 2 as present', () => {
    for (const lang of ['en', 'es']) {
      const all = Object.values(DOM_PANEL_COPY[lang]).join(' ')
        .replace(/NOT TRUE DEPTH/gi, '').replace(/NO PROFUNDIDAD REAL/gi, '');
      assert.doesNotMatch(all, /true depth|profundidad real/i);
      assert.doesNotMatch(all, /live order book|libro de órdenes en vivo/i);
    }
  });
});

describe('positionMarkers (entry/TP/SL chips)', () => {
  it('flat / missing position -> no markers', () => {
    assert.deepEqual(positionMarkers(null), []);
    assert.deepEqual(positionMarkers({}), []);
    assert.deepEqual(positionMarkers({ side: null, qty: 0, avg_entry: 0 }), []);
  });

  it('open position -> entry, TP, SL in order', () => {
    const m = positionMarkers({
      side: 'LONG', qty: 1, avg_entry: 28089.01, tp_price: 28150.5, sl_price: 28050.25,
    });
    assert.deepEqual(m.map((x) => x.key), ['entry', 'takeProfit', 'stopLoss']);
    assert.equal(m[0].price, 28089.01);
  });

  it('missing/invalid prices are omitted, never invented', () => {
    const m = positionMarkers({ side: 'SHORT', qty: 1, avg_entry: 28100, tp_price: null, sl_price: 0 });
    assert.deepEqual(m.map((x) => x.key), ['entry']);
  });
});

describe('wiring: blue list + beside-chart panel', () => {
  it('ChartModeSwitcher list is Standard/Footprint/Delta/Volume Profile/DOM', () => {
    const src = read('src/components/dashboard/ChartModeSwitcher.js');
    const ids = [...src.matchAll(/id: "([a-z_]+)", label:/g)].map((m) => m[1]);
    assert.deepEqual(ids, ['standard', 'footprint', 'delta', 'volume_profile', 'dom']);
    assert.match(src, /data-testid=\{`chart-mode-\$\{m\.id\}`\}/);
  });

  it('Dashboard renders DomPanel beside the chart (9+3 desktop)', () => {
    const src = read('src/pages/Dashboard.js');
    assert.match(src, /import DomPanel/);
    assert.match(src, /<DomPanel \/>/);
    assert.match(src, /lg:col-span-9/);
  });

  it('DomPanel is collapsible, EN/ES persisted, with dom-panel testid', () => {
    const src = read('src/components/dashboard/DomPanel.js');
    assert.match(src, /data-testid="dom-panel"/);
    assert.match(src, /aria-expanded=\{open\}/);
    assert.match(src, /mqDomLang/);
    assert.match(src, /paper-bridge\/status/);
  });
});
