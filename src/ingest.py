"""Ingestion pipeline of the Data Quality Firewall.

Owner: Custodian.

    python src/ingest.py <file.csv> --day N

Flow (README "Shared conventions", quality_policy.md §3 and §6):

  1. Read the CSV as raw text (every column VARCHAR) so that a broken file
     never crashes the read.
  2. Schema contract (rule R01, checked here): the columns must be exactly
     the expected DVF columns (src/db.py DVF_COLUMNS). A missing, extra or
     renamed column, or a wrong separator, rejects the whole file.
  3. Call validate(df) from quality/gx_suite.py (Q&P). Until it exists, a
     stub that returns "everything OK" is used.
  4. File-level failure (a `file` rule) or more than max_quarantined_pct of
     rows failing a `blocking` rule (policy.toml) -> the whole file goes to
     sales_quarantine and file_status = 'rejected'.
     Otherwise rows failing a `blocking` rule -> sales_quarantine
     (status 'new'), all other rows (including `warning` ones) -> sales_clean.
  5. Write one row in ingestion_log, then call compute_score() and
     send_alert() (Q&P; stubs until delivered).

Idempotent: re-ingesting the same file first removes its previous rows
(key: file_name + line_no), so nothing is ever duplicated.

Privacy (quality_policy.md §9): the console output and the `reason` column
only contain rule_ids, column names and row counts, never a value.

Contracts with Q&P
------------------
validate(df) -> {"file_failures": ["R01", ...],
                 "row_failures": {row_index: ["R09", "R10"], ...}}
    (a 2-tuple (file_failures, row_failures) is accepted too). row_index is
    the DataFrame index (0 = first data row).
compute_score(day: int) -> None
send_alert(day: int, ingestion: dict) -> None
    ingestion = the ingestion_log row + "file_rule_ids" (list) + "reason".
"""

from __future__ import annotations

import argparse
import csv
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # allow "python src/ingest.py" from anywhere
    sys.path.insert(0, str(ROOT))

from src.db import DB_PATH, CLEAN_COLUMNS, DVF_COLUMNS, get_connection, init_db  # noqa: E402

CATALOGUE_PATH = ROOT / "governance" / "rule_catalogue.csv"
POLICY_PATH = ROOT / "governance" / "policy.toml"

SCHEMA_RULE_ID = "R01"  # expect_table_columns_to_match_set
EMPTY_FILE_RULE_ID = "R02"  # expect_table_row_count_to_be_between
DEFAULT_MAX_QUARANTINED_PCT = 10.0
UNKNOWN_SEVERITY = "blocking"  # fail safe: an unknown rule blocks the row


# --------------------------------------------------------------------------
# Plug-in points from the other roles (stubs until they are delivered)
# --------------------------------------------------------------------------

def _stub_validate(df: pd.DataFrame) -> dict:
    """Stub of Q&P's validate(): everything passes."""
    return {"file_failures": [], "row_failures": {}}


def _stub_compute_score(day: int) -> None:
    print(f"  [stub] compute_score(day={day}) not delivered yet by Q&P")


def _stub_send_alert(day: int, ingestion: dict) -> None:
    if ingestion["file_status"] == "rejected":
        print(f"  [stub] ALERT P1 file_rejected: {ingestion['file_name']} "
              f"(rules {ingestion['file_rule_ids']}) -> custodian, lead, partner")


def _load_hooks() -> tuple[Callable, Callable, Callable]:
    try:
        from quality.gx_suite import validate
    except ImportError:
        validate = _stub_validate
        print("  [stub] quality/gx_suite.py validate() not found, using stub")
    try:
        from src.quality_score import compute_score
    except ImportError:
        compute_score = _stub_compute_score
    try:
        from src.alert import send_alert
    except ImportError:
        send_alert = _stub_send_alert
    return validate, compute_score, send_alert


# --------------------------------------------------------------------------
# Governance inputs
# --------------------------------------------------------------------------

def load_severities(path: Path = CATALOGUE_PATH) -> dict[str, str]:
    """rule_id -> severity (file / blocking / warning) from the Steward's catalogue."""
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {r["rule_id"].strip(): r["severity"].strip() for r in csv.DictReader(f)}


