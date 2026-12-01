# Data dictionary — geo-dvf, Côte-d'Or (21), 2024

Owner: Steward · v1.0 · 2026-12-01 · approved by: lead

One row of the file = one **disposition** of a **mutation** (sale) on one parcel, with at most one premises (`local`). A sale with several parcels or premises spans several rows sharing the same `id_mutation`.

**Storage rule (agreed with the Custodian):** every code (`code_postal`, `code_commune`, `code_departement`, `id_parcelle`, `numero_disposition`, `code_type_local`…) is stored as **text**, never as a number, to keep leading zeros (`01000`) and Corsican codes (`2A004`). Types below are the types in `sales_clean` (`src/db.py`); `sales_quarantine` keeps all 40 columns as raw text.

## Columns used by the firewall

| Column | Type | Unit / format | Example | Allowed values | Rules | Personal? |
|---|---|---|---|---|---|---|
| `id_mutation` | VARCHAR | `YYYY-n` | `2024-208751` | not empty | R03, R17 | no |
| `date_mutation` | DATE | ISO `YYYY-MM-DD` | `2024-03-15` | 2024-01-01 to 2024-12-31, never in the future | R04, R05, R06, R19 | indirect |
| `numero_disposition` | VARCHAR | 6 digits | `000001` | — | R17 | no |
| `nature_mutation` | VARCHAR | label | `Vente` | `Vente`, `Vente en l'état futur d'achèvement`, `Vente terrain à bâtir`, `Echange`, `Adjudication`, `Expropriation` | R07 | no |
| `valeur_fonciere` | DOUBLE | euros, whole sale (repeated on each row of the sale) | `126000` | > 0; may be empty (≈ 0.7%) | R08, R09 | indirect |
| `code_postal` | VARCHAR | 5 digits | `21000` | `^\d{5}$` | R10 | no |
| `code_commune` | VARCHAR | INSEE code, 5 chars | `21231` | starts with `21` | R18 | no |
| `nom_commune` | VARCHAR | label | `Dijon` | — | — | no |
| `code_departement` | VARCHAR | 2 chars | `21` | `21` only | R11 | no |
| `id_parcelle` | VARCHAR | 14 chars: commune (5) + prefix (3) + section (2) + number (4) | `21231000AB0123` | length 14 | R15 | **yes (indirect)** |
| `code_type_local` | VARCHAR | 1 digit | `2` | `1` to `4`, or empty | R20 | no |
| `type_local` | VARCHAR | label | `Appartement` | `Maison`, `Appartement`, `Dépendance`, `Local industriel. commercial ou assimilé`, or empty (land only) | R12, R20 | no |
| `surface_reelle_bati` | DOUBLE | m² | `75` | 1 to 10,000 (warning) | R13 | no |
| `nombre_pieces_principales` | INTEGER | count | `4` | 0 to 20 (0 for outbuildings and business premises) | R14 | no |
| `surface_terrain` | DOUBLE | m² | `663` | ≥ 0 | — | no |
| `longitude` | DOUBLE | WGS84 decimal degrees | `5.02` | 4.0 to 5.6 (Côte-d'Or box) | R16 | **yes (indirect)** |
| `latitude` | DOUBLE | WGS84 decimal degrees | `47.32` | 46.8 to 48.1 (Côte-d'Or box) | R16 | **yes (indirect)** |

## Other columns of the contract (checked by R01, not used by any row rule)

The file must still contain them, with these exact names (R01 rejects a missing, extra or renamed column):

- **Address** — `adresse_numero`, `adresse_suffixe`, `adresse_nom_voie`, `adresse_code_voie`: **personal (indirect)**. Minimisation (`quality_policy.md` §9, Lead decision of 1 Dec): **not stored in `sales_clean`**; kept as raw text only in `sales_quarantine`, where they are needed to fix a row and to check R17 on the full row (access: Custodian and Steward). Never in logs, alerts or the dashboard.
- **History** — `ancien_code_commune`, `ancien_nom_commune`, `ancien_id_parcelle`: filled only when a commune merged.
- **Co-ownership lots** — `numero_volume`, `lot1_numero` … `lot5_numero`, `lot1_surface_carrez` … `lot5_surface_carrez` (m², Carrez law), `nombre_lots` (INTEGER).
- **Land use** — `code_nature_culture`, `nature_culture`, `code_nature_culture_speciale`, `nature_culture_speciale`.

## Technical columns added by the pipeline

| Column | Table | Meaning |
|---|---|---|
| `file_name`, `day`, `line_no` | both | source file, simulated day, line in the CSV (header = line 1) |
| `loaded_at` | `sales_clean` | load timestamp |
| `rule_ids_failed`, `reason`, `status`, `quarantined_at`, `replayed_at` | `sales_quarantine` | failed rules (join to `governance/rule_catalogue.csv` for the owner), status `new` / `fixed` / `replayed` |
