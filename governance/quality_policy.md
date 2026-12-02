# Quality Policy — DVF Firewall

| Version | Owner | Approved by | Date |
|---|---|---|---|
| 1.0 | Owner & Lead | Owner & Lead | 2026-12-01 |

The figures in this policy (thresholds, recipients) are also in `governance/policy.toml`, which the code reads. If they disagree, this document prevails and the file is fixed through a PR.

## 1. Purpose and scope

Every night a partner drops a CSV of property transactions (geo-dvf format, one département, see `docs/data_source.md`). Row by row, the firewall decides what enters `sales_clean`, the table used by price analyses.
This policy sets: what we measure, what blocks , how a day is scored , who is alerted , how quarantine is handled , who owns the rules , how rules change and how people are protected .

## 2. Quality dimensions

| Dimension (code) | Definition | Example rule |
|---|---|---|
| Completeness | Required fields are filled and the file has a plausible volume. | `id_mutation` not null |
| Validity | Each value matches its format, type and allowed domain. | 5-digit postcode, price > 0 |
| Uniqueness | The same transaction row appears only once. | compound key is unique |
| Consistency | Fields agree with each other and with the scope of the feed. | `code_commune` starts with the département code |
| Timeliness | The expected file arrives on time and covers the right period. | one file per day; `date_mutation` within the covered year |

Every dimension must have **at least one rule** in the catalogue (checked by `tests/test_governance.py`).

## 3. Severities and decision

| Severity | Effect | Example |
|---|---|---|
| `file` | The **whole file** goes to quarantine (`file_status = rejected`); no row enters. | missing or extra column, wrong separator, empty file |
| `blocking` | The **row** goes to quarantine; the other rows enter. | negative price, date in the future |
| `warning` | The row **enters** `sales_clean`, but the failure counts in its dimension score. | built surface out of bounds |

File-level decision rules:
- any `file` rule that fails rejects the file;
- if **more than 10%** of rows violate at least one `blocking` rule, the whole file is rejected: a defect that widespread is systemic (broken export at the partner), and a resend is better than a half-filled table.

Calibration rule: a rule can only be `blocking` if, on the original non-degraded file, it quarantines **less than 1%** of rows. Otherwise it stays `warning` or its parameters are revised. This prevents an over-strict rule from turning healthy days red.
Calibration is measured on the contract-compliant file: defects the partner contract forbids, such as exact duplicate rows, are excluded from the reference.

## 4. Daily quality score

- **Global daily score** = rows accepted into `sales_clean` / rows received × 100. A rejected file scores 0%.
- **Score per dimension** = % of received rows that pass all rules (`blocking` and `warning`) of that dimension. A `file` failure sets the related dimension to 0%.
- Colour (applied to the global score and to each dimension):

| Colour | Threshold | What happens |
|---|---|---|
| Green | ≥ 98% | nothing, visible on the dashboard |
| Orange | 95% to < 98% | visible on the dashboard; the Steward looks at it in the daily review |
| Red | < 95% | alert A2 (§5), or A1 if the file is rejected |

## 5. Alert matrix

Alerts are written to the `alerts` table, to `alerts/alerts.log` and to the console. In production the same message would go to the team's on-call channel (email or chat); the recipient is always a **role**, never an address.

| ID | Event | Condition | Level | Recipients | Response time | Who fixes | Status |
|---|---|---|---|---|---|---|---|
| A1 | File rejected | a `file` rule fails or > 10% of rows quarantined | P1 | custodian, lead, partner | 1 business hour; fixed file before the next drop | the partner resends, the Custodian replays | implemented |
| A2 | Red score | global score < 95% and the file was accepted (a rejected file raises A1 only) | P2 | steward, lead | same day | the Steward analyses the failing rules, the Custodian applies fixes | implemented |
| A3 | Missing file | no file for the expected day | P1 | custodian, partner | 1 business hour | the partner drops the file | documented |
| A4 | Noisy warning rule | a `warning` rule hits > 5% of the day's rows | P3 | steward | weekly review | the Steward proposes a rule adjustment (§8) | documented |
| A5 | Stale quarantine | rows with status `new` for more than 2 days | P3 | steward, custodian | 2 business days | the Steward decides, the Custodian fixes or purges | documented |

## 6. Quarantine and replay

- Row lifecycle: `new` (quarantined) → `fixed` (correction applied) → `replayed` (revalidated and moved to `sales_clean`, with `replayed_at`). A fixed row that still fails stays in quarantine.
- A correction comes **from the source** (file resent by the partner) or from an **obvious, documented error** (e.g. date format). We never invent a value to make a rule pass.
- The Steward decides whether the row is wrong or the rule too strict; the Custodian applies the fix and replays.
- Access: `sales_quarantine` holds raw values; only the Custodian and the Steward see row details. The dashboard shows only `file_name`, `line_no`, `rule_ids_failed`, `reason` and counts.
- Retention (production target): a row not fixed after 30 days is purged and counted in the monthly report.

