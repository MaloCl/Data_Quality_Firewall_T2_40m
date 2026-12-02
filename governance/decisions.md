# Decision log — Data Quality Firewall

Owner: Owner & Lead. One decision = one row, never deleted; if it changes, add a new row that supersedes it.
Decisions D01 to D12 are the agenda of the conventions meeting on 1 Dec (30 min): move each row from "proposed" to "agreed" (or write down the alternative chosen), then commit.

| ID  | Date | Topic | Decision | Decided by | Status |
|-----|---|---|---|---|---|
| D01 | 2026-12-01 | Data | geo-dvf file for **one** département, **one** year, medium-sized. Not 57, 67, 68 or 976 (not covered by DVF). Chosen département: 21 (Côte-d'Or), year 2024, 32,808 rows | Steward, agreed by Lead | agreed |
| D02 | 2026-12-01 | Database | Table and column names in the README (Shared conventions) are frozen. Any change: message to the other three + README update in the same commit | All, agreed by Lead | agreed |
| D03 | 2026-12-01 | Rules | `rule_id` format `R01`, `R02`…, never reused. Steward sends the list to Q&P before 10 pm | Steward | agreed |
| D04 | 2026-12-01 | Severities | Three levels: `file`, `blocking`, `warning` (defined in `quality_policy.md` ) | Lead | agreed |
| D05 | 2026-12-01 | Ownership | A rule's owner is a **role** (`lead`, `steward`, `custodian`, `quality_privacy`, `partner`), not a person. The role → person mapping lives in `policy.toml` | Lead | agreed |
| D06 | 2026-12-01 | Thresholds | Green ≥ 98%, orange 95–98%, red < 95%; whole file rejected if > 10% of rows are quarantined. | Lead | agreed |
| D07 | 2026-12-01 | Privacy | Minimisation: only the columns in the data dictionary are loaded; address columns are neither stored nor displayed. No address, parcel, coordinates or price in logs and alerts | Lead, Q&P | agreed |
| D08 | 2026-12-01 | Git | The full DVF file stays out of Git (`data/raw/`, ignored). Only a sample of a few thousand rows is committed in `data/sample/` | Custodian | agreed |
| D09 | 2026-12-01 | Git | Everyone commits their own work, small and often. | Lead | agreed |
| D10 | 2026-12-01 | Integration | Q&P delivers a `validate(df)` stub tonight (same signature, returns all OK) to unblock the Custodian | Q&P | agreed |
| D11 | 2026-12-01 | Docs | All documentation, code and slides in English | All | agreed |
| D12 | 2026-12-01 | Uniqueness | Raw DVF 21/2024 has 7.27% exact duplicate rows (all 40 columns), above the 1% calibration limit. The partner contract forbids exact duplicate rows; calibration is measured on the contract-compliant file (deduplicated sample). R17 stays `blocking` and quarantines only the 2nd and later occurrences, so the original row is kept. As a `warning`, uniqueness would be red every day on real data. Known limit: some identical rows may be distinct lots the export cannot tell apart; in production we would ask the partner for a row identifier instead of deduplicating. | Lead, proposed by Steward | agreed |
| D13 | 2026-12-01 | Privacy | Supersedes D07: address columns are not stored in sales_clean, but kept as raw text in sales_quarantine (needed to fix a row and for R17), with access restricted to Custodian and Steward | Lead, Q&P | agreed |