def load_max_quarantined_pct(path: Path = POLICY_PATH) -> float:
    if not path.exists():
        return DEFAULT_MAX_QUARANTINED_PCT
    with open(path, "rb") as f:
        policy = tomllib.load(f)
    return float(policy.get("file_rejection", {}).get(
        "max_quarantined_pct", DEFAULT_MAX_QUARANTINED_PCT))


# --------------------------------------------------------------------------
# Steps
# --------------------------------------------------------------------------

def read_raw_csv(path: Path) -> tuple[pd.DataFrame, list[str]]:
    """Read every column as text. Returns (df, file-level problems)."""
    problems: list[str] = []
    opts = dict(dtype=str, keep_default_na=False, na_values=[""], encoding="utf-8")
    try:
        df = pd.read_csv(path, **opts)
    except pd.errors.EmptyDataError:
        return pd.DataFrame(columns=list(DVF_COLUMNS)), ["empty file"]
    except pd.errors.ParserError:
        # Rows with a wrong number of fields: keep the readable ones, reject the file.
        df = pd.read_csv(path, on_bad_lines="skip", engine="python", **opts)
        problems.append("malformed rows (wrong number of fields)")
    except UnicodeDecodeError:
        df = pd.read_csv(path, **{**opts, "encoding": "latin-1"})
        problems.append("file is not UTF-8")
    df.columns = [str(c).strip() for c in df.columns]
    return df.reset_index(drop=True), problems


def check_schema(df: pd.DataFrame) -> list[str]:
    """Schema contract (R01): exactly the expected DVF columns, in any order."""
    expected, actual = set(DVF_COLUMNS), set(df.columns)
    problems = []
    if missing := sorted(expected - actual):
        problems.append(f"missing columns: {', '.join(missing)}")
    if extra := sorted(actual - expected):
        shown = ", ".join(extra[:5]) + (" ..." if len(extra) > 5 else "")
        problems.append(f"unexpected columns: {shown}")
    if len(df.columns) != len(actual):
        problems.append("duplicated column names")
    return problems


def normalise_validation(result) -> tuple[list[str], dict[int, list[str]]]:
    """Accept validate()'s dict or 2-tuple and return (file_ids, {row: ids})."""
    if isinstance(result, dict):
        file_ids = result.get("file_failures", [])
        rows = result.get("row_failures", {})
    else:
        file_ids, rows = result
    rows = {int(i): sorted(set(ids)) for i, ids in (rows or {}).items() if ids}
    return sorted(set(file_ids or [])), rows


