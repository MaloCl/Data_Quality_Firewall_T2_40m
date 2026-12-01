# Data Quality Firewall — Group <n>

**Topic:** 2 · Data Quality Firewall  ·  **Team:** T2 40m²

## The governance problem (in business words)

Every night a partner drops a CSV of property sales (DVF, one département). Some files are broken: missing columns, negative prices, impossible dates, duplicates.
Without a control, these errors reach the dashboards and nobody knows who should fix them.
Our firewall lets good rows in, sends bad rows to quarantine, alerts the right person, and every rule has an owner.

## What we built

![Architecture](docs/architecture.png)

- Pipeline: `src/ingest.py` → validation `quality/gx_suite.py` → `sales_clean` or `sales_quarantine` → `src/replay.py`
- Daily quality score and alert: `src/quality_score.py`, `src/alert.py`, dashboard `app/dashboard.py`
- Governance pack: `governance/quality_policy.md` (policy), `governance/policy.toml` (thresholds and alert matrix read by the code), `governance/RACI.md`, `governance/rule_catalogue.csv`, `docs/data_dictionary.md`, `docs/glossary.md`

## Run it on a fresh laptop (≤ 15 min, 8 GB RAM, offline)

1. Prerequisites: Python 3.12+, Git
2. `python -m venv .venv`, then `source .venv/bin/activate` (Windows: `.venv\Scripts\activate`), then `pip install -r requirements.txt`
3. `bash scripts/demo.sh` (Windows: `powershell -ExecutionPolicy Bypass -File scripts\demo.ps1`). It resets `data/firewall.duckdb`, builds the 7 daily files with `make_days.py` if they are missing (needs the DVF sample in `data/sample/`, see `docs/data_source.md`), ingests them, prints a summary, then opens the dashboard. Add `--no-dashboard` (Windows: `-NoDashboard`) to skip Streamlit.
4. Expected result: the 7 days are ingested and the dashboard opens on http://localhost:8501 with the 7-day score trend, quarantine by rule and the alerts.
5. Broken-file demo: `python src/ingest.py data/broken_live.csv --day 8` → 4 rows quarantined out of 50 (8%, under the 10% file threshold), score 92% = red → alert A2. Rules violated by this file (Steward):

   | Line | Rule | Severity | Defect | Live fix |
   |---|---|---|---|---|
   | 5 | R09 | blocking | negative price | `python src/replay.py fix --file broken_live.csv --line 5 --set valeur_fonciere=225000` then `python src/replay.py run` |
   | 12 | R10 | blocking | 4-digit postcode | `--set code_postal=21150` |
   | 23 | R06, R19 | blocking | sale dated 2027 (future, outside 2024) | `--set date_mutation=2024-09-17` |
   | 37 | R11 | blocking | `code_departement` 71 instead of 21 | `--set code_departement=21` |
   | 47 | R13 | warning | built surface 50,000 m² (row accepted, flagged) | — |

   The simulated days are built by `python scripts/make_days.py` (called by `run_7_days.py`); `data/landing/manifest.csv` lists every injected defect by file, line and `rule_id`. Expected story: day 1–2 green, day 3 orange, day 4 red (A2), day 5 rejected by R01 (renamed column, A1), day 6 orange, day 7 green.
6. Tests: `pytest -q`

## Shared conventions (frozen on 1 Dec — do not change without telling the other three)

| Item | Convention | Provided by | Used by |
|---|---|---|---|
| Database | `data/firewall.duckdb` | Custodian | all |
| `sales_clean` | typed DVF columns **except the 4 address columns** (privacy minimisation, `quality_policy.md` §9) + `file_name`, `line_no`, `day`, `loaded_at` | Custodian | Q&P |
| `sales_quarantine` | raw-text DVF columns + `file_name`, `day`, `line_no`, `rule_ids_failed`, `reason`, `status` (`new`, `fixed`, `replayed`), `quarantined_at`, `replayed_at` | Custodian | Q&P, Steward |
| `ingestion_log` | `file_name`, `day`, `rows_in`, `rows_ok`, `rows_quarantined`, `file_status` (`accepted`, `rejected`), `ingested_at` | Custodian | Q&P |
| `quality_scores` | `day`, `dimension`, `score`, `color` (`green`, `orange`, `red`) — `dimension = 'global'` for the daily score | Q&P | dashboard |
| `alerts` | `ts`, `day`, `severity` (`P1`, `P2`, `P3`), `rule_id`, `recipient_role`, `message` — never an address, parcel or price | Q&P | dashboard |
| `rule_id` | `R01`, `R02`… unique, never reused, even after retirement | Steward | Q&P (GX meta), Custodian |
| Rule severity | `file`, `blocking`, `warning` (defined in the policy) | Lead (definition), Steward (per rule) | Custodian |
| Roles (owner, recipient) | codes `lead`, `steward`, `custodian`, `quality_privacy`, `partner` | Lead (`policy.toml`) | all |
| Thresholds and alert matrix | `governance/policy.toml` (read with `tomllib`, built into Python 3.12) | Lead | Q&P, Custodian |
| `validate(df)` | returns the `rule_id`s failed at file level and, per row index, the list of `rule_id`s violated | Q&P | Custodian |
| Catalogue | `governance/rule_catalogue.csv`, exact columns: `rule_id, dimension, column, business_meaning, gx_expectation, parameters, severity, owner, approved_by, approved_on` | Steward | Q&P, tests |
| Dimensions | `completeness`, `validity`, `uniqueness`, `consistency`, `timeliness` | Lead | Steward, Q&P |
| Simulated days | `data/landing/day_1.csv` … `day_7.csv`, generated by `scripts/make_days.py` from `data/sample/` | Steward | Custodian |

## Repository map

| Folder | Owner (role) | Content |
|---|---|---|
| `governance/` | Owner & Lead, Steward | policy, `policy.toml`, RACI, decision log, rule catalogue (Steward) |
| `docs/` | Steward (Lead for slides) | data dictionary, glossary, data source, architecture, `slides.pdf`, backup screenshots |
| `src/`, `scripts/` | Custodian (except `scripts/make_days.py`: Steward) | database, ingestion, replay, demo |
| `quality/`, `app/`, `tests/` | Quality & Privacy (except `tests/test_governance.py`: Lead) | GX suite, score, alert, dashboard, tests |
| `data/` | Custodian | `sample/` (committed sample), `landing/` (generated), `broken_live.csv` (Steward) |

## Limits and next steps

