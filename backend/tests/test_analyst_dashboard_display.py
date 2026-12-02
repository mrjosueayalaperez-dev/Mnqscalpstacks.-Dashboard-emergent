"""Dashboard display checks — Directive §7 items 21-22 (static
integration checks against the prepared, NOT-yet-wired Analyst panel).

These verify the panel component's source contract: it renders the
Analyst status fields, labels proposals distinctly from simulated
execution, and contains no order-creation path. They do not claim a
browser rendering test.
"""
import os
import re

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
PANEL = os.path.join(ROOT, "frontend", "src", "components", "analyst",
                     "AnalystPanel.js")


def _src():
    with open(PANEL, encoding="utf-8") as fh:
        return fh.read()


def test_panel_exists():
    assert os.path.isfile(PANEL)


def test_panel_shows_analyst_status_fields():  # §7.21
    src = _src()
    for token in ("OBSERVE", "WAIT", "PROPOSE_FOR_REVIEW"):
        assert token in src, token


def test_panel_distinguishes_proposal_from_execution():  # §7.22
    src = _src()
    assert "SIMULATED" in src or "PAPER" in src
    # No order-creation calls in the Analyst panel.
    assert not re.search(r"(place|create|submit)_?order", src, re.I)
    assert "/api/orders" not in src
