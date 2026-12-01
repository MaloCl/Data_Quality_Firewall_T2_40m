# Data Quality Firewall — Groupe <n°>

**Topic :** 2 · Data Quality Firewall  ·  **Équipe :** <Lead>, <Steward>, <Custodian>, <Quality & Privacy>

## Le problème de gouvernance (en mots métier)

Chaque nuit, un partenaire dépose un CSV des ventes immobilières (DVF, un département). Certains fichiers sont cassés : colonnes manquantes, prix négatifs, dates impossibles, doublons.
Sans contrôle, ces erreurs arrivent dans les tableaux de bord et personne ne sait qui doit corriger.
Notre pare-feu laisse entrer les bonnes lignes, met les mauvaises en quarantaine, prévient la bonne personne, et chaque règle a un owner.

## Ce que nous avons construit

![Architecture](docs/architecture.png)

- Pipeline : `src/ingest.py` → validation `quality/gx_suite.py` → `sales_clean` ou `sales_quarantine` → `src/replay.py`
- Score qualité quotidien et alerte : `src/quality_score.py`, `src/alert.py`, dashboard `app/dashboard.py`
- Pack gouvernance : `governance/quality_policy.md` (politique), `governance/policy.toml` (seuils et matrice d'alerte lus par le code), `governance/RACI.md`, `governance/rule_catalogue.csv`, `docs/data_dictionary.md`, `docs/glossary.md`

## Lancer sur un portable neuf (≤ 15 min, 8 Go de RAM, hors ligne)

1. Prérequis : Python 3.12, Git
2. `python -m venv .venv` puis `source .venv/bin/activate` (Windows : `.venv\Scripts\activate`), puis `pip install -r requirements.txt`
3. `bash scripts/demo.sh` *(à compléter par le Custodian)*
4. Résultat attendu : les 7 jours sont ingérés, le dashboard s'ouvre sur http://localhost:8501 avec la courbe du score sur 7 jours, la quarantaine par règle et les alertes.
5. Démo du fichier cassé : `python src/ingest.py data/broken_live.csv --day 8` → fichier en quarantaine + alerte. Règles violées par ce fichier : *(à compléter par le Steward)*
6. Tests : `pytest -q`

## Conventions partagées (figées le 1er déc. — ne pas changer sans prévenir les 3 autres)

| Élément | Convention | Fourni par | Utilisé par |
|---|---|---|---|
| Base | `data/firewall.duckdb` | Custodian | tous |
| `sales_clean` | colonnes DVF typées + `file_name`, `day`, `loaded_at` | Custodian | Q&P |
| `sales_quarantine` | colonnes DVF en texte brut + `file_name`, `day`, `line_no`, `rule_ids_failed`, `reason`, `status` (`new`, `fixed`, `replayed`), `quarantined_at`, `replayed_at` | Custodian | Q&P, Steward |
| `ingestion_log` | `file_name`, `day`, `rows_in`, `rows_ok`, `rows_quarantined`, `file_status` (`accepted`, `rejected`) | Custodian | Q&P |
| `quality_scores` | `day`, `dimension`, `score`, `color` (`green`, `orange`, `red`) — `dimension = 'global'` pour le score du jour | Q&P | dashboard |
| `alerts` | `ts`, `day`, `severity` (`P1`, `P2`, `P3`), `rule_id`, `recipient_role`, `message` — jamais d'adresse, de parcelle ni de prix | Q&P | dashboard |
| `rule_id` | `R01`, `R02`… unique, jamais réutilisé, même après retrait | Steward | Q&P (meta GX), Custodian |
| Sévérité d'une règle | `file`, `blocking`, `warning` (définitions dans la politique) | Lead (définition), Steward (par règle) | Custodian |
| Rôles (owner, destinataire) | codes `lead`, `steward`, `custodian`, `quality_privacy`, `partner` | Lead (`policy.toml`) | tous |
| Seuils et matrice d'alerte | `governance/policy.toml` (lu avec `tomllib`, inclus dans Python 3.12) | Lead | Q&P, Custodian |
| `validate(df)` | renvoie les `rule_id` en échec au niveau fichier et, par index de ligne, la liste des `rule_id` violés | Q&P | Custodian |
| Catalogue | `governance/rule_catalogue.csv`, colonnes exactes : `rule_id, dimension, column, description_metier, expectation_gx, parametres, severity, owner, approved_by, approved_on` | Steward | Q&P, tests |
| Dimensions | `completude`, `validite`, `unicite`, `coherence`, `fraicheur` (sans accent dans le code) | Lead | Steward, Q&P |
| Jours simulés | `data/landing/day_1.csv` … `day_7.csv`, générés par `scripts/make_days.py` depuis `data/sample/` | Steward | Custodian |

## Carte du repo

| Dossier | Owner (rôle) | Contenu |
|---|---|---|
| `governance/` | Owner & Lead, Steward | politique, `policy.toml`, RACI, journal des décisions, catalogue de règles (Steward) |
| `docs/` | Steward (Lead pour les slides) | dictionnaire, glossaire, source des données, architecture, `slides.pdf`, captures de secours |
| `src/`, `scripts/` | Custodian (sauf `scripts/make_days.py` : Steward) | base, ingestion, rejeu, démo |
| `quality/`, `app/`, `tests/` | Quality & Privacy (sauf `tests/test_governance.py` : Lead) | suite GX, score, alerte, dashboard, tests |
| `data/` | Custodian | `sample/` (échantillon commité), `landing/` (généré), `broken_live.csv` (Steward) |

## Limites et suites

*(à compléter le 2 déc. — voir la slide « Leçons »)*
