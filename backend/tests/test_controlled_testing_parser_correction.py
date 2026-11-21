"""Parser correction tests — the CT-1-0001 P1-S3 discrepancy round.

Diagnosis (~/workspace/phase2/docs/P1S3-DISCREPANCY-DIAGNOSIS-2026-11-21.md,
determination B): the fixtures parser's money grammar accepted only
the ASCII hyphen-minus; fixtures v1.2 state P1-S3's realized with the
Unicode minus U+2212; the realized extractor slid past the
unparseable stated value and substituted the step's cumulative
+$150.50, producing the session's two discrepancies.

These tests pin the correction:
- U+2212 negative money parses to the correct negative value.
- A stated-but-unparseable realized value raises FixtureParseError —
  it never substitutes a later field's value, and is never silently
  dropped.
- The cumulative extractor is hardened the same way (including the
  latent negative-cumulative gap).
- Real-document regression (parse-only): fixtures v1.2 now extract
  P1-S3 realized as -150.5, and every other step's extracted
  expectations are identical to the pre-correction extraction table
  captured from the parser at tip d8eeb2e before this round.
"""

import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("MONGO_URL", "mongodb://localhost:1")

from controlled_testing import fixtures as fx  # noqa: E402

MINUS = "−"  # U+2212 MINUS SIGN, as typeset in the frozen fixtures


# ---------------------------------------------------------------------------
# Unit level — the money grammar
# ---------------------------------------------------------------------------

def test_money_grammar_accepts_unicode_minus():
    assert re.fullmatch(fx._MONEY, f"{MINUS}$150.50")
    assert fx._money(f"{MINUS}$150.50") == -150.5
    # ASCII forms keep their exact prior meaning.
    assert fx._money("-$150.50") == -150.5
    assert fx._money("+$150.50") == 150.5
    assert fx._money("$1,234.56") == 1234.56


def test_realized_in_reads_unicode_minus_negative():
    # The P1-S3 shape, verbatim in structure: negative realized in
    # U+2212 typography, distinct positive cumulative on the same line.
    line = ("Expected closure: bracket stop-loss at the recorded stop "
            "20275.25, exactly as recorded, never widened; realized "
            f"(20200.00 {MINUS} 20275.25) × $2.00 = "
            f"**{MINUS}$150.50**; final cumulative **+$150.50**.")
    assert fx._realized_in(line) == [-150.5]


def test_realized_in_unparseable_stated_value_raises_not_substitutes():
    # $150.5 (one decimal) is a stated money value the grammar cannot
    # parse. Before the correction the scan slid forward and returned
    # the cumulative +150.50 as the "realized" expectation.
    line = ("Expected closure: bracket stop-loss; realized "
            "**$150.5**; final cumulative **+$150.50**.")
    with pytest.raises(fx.FixtureParseError):
        fx._realized_in(line)


def test_realized_in_unparseable_stated_value_raises_not_drops():
    # No parseable value follows: the expectation must not silently
    # disappear either.
    line = "Expected closure: bracket stop-loss; realized **$150.5**."
    with pytest.raises(fx.FixtureParseError):
        fx._realized_in(line)


def test_realized_in_absent_value_still_absent():
    # Absent is not unparseable: a "realized" mention with no money
    # token at all contributes nothing and raises nothing.
    assert fx._realized_in("No realized P&L is expected here.") == []


# ---------------------------------------------------------------------------
# Document level — scratch fixtures in the frozen grammar
# ---------------------------------------------------------------------------

SCRATCH_HEAD = """# Controlled Paper-Testing Fixtures — FIXTURE SPECIFICATION v0.1 (SCRATCH)

## F.0 Constants and conventions

| Constant | Value |
|---|---|
| B paper risk cap | $200.00 |
| Declared simulated session date | **Monday, November 23, 2026** |

```json
{"schema_version": "1.0", "instrument": "MNQ"}
```

---

## F.9 Pack 9 — SCRATCH PARSER-CORRECTION PACK

Preamble line.

"""


def _scratch_doc(step_block: str) -> str:
    return SCRATCH_HEAD + step_block + "\n"


def test_scratch_step_unicode_minus_realized_and_cumulative():
    doc = _scratch_doc(
        "**P9-S1 — SHORT to stop.**\n"
        "Expected closure: bracket stop-loss at 20275.25; realized "
        f"(20200.00 {MINUS} 20275.25) × $2.00 = "
        f"**{MINUS}$150.50**; final cumulative **+$150.50**.\n")
    spec = fx.parse_fixtures(doc)
    step = spec.packs[9].steps[0]
    assert step.realized == [-150.5]
    assert step.cumulative_after == 150.5


