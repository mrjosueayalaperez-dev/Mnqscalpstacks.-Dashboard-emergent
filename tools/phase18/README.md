# Phase XVIII — Intelligence Performance & Benchmark Integrity

MNQ Scalp Stacks SO LLC | December 23, 2026
**PAPER ONLY · retrospective engineering benchmark · no trading authority, profit or performance guarantee**

## Repository status and scope
Verified Dashboard main PR #138, 311c940ccf680e2ba85af4a552e1f893e4670c97; Connect PR #17, 5001b34c441ea5536fa36674dd33eec0561e46e9 (zero live-connected). Earlier Phases XIII–XVI and XVII-B handoffs not verified merged/deployed. The Phase XVII-B adversarial audit remains outstanding. Phase XII frontend has a benchmark shell that trusts supplied verified flags; this package implements an independent, strictly evidence-bound local measurement layer rather than duplicating the UI. No remote write or deployment made.

## What is measured (and what is not)
This is a standardized **retrospective decision-trace classification challenge**, not strategy accuracy, forecast accuracy, role-specific DOM/footprint analytics, profit, return, actual filled order, or proof of an agent's overall intelligence. It asks each participant to classify the same recorded paper trace against a reference rubric calculated by Phase XV. The private reference is not part of the challenge JSON. Give role holders the corresponding frozen historical evidence under the controlled blind procedure, not the private reference labels. The reviewer must attest original source reconciliation, cohort completeness, evidence mapping, and the blind rubric procedure; cryptographic signatures alone do not establish the truth of their attestation, blind isolation or actual signing time. No claim of a label being predicted before the market outcome. No real review or real market export was supplied for this build.

- Labels: recorded by deadline, recorded after candidate deadline, recorded after deadline with block history, rejection/hold not missed, qualified candidate with no recorded decision **within an attested complete scope**. All other ambiguous/unqualified findings excluded and counted. No missed trade inferred as a verified economic opportunity. A rejection isn't scored as a missed trade.
- Only completed Phase XVII-B sessions with exact evidence packet/report/finding digests, same MNQ/ES session window and explicit separate contract bindings. Reject mixed synthetic/historical modes, duplicate reports/traces, incomplete journal/market coverage, and overlapping sessions. All eligible rubric traces included. Cannot prove that the supplied session list exhausts all trading sessions; reviewer checks selection/coverage. Raw source bytes were hash-checked in XVII-B, but this tool does not independently parse/reconcile original market exports, reconstruct the original journal or reopen the memory DB. Review the underlying original exports and prior acceptance results, not simply a JSON boolean.
- Exact signed per-role, per-case response; unique case/role pair. One assessment seal from independently pinned Zelator covers the exact challenge and sorted signed response digests. No self-review, fabricated pins, raw asserted actor, extra free text, or alternate authority. Trust files must be locally provisioned and trusted out of band; accepting arbitrary attacker-selected supplied pins breaks trust. Recheck current pins each score. The script never signs production data, issues keys or sends records.
- 15 logical roles shown separately for MNQ and ES, including 11 mapped existing identities. Scout, Guardian, Enforcer, Teacher are not independently scored because they have no mapped issued role keys under Phase XVI. Do not invent identities or turn view presence into an authenticated response.
- Separate eligible, returned, missing, abstained, answered, correct, incorrect, response coverage and answered coverage. Accuracy withheld under 10 actual non-abstaining cases per role/instrument (existing Phase XII threshold adopted); 10 cases is not statistical confidence. Avoid ranking heterogeneous roles by a single task. Repeated errors across >=3 distinct UTC session-start dates and >=5 responses for a label yield investigation-only flags. These are audit thresholds, not C9 approval or permission to publish lessons. Disagreement triggers investigation; no majority vote. Comparison is descriptive only, requires later non-overlapping cohort, full answered coverage, >=10 cases in each cohort, exact matched label counts; does not establish causal learning, statistical significance or operational performance.
- No broker, HTTP transport, automatic strategy/risk modification, auto-adoption, live registration or teaching/publishing. No automatic feeding of Phase XII's existing self-asserted verified flags. A separate human-reviewed integration is required.

## Installation and local run
Install previous XIII–XVI handoffs and Phase XVII-B acceptance tool in authorized checkouts. Python 3.12 + cryptography from existing locks; Node 24 for prior adapter. Do not replace existing key issuance/trust records or merge unrelated changes. Set PACKAGE to extracted directory, DASHBOARD to installed dashboard repo, PHASE17 to extracted independent acceptance package, ISSUED/TRUSTED to current authorized Connect public records.

Reproduce synthetic six-session end-to-end demo (all fixture keys ephemeral and public files named TEST_ONLY; NEVER reuse for real approvals or replace Connect pins):
```sh
export PYTHONPATH="$DASHBOARD/backend"
python "$PACKAGE/tools/make_demo.py" --out ./phase18-fixture-demo \
  --phase17 "$PHASE17" --dashboard-root "$DASHBOARD" --template "$PHASE17/fixture-input"
MNQ_PHASE18_DEMO_ROOT="$PWD/phase18-fixture-demo" \
  python -m unittest discover -s "$PACKAGE/tests" -v
```

