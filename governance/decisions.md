# Decision log — Data Quality Firewall

Owner: Owner & Lead. One decision = one row, never deleted; if it changes, add a new row that supersedes it.
Decisions D01 to D12 are the agenda of the conventions meeting on 1 Dec (30 min): move each row from "proposed" to "agreed" (or write down the alternative chosen), then commit.

| ID | Date | Topic | Decision | Decided by | Status |
|---|---|---|---|---|---|
| D01 | 2026-12-01 | Data | geo-dvf file for **one** département, **one** year, medium-sized. Not 57, 67, 68 or 976 (not covered by DVF). Chosen département: `__` | Steward, agreed by Lead | proposed |
| D02 | 2026-12-01 | Database | Table and column names in the README (Shared conventions) are frozen. Any change: message to the other three + README update in the same commit | All, agreed by Lead | proposed |
| D03 | 2026-12-01 | Rules | `rule_id` format `R01`, `R02`…, never reused. Steward sends the list to Q&P before 10 pm | Steward | proposed |
| D04 | 2026-12-01 | Severities | Three levels: `file`, `blocking`, `warning` (defined in `quality_policy.md` §3) | Lead | proposed |
| D05 | 2026-12-01 | Ownership | A rule's owner is a **role** (`lead`, `steward`, `custodian`, `quality_privacy`, `partner`), not a person. The role → person mapping lives in `policy.toml` | Lead | proposed |
| D06 | 2026-12-01 | Thresholds | Green ≥ 98%, orange 95–98%, red < 95%; whole file rejected if > 10% of rows are quarantined. Provisional: reviewed on 2 Dec after calibration on the real file | Lead | proposed |
| D07 | 2026-12-01 | Privacy | Minimisation: only the columns in the data dictionary are loaded; address columns are neither stored nor displayed. No address, parcel, coordinates or price in logs and alerts | Lead, Q&P | proposed |
| D08 | 2026-12-01 | Git | The full DVF file stays out of Git (`data/raw/`, ignored). Only a sample of a few thousand rows is committed in `data/sample/` | Custodian | proposed |
| D09 | 2026-12-01 | Git | Everyone commits their own work, small and often. Any change in `governance/` or to the rule catalogue goes through a Pull Request reviewed by the Lead (see `CODEOWNERS`) | Lead | proposed |
| D10 | 2026-12-01 | Integration | Q&P delivers a `validate(df)` stub tonight (same signature, returns all OK) to unblock the Custodian | Q&P | proposed |
| D11 | 2026-12-01 | Planning | Integration tomorrow at noon: `scripts/demo.sh` runs the 7 days end to end. Anything not done by 1:30 in the session is out of scope | All | proposed |
| D12 | 2026-12-01 | Docs | All documentation, code and slides in English | All | proposed |
