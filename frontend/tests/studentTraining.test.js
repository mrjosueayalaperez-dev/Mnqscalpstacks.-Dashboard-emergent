/**
 * Student isolation tests (PR B, Dec 19, 2026).
 * Run: node --test frontend/tests/studentTraining.test.js
 *
 * Pins: only role=admin is the operator; students/unknown roles fail
 * closed away from operator controls; EN/ES training copy states the
 * isolation wall and the $369/$600 caps; CTA points at the live
 * University Training Mode.
 */
const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {
  TRAINING_MODE_URL,
  isOperator,
  isStudent,
  canSeeOperatorControls,
  trainingCopy,
} = require("../src/components/dashboard/studentTrainingLogic");

describe("student isolation role gate", () => {
  it("only admin is the operator", () => {
    assert.equal(isOperator({ role: "admin" }), true);
    assert.equal(canSeeOperatorControls({ role: "admin" }), true);
  });

  it("students and unknown roles fail closed", () => {
    for (const u of [{ role: "user" }, { role: "student" }, {}, null, undefined, false]) {
      assert.equal(isOperator(u), false);
      assert.equal(canSeeOperatorControls(u), false);
    }
    assert.equal(isStudent({ role: "user" }), true);
    assert.equal(isStudent({ role: "admin" }), false);
    assert.equal(isStudent(null), false);
  });

  it("copy states the wall and founder caps in EN and ES", () => {
    const en = trainingCopy("en");
    const es = trainingCopy("es");
    assert.match(en.isolated, /cannot arm, flatten, or kill/);
    assert.match(es.isolated, /no puede armar/);
    assert.match(en.limits, /\$369/);
    assert.match(en.limits, /\$600/);
    assert.match(es.limits, /\$369/);
    assert.match(en.badge, /SIMULATED/);
    assert.match(es.badge, /SIMULADO/);
    assert.match(en.ctaBody, /no profit promises/);
    assert.match(es.ctaBody, /sin promesas de ganancias/);
  });

  it("CTA targets live University Training Mode", () => {
    assert.equal(
      TRAINING_MODE_URL,
      "https://mrjosueayalaperez-dev.github.io/Mnqscalpstacks.-UNIVERSITY/training-mode.html"
    );
  });

  it("student panel talks only to /training/*, never operator endpoints", () => {
    const src = fs.readFileSync(
      path.join(__dirname, "../src/components/dashboard/StudentTrainingPanel.js"),
      "utf8"
    );
    assert.match(src, /\/training\/me/);
    // Canonical ledger path must match the backend route
    // (GET /api/training/ledger); /training/me/ledger is only a
    // backend alias, never what the frontend calls.
    assert.match(src, /\/training\/ledger\?limit=10/);
    assert.doesNotMatch(src, /training\/me\/ledger/);
    assert.match(src, /\/training\/order/);
    assert.doesNotMatch(src, /operator\/(order|control)|signals\/kill-switch|risk-approval/);
  });

  it("ExecutionPanel and Dashboard enforce the gate in source", () => {
    const exec = fs.readFileSync(
      path.join(__dirname, "../src/components/dashboard/ExecutionPanel.js"),
      "utf8"
    );
    assert.match(exec, /canSeeOperatorControls/);
    assert.match(exec, /execution-panel-operator-only/);
    const dash = fs.readFileSync(
      path.join(__dirname, "../src/pages/Dashboard.js"),
      "utf8"
    );
    assert.match(dash, /StudentTrainingPanel/);
    assert.match(dash, /isOperator\(user\)/);
    assert.match(dash, /training-mode-cta/);
    const sig = fs.readFileSync(
      path.join(__dirname, "../src/components/SignalDashboard.js"),
      "utf8"
    );
    assert.match(sig, /canSeeOperatorControls/);
  });
});
