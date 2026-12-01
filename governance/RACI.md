# RACI — Pare-feu qualité DVF

Owner : Owner & Lead · v1.0 · 2026-12-01 · approuvé par : lead

**R** = réalise · **A** = rend des comptes et tranche (exactement **un** par ligne) · **C** = consulté avant · **I** = informé après · `A/R` = rend des comptes et réalise.
Vérifié automatiquement par `tests/test_governance.py` (un seul A par ligne).

| # | Activité | Lead | Steward | Custodian | Q&P | Partenaire |
|---|---|---|---|---|---|---|
| 1 | Définir la politique qualité (dimensions, sévérités, matrice d'alerte) | A/R | C | C | C | I |
| 2 | Fixer ou changer un seuil du score | A/R | C | I | C | |
| 3 | Rédiger une règle dans le catalogue (sens métier, owner, sévérité) | I | A/R | C | C | |
| 4 | Approuver une règle nouvelle, modifiée ou retirée | A/R | C | I | I | |
| 5 | Coder l'expectation GX correspondante (même `rule_id`) | I | C | I | A/R | |
| 6 | Maintenir le pipeline d'ingestion et la table de quarantaine | I | | A/R | C | |
| 7 | Décider si une ligne en quarantaine est fausse ou si la règle est trop stricte | I | A/R | C | C | C |
| 8 | Corriger une ligne en quarantaine | | A | R | | C |
| 9 | Rejouer les lignes corrigées | | I | A/R | I | |
| 10 | Recevoir l'alerte « fichier rejeté » (A1) et lancer la correction | I | | A/R | | R |
| 11 | Recevoir l'alerte « score rouge » (A2) et analyser | I | A/R | C | C | |
| 12 | Calculer et publier le score quotidien et le dashboard | I | I | C | A/R | |
| 13 | Accepter un nouveau schéma du partenaire (colonne ajoutée, retirée, renommée) | A | R | R | C | C |
| 14 | Garantir qu'aucune donnée identifiante n'apparaît dans les logs et alertes | I | | C | A/R | |
| 15 | Donner l'accès au détail de la quarantaine | A | C | R | | |
| 16 | Tenir le dictionnaire de données et le glossaire | C | A/R | C | I | |
| 17 | Revue hebdomadaire de la politique et de la tendance du score | A/R | C | C | C | |

Lecture rapide pour la Q&A :
- **Qui approuve un changement de règle ?** Le Lead (ligne 4), selon la procédure de `quality_policy.md` §8.
- **Qui est prévenu quand un fichier est rejeté ?** Le Custodian rend des comptes, le partenaire renvoie le fichier, le Lead est informé (ligne 10, alerte A1).
- **Qui décide du sort d'une ligne en quarantaine ?** Le Steward (lignes 7 et 8) ; le Custodian applique et rejoue (lignes 8 et 9).
