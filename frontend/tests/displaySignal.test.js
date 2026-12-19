/**
 * Display-only punch labeling tests (Dec 19, 2026).
 * Run: node --test frontend/tests/displaySignal.test.js
 *
 * Pins: ENTRY/STOP/TP1/TP2 punch lines from GET /api/signals are
 * labeled DISPLAY-ONLY / NOT A JOURNAL TRADE (EN+ES) with the API's
 * data_label/is_test/source/status/created_at, on both the SIGNAL
 * charts and the ExecutionPanel signal card. The punch is not a
 * Strategy B journal trade (single journal target, no TP1/TP2).
 */
const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {
  DISPLAY_LABEL,
  displayLineTitle,
  displayDataLabel,
  displaySignalMeta,
} = require("../src/components/dashboard/displaySignal");

const NOW = Date.parse("2026-12-19T11:24:00Z"); // 06:24 ET

describe("display-only punch labeling", () => {
  it("label is unambiguous EN and ES", () => {
    assert.equal(DISPLAY_LABEL.en, "DISPLAY-ONLY · NOT A JOURNAL TRADE");
    assert.equal(DISPLAY_LABEL.es, "SOLO VISUAL · NO EJECUTADO EN DIARIO");
  });

  it("every price line title carries (DISPLAY)", () => {
    const active = { side: "long", status: "active" };
    assert.equal(displayLineTitle("entry_price", active), "ENTRY LONG (DISPLAY)");
    assert.equal(displayLineTitle("stop_loss", active), "STOP (DISPLAY)");
    assert.equal(displayLineTitle("tp1", active), "TP1 (DISPLAY)");
    assert.equal(displayLineTitle("tp2", active), "TP2 (DISPLAY)");
    const last = { side: "short", status: "expired" };
    assert.equal(displayLineTitle("entry_price", last), "ENTRY SHORT (DISPLAY·LAST)");
    assert.equal(displayLineTitle("tp2", last), "TP2 (DISPLAY·LAST)");
  });

  it("data label honors is_test / source / data_label, defaults PAPER", () => {
    assert.equal(displayDataLabel({ is_test: true, data_label: "DEMO" }), "PAPER TEST");
    assert.equal(displayDataLabel({ source: "test" }), "PAPER TEST");
    assert.equal(displayDataLabel({ data_label: "DEMO" }), "DEMO");
    assert.equal(displayDataLabel({ data_label: "PAPER" }), "PAPER");
    assert.equal(displayDataLabel({}), "PAPER");
  });

  it("meta shows label, source, status, ET time and age", () => {
    const meta = displaySignalMeta(
      {
        is_test: true,
        source: "test",
        status: "expired",
        created_at: "2026-12-19T11:12:00Z",
      },
      NOW
    );
    assert.match(meta, /^PAPER TEST · src:test · LAST · EXPIRED · Dec 19, 06:12 ET \(12m ago\)$/);
    const active = displaySignalMeta(
      { data_label: "DEMO", source: "webhook", status: "active", created_at: "2026-12-19T11:12:00Z" },
      NOW
    );
    assert.match(active, /^DEMO · src:webhook · ACTIVE · /);
    assert.match(displaySignalMeta({ status: "active" }, NOW), /time unknown/);
  });

  it("SIGNAL chart and ExecutionPanel render the label", () => {
    const chart = fs.readFileSync(
      path.join(__dirname, "../src/components/dashboard/SignalChart.js"),
      "utf8"
    );
    assert.match(chart, /display-only-badge/);
    assert.match(chart, /DISPLAY_LABEL\.en/);
    assert.match(chart, /DISPLAY_LABEL\.es/);
    assert.match(chart, /displayLineTitle\(d\.key, signal\)/);
    assert.match(chart, /displaySignalMeta\(signal\)/);
    const panel = fs.readFileSync(
      path.join(__dirname, "../src/components/dashboard/ExecutionPanel.js"),
      "utf8"
    );
    assert.match(panel, /signal-display-only-label/);
    assert.match(panel, /ENTRY \(DISPLAY\)/);
    assert.match(panel, /TP1 \(DISPLAY\)/);
    assert.match(panel, /TP2 \(DISPLAY\)/);
    assert.match(panel, /displaySignalMeta\(signal\)/);
  });
});
