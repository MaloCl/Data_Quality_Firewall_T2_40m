# Politique qualité — Pare-feu DVF

| Version | Owner | Approuvée par | Date | Prochaine revue |
|---|---|---|---|---|
| 1.0 | Owner & Lead | Owner & Lead | 2026-12-01 | 2026-12-02 (après calibrage sur le vrai fichier) |

Les valeurs chiffrées de cette politique (seuils, destinataires) sont aussi dans `governance/policy.toml`, que le code lit. En cas d'écart, ce document fait foi et le fichier est corrigé par PR.

## 1. Objet et périmètre

Chaque nuit, un partenaire dépose un fichier CSV des mutations immobilières (format geo-dvf, un département, voir `docs/data_source.md`). Le pare-feu décide, ligne par ligne, ce qui entre dans `sales_clean`, la table que consomment les analyses de prix.
Cette politique fixe : ce que l'on mesure (§2), ce qui bloque (§3), comment on note la journée (§4), qui est prévenu (§5), comment on traite la quarantaine (§6), qui possède les règles (§7), comment on les change (§8) et comment on protège les personnes (§9).

## 2. Dimensions de qualité

| Dimension (code) | Définition | Exemple de règle |
|---|---|---|
| Complétude (`completude`) | Les champs indispensables sont renseignés et le fichier a un volume plausible. | `id_mutation` non vide |
| Validité (`validite`) | Chaque valeur respecte son format, son type et son domaine autorisé. | code postal à 5 chiffres, prix > 0 |
| Unicité (`unicite`) | Une même ligne de mutation n'apparaît qu'une fois. | clé composée unique |
| Cohérence (`coherence`) | Les champs sont compatibles entre eux et avec le périmètre du flux. | `code_commune` commence par le code du département |
| Fraîcheur (`fraicheur`) | Le fichier attendu arrive à temps et décrit la bonne période. | un fichier par jour ; `date_mutation` dans l'année couverte |

Chaque dimension doit avoir **au moins une règle** dans le catalogue (vérifié par `tests/test_governance.py`).

## 3. Sévérités et décision

| Sévérité | Effet | Exemple |
|---|---|---|
| `file` | Le **fichier entier** part en quarantaine (`file_status = rejected`), aucune ligne n'entre. | colonne manquante ou en trop, mauvais séparateur, fichier vide |
| `blocking` | La **ligne** part en quarantaine, les autres lignes entrent. | prix négatif, date dans le futur |
| `warning` | La ligne **entre** dans `sales_clean` mais l'échec est compté dans le score de sa dimension. | surface bâtie hors bornes |

Règles de décision au niveau fichier :
- toute règle de sévérité `file` en échec rejette le fichier ;
- si **plus de 10 %** des lignes violent au moins une règle `blocking`, le fichier entier est rejeté : un défaut aussi massif est systémique (export cassé chez le partenaire), il vaut mieux un renvoi qu'une table à moitié remplie.

Règle de calibrage : une règle ne peut être `blocking` que si, sur le fichier d'origine non dégradé, elle met en quarantaine **moins de 1 %** des lignes. Sinon elle reste `warning` ou ses paramètres sont revus. Cela évite qu'une règle trop stricte rende rouges des journées saines.

## 4. Score qualité quotidien

- **Score global du jour** = lignes acceptées dans `sales_clean` / lignes reçues × 100. Un fichier rejeté vaut 0 %.
- **Score par dimension** = % des lignes reçues qui passent toutes les règles (`blocking` et `warning`) de cette dimension. Un échec `file` met la dimension concernée à 0 %.
- Couleur (appliquée au score global et à chaque dimension) :

| Couleur | Seuil | Ce qui se passe |
|---|---|---|
| Vert | ≥ 98 % | rien, visible au dashboard |
| Orange | 95 % à < 98 % | visible au dashboard, le Steward regarde à la revue quotidienne |
| Rouge | < 95 % | alerte A2 (§5) |

Les seuils sont provisoires (v1) et seront confirmés le 2 déc. sur le vrai fichier ; tout changement suit §8.

## 5. Matrice d'alerte

Les alertes sont écrites dans la table `alerts`, dans `alerts/alerts.log` et dans la console. En production, le même message partirait sur le canal d'astreinte de l'équipe (e-mail ou messagerie) ; le destinataire est toujours un **rôle**, jamais une adresse.

| ID | Événement | Condition | Niveau | Destinataires | Délai de prise en charge | Qui corrige | Statut |
|---|---|---|---|---|---|---|---|
| A1 | Fichier rejeté | règle `file` en échec ou > 10 % de lignes en quarantaine | P1 | custodian, lead, partner | 1 h ouvrée ; fichier corrigé avant le dépôt suivant | le partenaire renvoie, le Custodian rejoue | implémentée |
| A2 | Score rouge | score global < 95 % | P2 | steward, lead | le jour même | le Steward analyse les règles en échec, le Custodian applique les corrections | implémentée |
| A3 | Fichier absent | aucun fichier pour le jour attendu | P1 | custodian, partner | 1 h ouvrée | le partenaire dépose le fichier | documentée |
| A4 | Règle `warning` bruyante | une règle `warning` touche > 5 % des lignes du jour | P3 | steward | revue hebdomadaire | le Steward propose d'ajuster la règle (§8) | documentée |
| A5 | Quarantaine en souffrance | lignes au statut `new` depuis plus de 2 jours | P3 | steward, custodian | 2 jours ouvrés | le Steward décide, le Custodian corrige ou purge | documentée |