def test_scratch_step_negative_cumulative_parses():
    # The latent gap named in the diagnosis: the cumulative extractor
    # shared the ASCII-only pattern. No v1.2 step states a negative
    # cumulative, but the grammar now reads one correctly.
    doc = _scratch_doc(
        "**P9-S1 — SHORT stopped, cumulative negative.**\n"
        f"Expected closure: realized **{MINUS}$150.50**; "
        f"final cumulative **{MINUS}$150.50**.\n")
    spec = fx.parse_fixtures(doc)
    step = spec.packs[9].steps[0]
    assert step.realized == [-150.5]
    assert step.cumulative_after == -150.5


def test_scratch_step_unparseable_cumulative_unchanged_raises():
    doc = _scratch_doc(
        "**P9-S1 — rejection, cumulative stated unparseably.**\n"
        "Expected: rejection reason `RISK_CAP_EXCEEDED`; "
        "cumulative unchanged ($150.5).\n")
    with pytest.raises(fx.FixtureParseError):
        fx.parse_fixtures(doc)


def test_scratch_step_unparseable_realized_raises_through_parse():
    doc = _scratch_doc(
        "**P9-S1 — stop-loss, realized stated unparseably.**\n"
        "Expected closure: bracket stop-loss; realized **$150.5**; "
        "final cumulative **+$150.50**.\n")
    with pytest.raises(fx.FixtureParseError):
        fx.parse_fixtures(doc)


# ---------------------------------------------------------------------------
# Real-document regression — parse-only, no bridges, no sessions.
#
# The expected table below is the PRE-CORRECTION extraction, captured
# from the parser at tip d8eeb2e against the fingerprinted fixtures
# v1.2 (SHA-256 d513fc4d052bd031816a53c4d439dac419251e8a28d230f5f5b
# 41208c7230621) before any edit in this round — with the single
# P1-S3 correction applied (realized +150.5 -> -150.5, step level and
# closing-op level). Every other value must match it exactly.
# ---------------------------------------------------------------------------

# step_id -> (step realized, cumulative_after, per-op close realized)
EXPECTED_TABLE = {
    "P1-S1": ([150.5], 150.5, [[], [], [150.5]]),
    "P1-S2": ([150.5], 301.0, [None, [], [150.5]]),
    "P1-S3": ([-150.5], 150.5, [None, [], [-150.5]]),
    "P2-S1": ([], None, [[]]),
    "P2-S2": ([195.0], 195.0, [[195.0]]),
    "P2-S3": ([], 195.0, [[]]),
    "P2-S4": ([], None, [[]]),
    "P2-S5": ([], None, [[]]),
    "P2-S6": ([], None, [[]]),
    "P2-S7": ([], None, [[]]),
    "P2-S8": ([], None, [None]),
    "P3-S1": ([20.0], 20.0, [[], [], [], [20.0]]),
    "P3-S2": ([20.0], 40.0, [None, [], [], [20.0]]),
    "P3-S3": ([20.0], 60.0, [None, [], [], [20.0]]),
    "P3-S4": ([20.0], 80.0, [None, [], [], [], [20.0]]),
    "P3-S5": ([0.0], 80.0, [None, [], [0.0]]),
    "P4-S1": ([20.0], 20.0, [[], None, [], [20.0]]),
    "P4-S2": ([20.0, 150.5], 190.5,
              [[], None, [], [20.0], None, None, [150.5]]),
    "P4-S3": ([150.5], 341.0,
              [None, None, [], None, None, None, [150.5]]),
    "P5-S1": ([], None, [[], None, []]),
    "P5-S2": ([150.5], 150.5, [[], [150.5], None]),
    "P5-S3": ([], None, [[], []]),
    "P5-S4": ([], None, []),
}

FIXTURES_V12 = (Path(__file__).resolve().parents[5] / "your_files" /
                "CONTROLLED-PAPER-TESTING-FIXTURES-v1.2.md")


def test_real_document_parse_regression():
    assert FIXTURES_V12.exists(), f"frozen fixtures not found: {FIXTURES_V12}"
    spec = fx.parse_fixtures(FIXTURES_V12.read_text(encoding="utf-8"))
    seen = {}
    for pack_no in sorted(spec.packs):
        for step in spec.packs[pack_no].steps:
            seen[step.step_id] = (
                step.realized,
                step.cumulative_after,
                [op.close_exp.realized if op.close_exp is not None
                 else None for op in step.ops],
            )
    assert len(seen) == 23
    assert seen == EXPECTED_TABLE
    # The headline correction, stated plainly:
    assert seen["P1-S3"][0] == [-150.5]
