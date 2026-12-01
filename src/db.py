"""DuckDB database setup for the Data Quality Firewall.

Owner: Custodian.

Creates data/firewall.duckdb with the 5 tables frozen in the shared
conventions (README.md, "Shared conventions"):

    sales_clean       valid DVF rows, typed, no address        (Custodian)
    sales_quarantine  rejected DVF rows, raw text              (Custodian)
    ingestion_log     one row per ingested file                (Custodian)
    quality_scores    daily score per dimension                (Q&P)
    alerts            alerts raised, never an address/parcel   (Q&P)

Usage:
    python src/db.py            # create missing tables (never deletes data)
    python src/db.py --reset    # delete the database and recreate it empty
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "firewall.duckdb"

# Columns of the geo-dvf file (data.gouv.fr), in CSV order, with their target
# type in sales_clean. Codes (postal code, commune, département, parcel...) stay
# VARCHAR to keep leading zeros and Corsican codes ("01000", "2A004").
# This is also the expected schema checked by the file-level schema rule (R01).
DVF_COLUMNS: dict[str, str] = {
    "id_mutation": "VARCHAR",
    "date_mutation": "DATE",
    "numero_disposition": "VARCHAR",
    "nature_mutation": "VARCHAR",
    "valeur_fonciere": "DOUBLE",
    "adresse_numero": "VARCHAR",
    "adresse_suffixe": "VARCHAR",
    "adresse_nom_voie": "VARCHAR",
    "adresse_code_voie": "VARCHAR",
    "code_postal": "VARCHAR",
    "code_commune": "VARCHAR",
    "nom_commune": "VARCHAR",
    "code_departement": "VARCHAR",
    "ancien_code_commune": "VARCHAR",
    "ancien_nom_commune": "VARCHAR",
    "id_parcelle": "VARCHAR",
    "ancien_id_parcelle": "VARCHAR",
    "numero_volume": "VARCHAR",
    "lot1_numero": "VARCHAR",
    "lot1_surface_carrez": "DOUBLE",
    "lot2_numero": "VARCHAR",
    "lot2_surface_carrez": "DOUBLE",
    "lot3_numero": "VARCHAR",
    "lot3_surface_carrez": "DOUBLE",
    "lot4_numero": "VARCHAR",
    "lot4_surface_carrez": "DOUBLE",
    "lot5_numero": "VARCHAR",
    "lot5_surface_carrez": "DOUBLE",
    "nombre_lots": "INTEGER",
    "code_type_local": "VARCHAR",
    "type_local": "VARCHAR",
    "surface_reelle_bati": "DOUBLE",
    "nombre_pieces_principales": "INTEGER",
    "code_nature_culture": "VARCHAR",
    "nature_culture": "VARCHAR",
    "code_nature_culture_speciale": "VARCHAR",
    "nature_culture_speciale": "VARCHAR",
    "surface_terrain": "DOUBLE",
    "longitude": "DOUBLE",
    "latitude": "DOUBLE",
}

# Privacy minimisation (quality_policy.md §9, data_dictionary.md): the address
# columns are required in the file (R01) and kept raw in sales_quarantine (needed
# to fix a row and for R17), but never stored in sales_clean.
ADDRESS_COLUMNS = ("adresse_numero", "adresse_suffixe", "adresse_nom_voie", "adresse_code_voie")
CLEAN_COLUMNS: dict[str, str] = {
    c: t for c, t in DVF_COLUMNS.items() if c not in ADDRESS_COLUMNS
}

TABLES = ["sales_clean", "sales_quarantine", "ingestion_log", "quality_scores", "alerts"]


def _dvf_columns_sql(typed: bool) -> str:
    """DVF columns for a CREATE TABLE: typed without the address (sales_clean),
    or all 40 as VARCHAR (raw text, sales_quarantine)."""
    columns = CLEAN_COLUMNS if typed else DVF_COLUMNS
    return ",\n    ".join(
        f"{name} {dtype if typed else 'VARCHAR'}" for name, dtype in columns.items()
    )


def _schema_sql() -> list[str]:
    return [
        # Valid rows. line_no is kept so that (file_name, line_no) is the
        # idempotency key: re-ingesting the same file never duplicates rows,
        # and a replayed row can be traced back to its original line.
        f"""
        CREATE TABLE IF NOT EXISTS sales_clean (
            {_dvf_columns_sql(typed=True)},
            file_name VARCHAR   NOT NULL,
            line_no   INTEGER   NOT NULL,
            day       INTEGER   NOT NULL,
            loaded_at TIMESTAMP NOT NULL DEFAULT current_timestamp,
            PRIMARY KEY (file_name, line_no)
        )
        """,
        # Rejected rows, kept as raw text (exactly as received) so they can be
        # fixed and then replayed by src/replay.py.
        f"""
        CREATE TABLE IF NOT EXISTS sales_quarantine (
            {_dvf_columns_sql(typed=False)},
            file_name       VARCHAR   NOT NULL,
            day             INTEGER   NOT NULL,
            line_no         INTEGER   NOT NULL,
            rule_ids_failed VARCHAR,
            reason          VARCHAR,
            status          VARCHAR   NOT NULL DEFAULT 'new'
                            CHECK (status IN ('new', 'fixed', 'replayed')),
            quarantined_at  TIMESTAMP NOT NULL DEFAULT current_timestamp,
            replayed_at     TIMESTAMP,
            PRIMARY KEY (file_name, line_no)
        )
        """,
        # One row per file; re-ingesting a file replaces its row.
        """
        CREATE TABLE IF NOT EXISTS ingestion_log (
            file_name        VARCHAR NOT NULL PRIMARY KEY,
            day              INTEGER NOT NULL,
            rows_in          INTEGER NOT NULL,
            rows_ok          INTEGER NOT NULL,
            rows_quarantined INTEGER NOT NULL,
            file_status      VARCHAR NOT NULL
                             CHECK (file_status IN ('accepted', 'rejected')),
            ingested_at      TIMESTAMP NOT NULL DEFAULT current_timestamp
        )
        """,
        # Filled by Q&P (src/quality_score.py). dimension = 'global' for the
        # daily score, otherwise one of the policy dimensions.
        """
        CREATE TABLE IF NOT EXISTS quality_scores (
            day       INTEGER NOT NULL,
            dimension VARCHAR NOT NULL,
            score     DOUBLE  NOT NULL,
            color     VARCHAR NOT NULL CHECK (color IN ('green', 'orange', 'red')),
            PRIMARY KEY (day, dimension)
        )
        """,
        # Filled by Q&P (src/alert.py). Privacy: message never contains an
        # address, a parcel id or a price; only rule_id, row counts, file name.
        """
        CREATE TABLE IF NOT EXISTS alerts (
            ts             TIMESTAMP NOT NULL DEFAULT current_timestamp,
            day            INTEGER,
            severity       VARCHAR   NOT NULL CHECK (severity IN ('P1', 'P2', 'P3')),
            rule_id        VARCHAR,
            recipient_role VARCHAR   NOT NULL,
            message        VARCHAR   NOT NULL
        )
        """,
    ]


def get_connection(db_path: Path | str = DB_PATH, read_only: bool = False):
    """Open a DuckDB connection (creates the data/ folder if needed)."""
    db_path = Path(db_path)
    if not read_only:
        db_path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(db_path), read_only=read_only)


def init_db(db_path: Path | str = DB_PATH, reset: bool = False) -> Path:
    """Create the 5 tables. With reset=True, start from an empty database."""
    db_path = Path(db_path)
    if reset:
        for f in (db_path, db_path.with_name(db_path.name + ".wal")):
            f.unlink(missing_ok=True)
    with get_connection(db_path) as con:
        for stmt in _schema_sql():
            con.execute(stmt)
    return db_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialise data/firewall.duckdb")
    parser.add_argument("--reset", action="store_true", help="delete and recreate the database")
    parser.add_argument("--db", default=str(DB_PATH), help="path to the DuckDB file")
    args = parser.parse_args()

    path = init_db(args.db, reset=args.reset)
    with get_connection(path, read_only=True) as con:
        tables = [r[0] for r in con.execute("SHOW TABLES").fetchall()]
    print(f"Database ready: {path}")
    print("Tables:", ", ".join(tables))


if __name__ == "__main__":
    main()