## 7. Rule ownership

- Every rule in the catalogue has a non-empty `owner`, `approved_by` and `approved_on`. The owner is a **role** (`lead`, `steward`, `custodian`, `quality_privacy`, `partner`); the person holding the role is listed in `policy.toml`. Ownership therefore survives a team change.
- The owner answers two questions: "what does this rule mean?" and "what do we do with a row that breaks it?".
- Default split: file structure, volume and timeliness rules → `custodian` (technical contract with the partner); business-meaning rules (completeness, validity, consistency, uniqueness) → `steward`.
- All rules are approved by the Lead (`approved_by = lead`).

## 8. Changing a rule or a threshold

**Who approves a rule change? The Lead, and only the Lead.**

1. **Propose**: any role (usually the Steward for meaning, Q&P for code, the partner through the Custodian).
2. **Open a Pull Request** containing, in the same commit: the catalogue row (`governance/rule_catalogue.csv`), the expectation in `quality/gx_suite.py` with the same `rule_id`, and, if the severity changes, the measured impact over the last 7 days (how many rows change destination).
3. **Review**: the Steward checks the business meaning, Q&P checks the code; tests must be green.
4. **Approve**: the Lead approves the PR and fills in `approved_by = lead` and `approved_on`.
5. **Trace**: the Git PR + the catalogue row + a row in the log in §11.

Special cases:
- **Retirement**: the row is moved to `governance/rule_catalogue_retired.csv` (same columns). A `rule_id` is never reused.
- **Threshold change**: PR on `governance/policy.toml` and §4 of this document; Steward and Q&P consulted; Lead approves.
- **New partner schema** (column added, removed or renamed): the schema rule rejects the file (A1). The new schema is only accepted after an approved PR that updates the catalogue, the data dictionary and the list of expected columns.
- **Emergency**: during an incident, the Custodian may downgrade a `blocking` rule to `warning` for at most 24 hours, notifying the Lead. The change is regularised by a PR within 24 hours or reverted.

## 9. Privacy

DVF contains no names, but the DGFiP (French tax administration) states that it contains personal data: address, parcel, price and date can indirectly identify a seller or buyer. Article R112 A-3 of the *Livre des procédures fiscales* forbids any reuse that allows such re-identification, and the data must not be indexable by search engines.

Measures:
- **Minimisation**: `sales_clean`, the table analyses read, does not contain the four address columns (`adresse_numero`, `adresse_suffixe`, `adresse_nom_voie`, `adresse_code_voie`). `sales_quarantine` keeps the full raw row because the Steward needs it to judge and fix the row (and R17 compares all 40 columns); this is why its access is restricted. `id_parcelle` and coordinates stay in `sales_clean` (needed by R15/R16 and price-by-area analyses), so they are treated as identifying: never in logs, alerts or the dashboard.
- **Logs and alerts**: only `rule_id`, row counts, file name, day and line number. Never an address, `id_parcelle`, coordinates or price (`src/alert.py`, checked by tests).
- **Access**: quarantine details restricted to the Custodian and the Steward.
- **No publication**: the dashboard runs locally (`localhost`); nothing is exposed or indexable.
- **Git**: the full département file is never committed, only a reduced sample (3,550 rows of public DVF open data) is in data/sample/. No real personal data is added.

## 10. Policy review

The Lead reviews this policy weekly using the 7-day score trend, the most-triggered rules and alerts A4/A5, and whenever a threshold or rule changes.

## 11. Rule and threshold change log

| Date | Item | Change                                                                                                              | Proposed by | Approved by |
|---|---|---------------------------------------------------------------------------------------------------------------------|---|---|
| 2026-12-01 | Policy | v1.0: dimensions, severities, thresholds, alert matrix                                                              | lead | lead |
| 2026-12-01 | Catalogue | v1 of the rule catalogue (R01 to R20)                                                                               | steward | lead |
| 2026-12-01 | Privacy (§9) | Minimisation reworded to match the code: address columns not in sales_clean, full row kept in restricted quarantine | lead | lead |
| 2026-12-01 | R17 | Stays blocking, 2nd occurrence only; calibration on contract-compliant file (D12)                                   | steward | lead |
| 2026-12-02 | Alert matrix | A2 not sent when the file is rejected (A1 covers it); one alert per file per day, highest level wins                | quality_privacy | lead |