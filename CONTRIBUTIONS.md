# CONTRIBUTIONS — Group <n> · Topic 2 · Data Quality Firewall

| Member | Role | Main deliverable (file/folder) | Other help | Commits (approx.) |
|---|---|---|---|---|
| <name> | Owner & Lead | `governance/quality_policy.md`, `governance/policy.toml`, `governance/RACI.md`, `governance/decisions.md`, `tests/test_governance.py`, `README.md`, `docs/slides.pdf` | ran the conventions meeting, reviewed `governance/` PRs, fresh-clone test | |
| <name> | Steward | `governance/rule_catalogue.csv`, `docs/data_dictionary.md`, `docs/glossary.md`, `docs/data_source.md`, `scripts/make_days.py`, `data/broken_live.csv` | | |
| Tristan Garnier | Custodian | `requirements.txt`, `src/db.py`, `src/ingest.py`, `src/replay.py`, `scripts/run_7_days.py`, `scripts/demo.sh`, `scripts/demo.ps1`, `.gitattributes`, `data/sample/` | integrated the GX suite, score and alerts into the pipeline and tested the 7 days + live demo end to end; applied the address minimisation of `quality_policy.md` §9 to `sales_clean`; README run instructions and table conventions | 10 (6 + 4 merges; `git shortlog` shows them as "Garnier Tristan" 7 and "Tristan" 3) |
| <name> | Quality & Privacy | `quality/gx_suite.py`, `src/quality_score.py`, `src/alert.py`, `app/dashboard.py`, `tests/` | | |

*Check before submitting: the "Commits" column matches `git shortlog -sn`.*

## Week log
| Date | Who | What was done | Next |
|---|---|---|---|
| 24 Nov | | Repo created, roles fixed (Checkpoint 0) | |
| 1 Dec | | Checkpoint 1: scope + architecture. Conventions meeting, repo skeleton, quality policy v1, RACI | Rule catalogue, ingestion, GX suite |
| 2 Dec | | Final | |
