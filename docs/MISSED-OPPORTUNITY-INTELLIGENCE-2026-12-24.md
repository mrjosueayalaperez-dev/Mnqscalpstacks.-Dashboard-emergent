# Missed-Opportunity Intelligence — Dec 24, 2026 (paper only)

Founder directive: Enforcer reviews each session for valid entries missed,
why rejected, which agent contributed, rule vs bad data vs recognition
failure, without weakening risk; Connect audits independently.

Reuse, no duplication: `post_session_auditor.classify_event` (#125),
`signal_alerts.BLOCKED_REASONS` (#146 qualified-but-blocked),
coordinated verdict labels (#126). Overlap check: none in #141–#148.

New: `backend/missed_opportunity.py` — per-session review, cause taxonomy
RULE/DATA/RECOGNITION/UNVERIFIABLE (unknown never invented), agent join by
signal_id/seq with explicit `missingEvidence`, EN/ES Enforcer summary,
Connect evidence packet DRAFT_ONLY_NOT_LIVE (0 live, SHA-256, Zelator PASS
or founder override before registration).

Gates: Strategy B preserved, 1 MNQ $369/-$600 untouched,
canPlaceOrders=false, autoApply=false, delayed tape labeled not live CME.
Rule changes only on evidence + founder tap. No merge/deploy/arm in this PR.
Rollback: delete branch / revert merge.
