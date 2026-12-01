# Data source

Owner: Steward · v1.0 · 2026-12-01

| Item | Value |
|---|---|
| Dataset | Demandes de valeurs foncières géolocalisées (geo-dvf), Etalab / DGFiP |
| Département | **21 — Côte-d'Or** (medium size, numeric code) |
| Year | **2024** (full year, 2024-01-02 to 2024-12-31) |
| Exact URL | https://files.data.gouv.fr/geo-dvf/latest/csv/2024/departements/21.csv.gz |
| Dataset page | https://www.data.gouv.fr/fr/datasets/demandes-de-valeurs-foncieres-geolocalisees/ |
| Downloaded on | 2026-12-01 by the Steward |
| Size | 0.9 MB compressed, 32,808 rows, 40 columns, UTF-8, comma separator |
| Licence | Licence Ouverte / Open Licence v2.0 (Etalab), with the DVF reuse conditions below |
| Local copy | `data/raw/21.csv.gz` — **never committed** (`.gitignore`, decision D08) |

## How it flows into the project

```
data/raw/21.csv.gz  (full file, local only)
   └─ data/sample/*.csv  (a few thousand de-duplicated rows, committed by the Custodian)
        └─ scripts/make_days.py  (Steward)
             ├─ data/landing/day_1.csv … day_7.csv  (simulated nightly drops, not committed)
             ├─ data/landing/manifest.csv           (which line breaks which rule, not committed)
             └─ data/broken_live.csv                (live-demo file, committed)
```

To rebuild the sample from the full file:

```bash
python -c "import pandas as pd; df = pd.read_csv('data/raw/21.csv.gz', dtype=str, keep_default_na=False, na_values=['']); df.drop_duplicates().sample(3550, random_state=1).sort_values(['date_mutation', 'id_mutation']).to_csv('data/sample/dvf_21_2024_sample.csv', index=False, lineterminator='\n')"
```

## Profile of the 2024 file (calibration, quality_policy.md §3)

Measured by the Steward on the full, non-degraded file with the catalogue rules:

| Rule | Severity | Rows failing (raw file) | After removing exact duplicates |
|---|---|---|---|
| R08 price empty | warning | 0.73% | 0.79% |
| R13 built surface out of 1–10,000 m² | warning | 0.01% | 0.01% |
| **R17 exact duplicate row** | blocking | **7.27%** | 0% |
| every other blocking rule | blocking | 0% | 0% |

**Finding for the Lead:** the raw geo-dvf file repeats about 7% of its rows verbatim (2,386 rows). With R17 `blocking`, a raw file would break the 1% calibration rule and be close to the 10% rejection threshold. **Decision D12** (proposed by the Steward, agreed by the Lead, `governance/decisions.md`): the partner contract forbids exact duplicate rows, so calibration is measured on the de-duplicated sample and every duplicate in a daily drop is a real delivery error. R17 stays `blocking` and quarantines only the 2nd and later occurrences; the original row is kept.

## Reuse conditions and privacy

DVF has no names, but address + parcel + price + date can identify a seller or buyer (personal data according to the DGFiP). Article R112 A-3 of the *Livre des procédures fiscales* forbids re-identification and indexing by search engines. In this project: no full file in Git, nothing published, no address, parcel, coordinates or price in logs or alerts (`quality_policy.md` §9).
