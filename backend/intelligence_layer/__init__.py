"""Intelligence layer — Step 2: spec-as-data + Strategy B recognition
engine in shadow mode (Intelligence-Layer Build Plan, Dec 5, 2026, §2B).

The layer's own eyes: a deterministic recognizer that reads a versioned,
machine-readable strategy spec (data, not code constants) and identifies
setups from recorded market bars. In shadow operation it executes
nothing, feeds no gate, and writes only to its own recognition journal —
a store strictly separate from the paper journal.
"""
