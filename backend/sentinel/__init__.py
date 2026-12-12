"""MNQ Intelligence Agent 9 — Risk & Execution Sentinel (prototype).

READ-ONLY by construction. This package imports nothing from the
paper bridge, the server, or any execution path; it consumes plain
dict snapshots shaped like the bridge's own read surfaces
(``GET /api/paper-bridge/status`` and ``GET /api/paper-bridge/journal``)
and emits structured evidence records only. It cannot authorize a
trade, write to the bridge, or override a deterministic safeguard —
there is no code path here that could. See ``sentinel.py``.
"""
