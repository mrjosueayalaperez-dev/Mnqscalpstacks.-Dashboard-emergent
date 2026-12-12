"""MNQ Intelligence Agent A4 — Footprint & Delta Intelligence.

OBSERVE-AND-RECORD ONLY. This package computes footprint/delta
evidence records from 1-minute bars (SPEC §A4) in the shared evidence
envelope (SPEC §A3, as fixed by the Footprint/VolCandle interface
contract, Dec 8, 2026) and persists them to its own append-only store.

It imports nothing from the paper bridge, the server, or any execution
path; it writes nothing to the paper bridge or its journal; and no
record it emits grants trade permission — footprint evidence is
corroborating, never sufficient alone (SPEC §A4; contract §7).
"""
