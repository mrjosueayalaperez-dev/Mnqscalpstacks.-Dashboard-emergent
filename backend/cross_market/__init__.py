"""MNQ Intelligence Agent A7 — Cross-Market Intelligence.

CONTEXT ONLY by construction. This package imports nothing from the
paper bridge, the server, or any execution path; it consumes plain
dict bar lists shaped like the market feed's own bar shape
(``market_feed._build_bars``: ``{time, open, high, low, close,
volume}``) and emits A3-envelope evidence records only. Its divergence
output is a WARNING that can counsel patience or lower confidence —
never a trigger, never a rejection, never an execution input. See
``cross_market.py``.
"""
