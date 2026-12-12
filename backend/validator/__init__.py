"""MNQ Intelligence Agent A8 — Independent Validation (component).

READ-ONLY and INDEPENDENT by construction. This package imports
nothing from the agents it validates (A2–A7, A9) or from any bridge,
server, pipeline, or execution module — only the Python standard
library and itself. The one piece of shared mathematics it needs,
ESTIMATOR_CLOSE_POSITION_V1, is RE-IMPLEMENTED here from the
interface contract's text (Footprint/VolCandle Interface Contract,
2026-12-08, §3.5), never imported: A8's checks are worth something
precisely because they do not reuse the checked agents' code
(eight-agent spec §A4, A8 — independent reasoning rule).

It consumes plain dicts — source bars and A3-envelope agent records —
and emits A3-envelope verdict records only. It cannot write to the
paper bridge, place or modify an order, set a flag, or mutate a
record it validates; there is no code path here that could. See
``validator.py``.
"""
