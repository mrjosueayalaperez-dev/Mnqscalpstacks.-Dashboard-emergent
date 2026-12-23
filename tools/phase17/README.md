# Phase XVII-B — Unified intelligence acceptance and independent audit

MNQ Scalp Stacks SO LLC | December 23, 2026
PAPER ONLY · OFFLINE · No broker, deployment, order, risk/strategy change, AI key, or live registration.

## Current repository state (verified)
Dashboard main PR #138, commit 311c940ccf680e2ba85af4a552e1f893e4670c97: Moose merged the Phase XVII aggregation panel and supplied-evidence module. The PR itself documents Phases XIII–XVI as not merged/verified, no backend snapshot/engine/mission/paper-result wiring, and pending Sim101/device/independent acceptance. Connect main 5001b34c441ea5536fa36674dd33eec0561e46e9, PR #17: 9/9 signed reports reported, 0 LIVE_CONNECTED, NOT_100. No remote changes made for XVII-B. This is a separate local tool, not a replacement for Moose's panel.

## Built and run
- One local acceptance command feeds a saved historical snapshot into the **actual Phase XIII reliability and Phase XIV evidence adapters**, then two independent Phase XV instrument/contract replay paths, dedicated SQLite memory, and Phase XVI digest-only knowledge plan. It checks prior phase public trust pins, source/evidence file SHA256, exact regenerated journal digest, same session window, unique instrument and source digest, explicit synthetic/historical mode, paper and agent authority boundary.
- Original export byte hashes are checked; this is NOT an original market-source content parser, proof that normalized bars correspond to the original export, or independent verification of exchange provenance. Reviewer must reconcile original files and independent Sim101 evidence. Historical diagnostic check time = recorded capture timestamp, not a live status.
- Reopen memory and repeat both replays to verify idempotence; acceptance.json is completion marker. New output directory only. Separate database; no existing trading or production DB. A failed run may leave partial files, never treat them as a completed report. Input directory and output are separate. No network requests. No current market claim, automatic approval, release, Connect send, lesson publication or trade.
- Optional preexisting signed reviews permitted only in operator-supplied historical mode. Relies on Phase XV signatures/eligibility and Phase XVI fixed pins. No signatures generated. Phase XVI separate founder authorization and source freshness checks remain required. Synthetic run cannot ingest reviews or produce knowledge proposals.
- A separate PR #138 adversarial audit checks the actual merged module. These probes express independent stricter evidence/authority acceptance requirements. 13 gaps found; 3 controls satisfied. Fail means not yet ready for trusted evidence ingestion, not a claim that a live order was placed. No PASS for independent production validation.

## Prerequisites
Install previous XIII–XVI handoffs in a clean authorized feature branch after reconciling against PR #138. Do not overwrite Moose's Phase XVII code or reset existing feature work. Use previous handoff runbooks. Python 3.12, existing cryptography dependency, Node 24. Put the three actual locally trusted public pin files in a controlled location; no signing material needed. The archive includes no private keys, production information, actual pin files, or external repo source copies.

Set DASHBOARD to authorized checkout, PACKAGE to this extracted package, ISSUED/TRUSTED to Connect existing public JSONs, REVIEW_PINS to separately approved Phase XV reviewer pins matching Connect. Output path must be new, outside input directory.

```sh
MNQ_DASHBOARD_ROOT="$DASHBOARD" python -m unittest discover -s "$PACKAGE/tests" -v
python "$PACKAGE/tools/phase17_acceptance.py" \
  --input "$PACKAGE/fixture-input" --out "$PWD/phase17-fixture-result" \
  --dashboard-root "$DASHBOARD" --issued "$ISSUED" --trusted "$TRUSTED" --review-pins "$REVIEW_PINS"
node "$PACKAGE/tools/phase17_pr138_audit.cjs" \
  "$DASHBOARD/frontend/src/components/dashboard/phase17UnifiedOps.js"
```

The included input is explicitly synthetic. To construct another fixture, use tools/create_fixture.py.
For real acceptance, export authentic saved snapshot of six read-only endpoint responses from the same capture (no auth headers or secrets); use matching source timestamps and actual journal rows. The capture helper can generate the Phase XIV evidence packet from a saved snapshot:
```sh
node "$PACKAGE/tools/phase17_capture.cjs" "$DASHBOARD" < snapshot.json > capture.json
```
Compute the canonical SHA256 of capture.json's packet using Phase XV digest function. Prepare each normalized replay bundle in Phase XV schema (same explicit session start/end, different MNQ/ES contract, source original file SHA256, journal_binding.packet_sha256 equal to exact packet digest, original qualification evidence SHA256 per candidate). No inferred candidate, synthetic data or delayed proxy labeled as licensed market export. Copy each original export and candidate evidence to controlled input directory; manifest.json has same shape as included fixture except mode OPERATOR_SUPPLIED_HISTORICAL. Use original bytes and candidate signal ID file mapping. Optional --review paths are external authenticated Phase XV review files; run again to a new output after an independent reviewer checks underlying original records. If no actual inputs, do not claim actual replay.

Run with --input real-directory and a fresh private output. A completed report remains BLOCKED for production; independently verify original source/bars, timing, qualification, market coverage, paper fills, full frontend and app behavior. Do not import unverified results as validated. No automatic connection or changes to strategy.

## Test evidence
- 16 new acceptance runner tests pass (dual market, fixture gates, tamper checks, authority, keys, no overwrite).
- 103 combined frontend tests pass, including 8 from actual PR #138 and 95 earlier integrated frontend tests, in a local constructed tree; not full React build, code checks only.
- 16 independent audit probes on PR #138: 3 PASS, 13 FAIL. Not included in the 119 passing unit test count; exact results in docs/pr138-adversarial-audit.json.
- Synthetic dual-market source: 5 one-minute bars each, 1 candidate per instrument, MNQ recorded late entry, ES recorded rejection rather than missed trade; 19/23 historical checks PASS, 1 FAIL (synthetic/non-live feed), 3 UNKNOWN. Both original fixture byte hashes checked, restart/replay idempotent, zero reviewed proposals. See docs/synthetic-acceptance-report.json and synthetic-knowledge-plan.json.
- No actual historical market exports or signed production reviews supplied; no production merge/deploy, full React build, NinjaTrader account or APK comparison. No independent production PASS. This local runner is separate from existing application source, so no Git write was required.

Knowledge is the Legacy.
