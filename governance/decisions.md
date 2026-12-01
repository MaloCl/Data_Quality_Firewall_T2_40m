# Journal des décisions — Data Quality Firewall

Owner : Owner & Lead. Une décision = une ligne, jamais supprimée ; si elle change, on ajoute une nouvelle ligne qui la remplace.
Les décisions D01 à D12 sont l'ordre du jour de la réunion de conventions du 1er déc. (30 min) : passer chaque ligne de « proposée » à « validée » (ou noter l'alternative retenue), puis commiter.

| ID | Date | Sujet | Décision | Décidé par | Statut |
|---|---|---|---|---|---|
| D01 | 2026-12-01 | Données | Fichier geo-dvf d'**un seul** département, **une seule** année, département de taille moyenne. Pas 57, 67, 68 ni 976 (absents de DVF). Département retenu : `__` | Steward, validé Lead | proposée |
| D02 | 2026-12-01 | Base | Noms de tables et colonnes du README (section Conventions) figés. Tout changement : message aux 3 autres + mise à jour du README dans le même commit | Tous, validé Lead | proposée |
| D03 | 2026-12-01 | Règles | `rule_id` au format `R01`, `R02`…, jamais réutilisé. Liste envoyée par le Steward au Q&P avant 22 h | Steward | proposée |
| D04 | 2026-12-01 | Sévérités | Trois niveaux : `file`, `blocking`, `warning` (définis dans `quality_policy.md` §3) | Lead | proposée |
| D05 | 2026-12-01 | Ownership | L'owner d'une règle est un **rôle** (`lead`, `steward`, `custodian`, `quality_privacy`, `partner`), pas une personne. La correspondance rôle → personne est dans `policy.toml` | Lead | proposée |
| D06 | 2026-12-01 | Seuils | Vert ≥ 98 %, orange 95–98 %, rouge < 95 % ; fichier entier rejeté si > 10 % de lignes en quarantaine. Provisoire : revu le 2 déc. après calibrage sur le vrai fichier | Lead | proposée |
| D07 | 2026-12-01 | Vie privée | Minimisation : seules les colonnes du dictionnaire sont chargées en base ; les colonnes d'adresse ne sont ni stockées ni affichées. Aucune adresse, parcelle, coordonnée ni prix dans les logs et les alertes | Lead, Q&P | proposée |
| D08 | 2026-12-01 | Git | Le fichier DVF complet reste hors Git (`data/raw/`, ignoré). Seul un échantillon de quelques milliers de lignes est commité dans `data/sample/` | Custodian | proposée |
| D09 | 2026-12-01 | Git | Chacun commite son propre travail, petit et souvent. Tout changement dans `governance/` ou du catalogue de règles passe par une Pull Request relue par le Lead (voir `CODEOWNERS`) | Lead | proposée |
| D10 | 2026-12-01 | Intégration | Q&P livre ce soir un bouchon `validate(df)` (même signature, renvoie tout OK) pour débloquer le Custodian | Q&P | proposée |
| D11 | 2026-12-01 | Planning | Intégration demain midi : `scripts/demo.sh` joue les 7 jours de bout en bout. Ce qui n'est pas fini à 1:30 en séance sort du périmètre | Tous | proposée |
| D12 | 2026-12-01 | Docs | Documentation en français, noms de code en anglais/ASCII | Tous | proposée |