def ingest_file(path: str | Path, day: int, db_path: Path | str = DB_PATH,
                run_hooks: bool = True) -> dict:
    """Ingest one landing file. Returns the ingestion_log row as a dict."""
    path = Path(path)
    file_name = path.name
    validate, compute_score, send_alert = _load_hooks()
    severities = load_severities()
    max_pct = load_max_quarantined_pct()

    # 1-2. Raw read + schema contract
    df, read_problems = read_raw_csv(path)
    schema_problems = read_problems + check_schema(df)
    file_rule_ids: list[str] = [SCHEMA_RULE_ID] if schema_problems else []
    if len(df) == 0:
        file_rule_ids.append(EMPTY_FILE_RULE_ID)
        schema_problems.append("no data rows")

    # 3. GX validation (only when the schema is right, otherwise GX may crash)
    row_failures: dict[int, list[str]] = {}
    if not schema_problems:
        gx_file_ids, row_failures = normalise_validation(validate(df))
        file_rule_ids += gx_file_ids

    # 4. Decide where each row goes
    def sev(rule_id: str) -> str:
        return severities.get(rule_id, UNKNOWN_SEVERITY)

    blocking_rows = {i for i, ids in row_failures.items()
                     if any(sev(r) in ("blocking", "file") for r in ids)}
    rows_in = len(df)
    blocking_pct = 100.0 * len(blocking_rows) / rows_in if rows_in else 0.0

    if file_rule_ids:
        file_status = "rejected"
        reason = f"file rejected ({', '.join(sorted(set(file_rule_ids)))}): " + \
                 "; ".join(schema_problems or ["file-level rule failed"])
    elif blocking_pct > max_pct:
        file_status = "rejected"
        reason = (f"file rejected: {blocking_pct:.1f}% of rows fail a blocking rule "
                  f"(> {max_pct:g}%)")
    else:
        file_status = "accepted"
        reason = ""

    quarantined = set(range(rows_in)) if file_status == "rejected" else blocking_rows

    def row_reason(i: int) -> str:
        if file_status == "rejected":
            return reason
        return "; ".join(f"{r} ({sev(r)})" for r in row_failures[i])

    # Build the frame written to DuckDB: expected DVF columns only (extra
    # columns of a broken file are dropped, missing ones become NULL).
    out = df.reindex(columns=list(DVF_COLUMNS))
    out = out.loc[:, ~out.columns.duplicated()]
    out["line_no"] = out.index + 2  # line 1 of the CSV is the header
    out["rule_ids_failed"] = [",".join(row_failures.get(i, [])) or None for i in out.index]
    out["reason"] = [row_reason(i) if i in quarantined else None for i in out.index]
    out["to_quarantine"] = [i in quarantined for i in out.index]

    raw_cols = ", ".join(DVF_COLUMNS)
    # sales_clean: no address columns (privacy minimisation, see src/db.py)
    clean_cols = ", ".join(CLEAN_COLUMNS)
    typed_cols = ", ".join(f"TRY_CAST({c} AS {t}) AS {c}" for c, t in CLEAN_COLUMNS.items())
    summary = {
        "file_name": file_name,
        "day": day,
        "rows_in": rows_in,
        "rows_ok": rows_in - len(quarantined),
        "rows_quarantined": len(quarantined),
        "file_status": file_status,
    }

    init_db(db_path)  # tables exist even on a fresh clone
    with get_connection(db_path) as con:
        con.register("incoming", out)
        con.execute("BEGIN TRANSACTION")
        try:
            # Idempotency: forget everything previously loaded from this file.
            for table in ("sales_clean", "sales_quarantine", "ingestion_log"):
                con.execute(f"DELETE FROM {table} WHERE file_name = ?", [file_name])
            con.execute(f"""
                INSERT INTO sales_clean ({clean_cols}, file_name, line_no, day, loaded_at)
                SELECT {typed_cols}, ?, line_no, ?, current_timestamp
                FROM incoming WHERE NOT to_quarantine
            """, [file_name, day])
            con.execute(f"""
                INSERT INTO sales_quarantine ({raw_cols}, file_name, day, line_no,
                    rule_ids_failed, reason, status, quarantined_at, replayed_at)
                SELECT {raw_cols}, ?, ?, line_no, rule_ids_failed, reason,
                    'new', current_timestamp, NULL
                FROM incoming WHERE to_quarantine
            """, [file_name, day])
            con.execute("""
                INSERT INTO ingestion_log (file_name, day, rows_in, rows_ok,
                    rows_quarantined, file_status, ingested_at)
                VALUES (?, ?, ?, ?, ?, ?, current_timestamp)
            """, list(summary.values()))
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        finally:
            con.unregister("incoming")

    # 5. Score + alert (Q&P). Our connection is closed: they open their own.
    if run_hooks:
        compute_score(day=day)
        send_alert(day=day, ingestion={**summary,
                                       "file_rule_ids": sorted(set(file_rule_ids)),
                                       "reason": reason})
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest one DVF landing file")
    parser.add_argument("file", help="CSV file, e.g. data/landing/day_1.csv")
    parser.add_argument("--day", type=int, required=True, help="simulated day number")
    parser.add_argument("--db", default=str(DB_PATH), help="path to the DuckDB file")
    parser.add_argument("--no-hooks", action="store_true",
                        help="skip compute_score() and send_alert()")
    args = parser.parse_args()

    if not Path(args.file).exists():
        parser.error(f"file not found: {args.file}")
    s = ingest_file(args.file, args.day, args.db, run_hooks=not args.no_hooks)
    print(f"{s['file_name']} (day {s['day']}): {s['file_status'].upper()} | "
          f"in={s['rows_in']} ok={s['rows_ok']} quarantined={s['rows_quarantined']}")


if __name__ == "__main__":
    main()
