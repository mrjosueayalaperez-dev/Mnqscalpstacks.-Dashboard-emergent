"""Controlled paper-testing session runner (Protocol v1.2 design).

Implements the session-harness design note
(``~/workspace/phase2/docs/SESSION-HARNESS-DESIGN-2026-11-21.md``):
a hash-gated, fixture-driven runner for the Controlled Paper-Testing
Protocol's scenario packs. The runner reads every input value and
every expectation from the fingerprinted fixture specification at
run time; it contains no copy of any fixture value.

Building this runner does NOT activate the protocol and does NOT
authorize any session. Sessions remain UNAUTHORIZED until the
founder's activation decision (protocol section 10).
"""