For a real historical run, use one or more completed XVII-B output directories with matching original input packets held in controlled archive. Generate a new challenge **after** historical replay is complete; a blind retrospective assessment is not a trading prediction. Use actual current UTC time, not the demo timestamps:
```sh
python "$PACKAGE/tools/phase18_benchmark.py" draft \
  --session /controlled/session1 --session /controlled/session2 \
  --opened-at '<actual timezone-aware UTC time>' --out challenge.json
```
The resulting challenge contains case digests, source references and contract metadata, not answer labels. Use the same fixed assessment for each role. Only existing authorized key holders may sign. Each response has exactly schema = mnq.phase18.response.v1, challenge_id, case_id, role (known mapped role), classification (one of LABELS or ABSTAIN), signed_at (actual timezone-aware time), key_fingerprint (SHA256 raw public key), signature (lowercase hex Ed25519). Canonical message: UTF-8 prefix MNQ-PHASE18-TRACE-RESPONSE-V1 followed by newline, then canonical JSON (sorted keys, comma/colon separators, ensure_ascii=False, no NaN) of all fields except signature. No additional fields. Include all responses in a JSON array.

Separate reviewer seal: schema = mnq.phase18.review.v1, challenge_id, response_digests (sorted SHA256 of canonical full responses including signature), signed_at, key_fingerprint, reviewer = ZELATOR, attestation = ORIGINAL_SOURCE_RECONCILED_AND_BLIND_RUBRIC_PROCEDURE_ATTESTED, signature. Only make that attestation after independently reconciling originals, data selection, exact rubric and assessment process. Sign prefix MNQ-PHASE18-INDEPENDENT-BENCHMARK-REVIEW-V1 plus newline and canonical body excluding signature. Synthetic mode instead requires SYNTHETIC_TEST_ONLY. This seal is not founder authority, an operational acceptance verdict, or approval to use the result as a trade instruction. Independent reviewer must match current existing authorized Zelator pin.

Prepare a local score spec JSON with exactly sessions (array of absolute Phase XVII output directories), challenge (absolute path to challenge JSON), responses (absolute path to response array, or null if absent), review (absolute path to seal, or null if absent). Without review and responses the result is explicitly unscored. Supplied answers without the complete signed batch are refused. CLI reconstructs the challenge from original session inputs each time; no direct scoring of independently supplied untrusted score JSON.
```sh
python "$PACKAGE/tools/phase18_benchmark.py" score --spec score-spec.json \
  --issued "$ISSUED" --trusted "$TRUSTED" --out score.json
python "$PACKAGE/tools/phase18_benchmark.py" compare --spec current-spec.json \
  --baseline-spec baseline-spec.json --issued "$ISSUED" --trusted "$TRUSTED" --out comparison.json
```
Keep output and archived signed records controlled. Outputs must be new files. Score output imports are informational unless server-side freshly recomputed with actual pinned evidence and reviewer; no new REST endpoint or frontend mutation in this handoff. A real production acceptance verdict remains BLOCKED independently.

## Evidence
- 30 new tests passed; cover integrity, invalid authors/cross-case/duplicate/forged responses, key alias/fingerprint boundaries, review binding, sample threshold, abstention, conflicts, recurrence and matched comparison.
- Executed six synthetic sessions through the actual prior XIII–XVII-B pipeline in a local constructed source tree: 3 baseline and 3 later sessions, 4 synthetic candidates per instrument/day, 24 cases per cohort, 48 total cases. Test-only signed A1 responses deliberately engineered to match/wrong labels; A8 abstained on a subset. The demo numerically changes 6/12 to 11/12 per instrument, 41.667 percentage points, solely because test answers were engineered, NOT intelligence improvement. Comparison CLI reproduced demo output byte-for-byte. No live scores.
- Actual current Connect public-pin-only smoke with one previous synthetic session returned AWAITING_INDEPENDENT_SIGNED_BENCHMARK_REVIEW and zero measured accuracy; 11 mappings present, 4 unpinned views. No actual production key issued, no genuine reviewer signature created, no transport/send/merge/deploy. Real market, role submissions, review, full runtime/desktop/mobile build still outstanding. Archive example score files are labeled SYNTHETIC_ONLY and cannot be treated as signed production score.
- Complete local output files in docs and examples; example scores are reports, not proof of original evidence. No actual public pin records, private test keys, DBs, user account data or production source snapshots included.

**Next required integration:** Moose should close PR #138 evidence-trust gaps, integrate XIII–XVIII, run controlled real MNQ/ES paper replay, then have actual independently signed benchmark assessment. Do not add another source of unverified learning.

Knowledge is the Legacy.
