/**
 * EN/ES parity tests for the dashboard status copy (Dec 17, 2026).
 * Run with: node --test frontend/tests/statusCopy.test.js
 * A status honest in English must be equally honest in Spanish:
 * same keys, paper/delayed/supporting labels present in both.
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');

const { STATUS_COPY, parityGaps } = require('../src/lib/statusCopy');

describe('statusCopy EN/ES parity', () => {
  it('has identical keys in both languages', () => {
    assert.deepEqual(parityGaps(), []);
  });

  it('never softens paper/supporting labels in either language', () => {
    assert.match(STATUS_COPY.en.paperOnly, /PAPER ONLY/);
    assert.match(STATUS_COPY.es.paperOnly, /SOLO PAPER/);
    assert.match(STATUS_COPY.en.supportingOnly, /never trade permission/);
    assert.match(STATUS_COPY.es.supportingOnly, /nunca permiso para operar/);
  });

  it('carries the Strategy B paper limits + risk line in both', () => {
    for (const lang of ['en', 'es']) {
      assert.match(STATUS_COPY[lang].riskLine, /1 MNQ/);
      assert.match(STATUS_COPY[lang].riskLine, /\$369/);
      assert.match(STATUS_COPY[lang].riskLine, /\$300/);
    }
  });

  it('labels DOM estimated and performance honest in both', () => {
    assert.match(STATUS_COPY.en.domEstimated, /ESTIMATED tape, not true depth/);
    assert.match(STATUS_COPY.es.domEstimated, /ESTIMADA, no profundidad real/);
    assert.match(STATUS_COPY.en.performanceHonest, /never presented as real/);
    assert.match(STATUS_COPY.es.performanceHonest, /nunca se presenta como real/);
    assert.match(STATUS_COPY.en.agentContextTitle, /A1 Director/);
    assert.match(STATUS_COPY.es.agentContextTitle, /A1 Director/);
  });

  it('has no empty strings', () => {
    for (const lang of ['en', 'es']) {
      for (const [key, value] of Object.entries(STATUS_COPY[lang])) {
        assert.ok(typeof value === 'string' && value.trim().length > 0,
          `${lang}.${key} must be a non-empty string`);
      }
    }
  });
});