« Implémentée » = démontrée dans la démo ; « documentée » = engagement de la politique, prochaine étape technique.

## 6. Quarantaine et rejeu

- Cycle de vie d'une ligne : `new` (mise en quarantaine) → `fixed` (correction appliquée) → `replayed` (revalidée et déplacée dans `sales_clean`, avec `replayed_at`). Une ligne corrigée qui échoue encore reste en quarantaine.
- Une correction vient **de la source** (fichier renvoyé par le partenaire) ou d'une **erreur évidente et documentée** (ex. format de date). On n'invente jamais une valeur pour faire passer une règle.
- Le Steward décide si la ligne est fausse ou si la règle est trop stricte ; le Custodian applique la correction et rejoue (voir RACI).
- Accès : `sales_quarantine` contient les valeurs brutes ; seuls le Custodian et le Steward y accèdent en détail. Le dashboard n'affiche que `file_name`, `line_no`, `rule_ids_failed`, `reason` et des comptes.
- Conservation (cible production) : une ligne non corrigée après 30 jours est purgée et comptée dans le rapport mensuel.

## 7. Ownership des règles

- Chaque règle du catalogue a un `owner`, un `approved_by` et un `approved_on` non vides. L'owner est un **rôle** (`lead`, `steward`, `custodian`, `quality_privacy`, `partner`) ; la personne qui tient le rôle est indiquée dans `policy.toml`. Ainsi l'ownership survit à un changement d'équipe.
- L'owner répond à deux questions : « que veut dire cette règle ? » et « que fait-on d'une ligne qui la viole ? ».
- Répartition par défaut : règles de structure du fichier, de volume et de fraîcheur → `custodian` (contrat technique avec le partenaire) ; règles de sens métier (complétude, validité, cohérence, unicité) → `steward`.
- Toutes les règles sont approuvées par le Lead (`approved_by = lead`).

## 8. Changer une règle ou un seuil

**Qui approuve un changement de règle ? Le Lead, et seulement lui.**

1. **Proposer** : n'importe quel rôle (en général le Steward pour le sens, le Q&P pour le code, le partenaire via le Custodian).
2. **Préparer une Pull Request** qui contient, dans le même commit : la ligne du catalogue (`governance/rule_catalogue.csv`), l'expectation dans `quality/gx_suite.py` avec le même `rule_id`, et, si la sévérité change, l'impact mesuré sur les 7 derniers jours (combien de lignes changent de destination).
3. **Relire** : le Steward valide le sens métier, le Q&P le code ; les tests doivent être verts.
4. **Approuver** : le Lead approuve la PR (fichier `.github/CODEOWNERS`) et renseigne `approved_by = lead` et `approved_on`.
5. **Tracer** : la PR Git + la ligne du catalogue + une ligne dans le journal §11.

Cas particuliers :
- **Retrait** : la ligne est déplacée dans `governance/rule_catalogue_retired.csv` (mêmes colonnes). Un `rule_id` n'est jamais réutilisé.
- **Changement de seuil** : PR sur `governance/policy.toml` et §4 de ce document, Steward et Q&P consultés, Lead approuve.
- **Nouveau schéma du partenaire** (colonne en plus, en moins ou renommée) : la règle de schéma rejette le fichier (A1). Le nouveau schéma n'est accepté qu'après une PR approuvée qui met à jour le catalogue, le dictionnaire de données et la liste des colonnes attendues.
- **Urgence** : pendant un incident, le Custodian peut passer une règle `blocking` en `warning` pour 24 h maximum, en prévenant le Lead. Le changement est régularisé par une PR sous 24 h ou annulé.

## 9. Vie privée

DVF ne contient pas de noms, mais la DGFiP le considère comme contenant des données personnelles : adresse, parcelle, prix et date permettent de retrouver indirectement un vendeur ou un acheteur. L'article R112 A-3 du Livre des procédures fiscales interdit toute réutilisation permettant cette ré-identification, et les données ne doivent pas être indexables par les moteurs de recherche.

Mesures appliquées :
- **Minimisation** : seules les colonnes du dictionnaire de données sont chargées ; les colonnes d'adresse ne sont ni stockées ni affichées.
- **Logs et alertes** : uniquement `rule_id`, nombre de lignes, nom de fichier, jour et numéro de ligne. Jamais d'adresse, d'`id_parcelle`, de coordonnées ni de prix (`src/alert.py`, contrôlé par les tests).
- **Accès** : détail de la quarantaine réservé au Custodian et au Steward (§6).
- **Pas de publication** : le dashboard tourne en local (`localhost`), rien n'est exposé ni indexable.
- **Git** : le fichier complet du département n'est jamais commité ; seul un échantillon minimisé est dans `data/sample/`. Aucune donnée personnelle réelle n'est ajoutée.

## 10. Revue de la politique

Le Lead revoit cette politique chaque semaine avec la tendance du score sur 7 jours, les règles les plus déclenchées et les alertes A4/A5, et chaque fois qu'un seuil ou une règle change.

## 11. Journal des changements de règles et de seuils

| Date | Objet | Changement | Proposé par | Approuvé par | PR |
|---|---|---|---|---|---|
| 2026-12-01 | Politique | v1.0 : dimensions, sévérités, seuils, matrice d'alerte | lead | lead | |
| | Catalogue | v1 du catalogue de règles (R01 à R__) | steward | lead | |
