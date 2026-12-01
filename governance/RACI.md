# RACI — DVF Quality Firewall

Owner: Owner & Lead · v1.0 · 2026-12-01 · approved by: lead

**R** = Responsible (does the work) · **A** = Accountable (decides and answers for it — exactly **one** per row) · **C** = Consulted before · **I** = Informed after · `A/R` = accountable and does the work.
Checked automatically by `tests/test_governance.py` (exactly one A per row).

| # | Activity | Lead | Steward | Custodian | Q&P | Partner |
|---|---|---|---|---|---|---|
| 1 | Define the quality policy (dimensions, severities, alert matrix) | A/R | C | C | C | I |
| 2 | Set or change a score threshold | A/R | C | I | C | |
| 3 | Write a rule in the catalogue (business meaning, owner, severity) | I | A/R | C | C | |
| 4 | Approve a new, changed or retired rule | A/R | C | I | I | |
| 5 | Code the matching GX expectation (same `rule_id`) | I | C | I | A/R | |
| 6 | Maintain the ingestion pipeline and the quarantine table | I | | A/R | C | |
| 7 | Decide whether a quarantined row is wrong or the rule too strict | I | A/R | C | C | C |
| 8 | Fix a quarantined row | | A | R | | C |
| 9 | Replay fixed rows | | I | A/R | I | |
| 10 | Receive the "file rejected" alert (A1) and start the fix | I | | A/R | | R |
| 11 | Receive the "red score" alert (A2) and analyse | I | A/R | C | C | |
| 12 | Compute and publish the daily score and dashboard | I | I | C | A/R | |
| 13 | Accept a new partner schema (column added, removed, renamed) | A | R | R | C | C |
| 14 | Ensure no identifying data appears in logs and alerts | I | | C | A/R | |
| 15 | Grant access to quarantine details | A | C | R | | |
| 16 | Maintain the data dictionary and glossary | C | A/R | C | I | |
| 17 | Weekly review of the policy and the score trend | A/R | C | C | C | |

Quick answers for Q&A:
- **Who approves a rule change?** The Lead (row 4), following the procedure in `quality_policy.md` §8.
- **Who is alerted when a file is rejected?** The Custodian is accountable, the partner resends the file, the Lead is informed (row 10, alert A1).
- **Who decides what happens to a quarantined row?** The Steward (rows 7 and 8); the Custodian applies the fix and replays (rows 8 and 9).
