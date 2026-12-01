# CONTRIBUTIONS — Groupe <n°> · Topic 2 · Data Quality Firewall

| Membre | Rôle | Livrable principal (fichier/dossier) | Autre aide | Commits (approx.) |
|---|---|---|---|---|
| <nom> | Owner & Lead | `governance/quality_policy.md`, `governance/policy.toml`, `governance/RACI.md`, `governance/decisions.md`, `tests/test_governance.py`, `README.md`, `docs/slides.pdf` | animation de la réunion de conventions, revue des PR `governance/`, test du clone propre | |
| <nom> | Steward | `governance/rule_catalogue.csv`, `docs/data_dictionary.md`, `docs/glossary.md`, `docs/data_source.md`, `scripts/make_days.py`, `data/broken_live.csv` | | |
| <nom> | Custodian | `requirements.txt`, `src/db.py`, `src/ingest.py`, `src/replay.py`, `scripts/run_7_days.py`, `scripts/demo.sh`, `data/sample/` | | |
| <nom> | Quality & Privacy | `quality/gx_suite.py`, `src/quality_score.py`, `src/alert.py`, `app/dashboard.py`, `tests/` | | |

*À vérifier avant le rendu : la colonne « Commits » correspond à `git shortlog -sn`.*

## Journal
| Date | Qui | Ce qui a été fait | Suite |
|---|---|---|---|
| 24 nov. | | Repo créé, rôles fixés (Checkpoint 0) | |
| 1 déc. | | Checkpoint 1 : périmètre + architecture. Réunion de conventions, squelette du repo, politique qualité v1, RACI | Catalogue de règles, ingestion, suite GX |
| 2 déc. | | Final | |
