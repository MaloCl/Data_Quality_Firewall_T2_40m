# Business glossary — DVF Quality Firewall

Owner: Steward · v1.0 · every term approved by the Lead in the conventions meeting.
A term changes like a rule (`quality_policy.md` §8): PR, Lead approval, new date.

| Term | Definition | Where it lives | Decided by | Date |
|---|---|---|---|---|
| **Mutation** | A real-estate transaction registered by the tax administration (sale, exchange, auction…). Identified by `id_mutation`; one mutation can span several rows (parcels, premises). | `id_mutation`, data dictionary | Steward (from the DGFiP definition), approved by Lead | 2026-12-01 |
| **Valeur foncière** | Price of the whole mutation in euros, as declared, repeated on every row of the mutation. Not a price per m². | `valeur_fonciere`, R08, R09 | Steward, approved by Lead | 2026-12-01 |
| **Daily drop** | The CSV the partner delivers each night (`day_N.csv`). One file = one simulated day. | `data/landing/` | Lead (policy §1) | 2026-12-01 |
| **Rule** | A check with a unique, never-reused `rule_id`, a business meaning, an owner and a severity. Defined in the catalogue, coded in GX with the same id. | `governance/rule_catalogue.csv` | Steward, approved by Lead | 2026-12-01 |
| **Severity** | What happens when a rule fails: `file` (whole file rejected), `blocking` (row to quarantine), `warning` (row accepted, counted). | `severity` column, policy §3 | Lead | 2026-12-01 |
| **Quarantine** | Holding area for rows (or whole files) that failed a blocking or file rule; kept as raw text so they can be fixed. Never used for analysis. | `sales_quarantine` | Lead (policy §6) | 2026-12-01 |
| **Replay** | Revalidating a fixed quarantined row with the same rules and moving it to `sales_clean` if it passes (`status = replayed`). | `src/replay.py` | Custodian, approved by Lead | 2026-12-01 |
| **Rejected file** | A daily drop refused as a whole: a `file` rule failed, or more than 10% of its rows are blocked. Triggers alert A1. | `ingestion_log.file_status` | Lead (policy §3) | 2026-12-01 |
| **Quality score** | Accepted rows / received rows × 100 for the day; green ≥ 98%, orange 95–98%, red < 95%. A rejected file scores 0%. | `quality_scores` | Lead (policy §4) | 2026-12-01 |
| **Owner** | The **role** that answers for a rule: what it means and what to do with a row that breaks it. A role, not a person (`policy.toml` maps roles to people). | `owner` column | Lead (decision D05) | 2026-12-01 |
| **Steward** | The role that keeps the meaning of the data: catalogue, dictionary, glossary; decides whether a quarantined row is wrong or the rule too strict. | RACI rows 3, 7, 11, 16 | Lead (RACI) | 2026-12-01 |
