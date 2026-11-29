# Analyst overlay — provenance and deployment requirement

`app/analyst_signals.py` in this tree is a **vendored copy** of the founder-ruled
Analyst consumer file from the M&Q AI Command Dashboard tree
(`app/analyst_signals.py`, command tip `026da5c0`).

- SHA-256: `cc1f417e3af3aaf5be3805a77124bd7a5b9e7f8a7723e4ea8daca21be9d3b7ac`
- Ruled by the founder Nov 27, 2026 ("Use the corrected Analyst file").

## Why it is here

`backend/paper_bridge.py::load_analyst_signals()` loads
`<command_tree>/app/analyst_signals.py`, where `command_tree` is the
`MQ_COMMAND_TREE` environment variable (falling back to a local-dev sibling
path that does not exist on a deployed host). The `PaperBridge` constructor
calls this loader when no Analyst module is injected, so **if the file cannot
be loaded, the PaperBridge constructor raises `FileNotFoundError` and the
bridge — including its status surface — is unavailable.** It is a
deployment-critical runtime dependency.

## Deployment requirement

In the deployed layout, set:

```
MQ_COMMAND_TREE=<dashboard repo root>
```

so the loader resolves `<repo root>/app/analyst_signals.py` — this file.
Verify the deployed copy's SHA-256 still equals the fingerprint above after
any deployment step; a drifted Analyst file is a different ruling than the
founder's.

This overlay is a single, separately strike-able commit on the final-tree
candidate branch. Removing it returns the tree to relying on an external
command tree at `MQ_COMMAND_TREE`.
