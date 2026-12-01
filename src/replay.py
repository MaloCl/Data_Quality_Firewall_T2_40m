"""Replay of fixed quarantined rows.

Owner: Custodian.

Row lifecycle (quality_policy.md §6):
    new  --(fix: correction applied)-->  fixed  --(run: revalidated)-->  replayed
A fixed row that still fails goes back to `new` and stays in quarantine.

Commands:
    python src/replay.py list [--file day_2.csv] [--status new] [--show-values]
        Show quarantined rows (file, line, rules failed, status).
        --show-values also prints the values of the columns of the failed rules
        (quarantine details: Custodian and Steward only, §6).

    python src/replay.py fix --file day_2.csv --line 5 --set valeur_fonciere=125000 [--set ...]
        Correct one row (an SQL UPDATE) and mark it `fixed`. Use NULL to empty a value.

    python src/replay.py fix --from-csv corrections.csv
        Bulk correction: a CSV with file_name, line_no and the corrected columns.

    python src/replay.py run [--file day_2.csv]
        Revalidate every `fixed` row with the same validate() as ingestion.
        Rows that pass -> sales_clean, quarantine status = 'replayed' + replayed_at.
        Rows that still fail -> back to 'new' with the new rule_ids and reason.

Equivalent of `fix` in plain SQL:
    UPDATE sales_quarantine SET valeur_fonciere = '125000', status = 'fixed'
    WHERE file_name = 'day_2.csv' AND line_no = 5;
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.db import DB_PATH, CLEAN_COLUMNS, DVF_COLUMNS, get_connection, init_db  # noqa: E402
from src.ingest import (  # noqa: E402
    CATALOGUE_PATH, _load_hooks, load_severities, normalise_validation)

KEY = ["file_name", "line_no"]


# --------------------------------------------------------------------------
# list
# --------------------------------------------------------------------------

def _rule_columns() -> dict[str, list[str]]:
    """rule_id -> DVF columns it checks (from the catalogue's `column` field)."""
    if not CATALOGUE_PATH.exists():
        return {}
    with open(CATALOGUE_PATH, newline="", encoding="utf-8") as f:
        return {r["rule_id"].strip(): [c for c in re.split(r"[,;\s]+", r["column"])
                                       if c in DVF_COLUMNS]
                for r in csv.DictReader(f)}


def list_quarantine(db_path=DB_PATH, file_name=None, status=None,
                    show_values=False) -> pd.DataFrame:
    sql = "SELECT * FROM sales_quarantine WHERE 1=1"
    params = []
    if file_name:
        sql += " AND file_name = ?"; params.append(file_name)
    if status:
        sql += " AND status = ?"; params.append(status)
    sql += " ORDER BY day, file_name, line_no"
    with get_connection(db_path, read_only=True) as con:
        df = con.execute(sql, params).df()

    out = df[["file_name", "day", "line_no", "status", "rule_ids_failed", "reason"]].copy()
    if show_values:
        rule_cols = _rule_columns()

        def values(row) -> str:
            cols = []
            for rid in (row["rule_ids_failed"] or "").split(","):
                cols += [c for c in rule_cols.get(rid, []) if c not in cols]
            return ", ".join(f"{c}={row[c]!r}" for c in cols)

        out["values"] = df.apply(values, axis=1) if len(df) else []
    return out


# --------------------------------------------------------------------------
# fix
# --------------------------------------------------------------------------

def _parse_assignments(assignments: list[str]) -> dict[str, str | None]:
    changes = {}
    for a in assignments:
        col, sep, value = a.partition("=")
        col = col.strip()
        if not sep or col not in DVF_COLUMNS:
            raise ValueError(f"invalid --set {a!r}: expected <dvf_column>=<value>")
        changes[col] = None if value.strip().upper() == "NULL" else value
    return changes


def fix_row(file_name: str, line_no: int, changes: dict[str, str | None],
            db_path=DB_PATH) -> None:
    """Apply a correction to one quarantined row and mark it `fixed`."""
    # Column names are whitelisted against DVF_COLUMNS; values are parameters.
    set_sql = ", ".join(f"{c} = ?" for c in changes)
    with get_connection(db_path) as con:
        found = con.execute(
            f"UPDATE sales_quarantine SET {set_sql}{', ' if set_sql else ''}status = 'fixed' "
            "WHERE file_name = ? AND line_no = ? AND status IN ('new', 'fixed') "
            "RETURNING line_no",
            [*changes.values(), file_name, line_no]).fetchall()
    if not found:
        raise LookupError(f"no quarantined row {file_name}:{line_no} with status new/fixed")


def fix_from_csv(path: str | Path, db_path=DB_PATH) -> int:
    """Bulk correction from a CSV: file_name, line_no + corrected DVF columns."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""])
    df.columns = [c.strip() for c in df.columns]
    if not set(KEY) <= set(df.columns):
        raise ValueError("the CSV needs file_name and line_no columns")
    unknown = set(df.columns) - set(KEY) - set(DVF_COLUMNS)
    if unknown:
        raise ValueError(f"unknown columns in the CSV: {sorted(unknown)}")
    df["line_no"] = df["line_no"].astype(int)
    cols = [c for c in df.columns if c in DVF_COLUMNS]
    set_sql = "".join(f"{c} = f.{c}, " for c in cols)
    with get_connection(db_path) as con:
        con.register("fixes", df)
        n = len(con.execute(
            f"UPDATE sales_quarantine q SET {set_sql}status = 'fixed' FROM fixes f "
            "WHERE q.file_name = f.file_name AND q.line_no = f.line_no "
            "AND q.status IN ('new', 'fixed') RETURNING q.line_no").fetchall())
        con.unregister("fixes")
    return n


# --------------------------------------------------------------------------
# run
# --------------------------------------------------------------------------

def _cast_errors_sql() -> str:
    """SQL expression listing the typed columns whose raw value can't be cast."""
    checks = [f"CASE WHEN {c} IS NOT NULL AND TRY_CAST({c} AS {t}) IS NULL THEN '{c}' END"
              for c, t in DVF_COLUMNS.items() if t != "VARCHAR"]
    return f"concat_ws(', ', {', '.join(checks)})"


def replay(db_path=DB_PATH, file_name: str | None = None) -> dict:
    """Revalidate `fixed` rows; move those that pass to sales_clean."""
    init_db(db_path)
    validate, _, _ = _load_hooks()
    severities = load_severities()

    sql = f"SELECT *, {_cast_errors_sql()} AS cast_errors FROM sales_quarantine WHERE status = 'fixed'"
    params = []
    if file_name:
        sql += " AND file_name = ?"; params.append(file_name)
    with get_connection(db_path, read_only=True) as con:
        fixed = con.execute(sql + " ORDER BY file_name, line_no", params).df()
    if fixed.empty:
        return {"fixed": 0, "replayed": 0, "still_failing": 0}

    # Same validation as ingestion, on the fixed rows only. File-level results
    # (row count, ...) are ignored: they make no sense on a handful of rows.
    fixed = fixed.reset_index(drop=True)
    dvf = fixed[list(DVF_COLUMNS)].astype(object).where(fixed[list(DVF_COLUMNS)].notna(), None)
    _, row_failures = normalise_validation(validate(dvf))

    def blocking(ids: list[str]) -> list[str]:
        return [r for r in ids if severities.get(r, "blocking") in ("blocking", "file")]

    passed, failed = [], []
    for i, row in fixed.iterrows():
        rules = blocking(row_failures.get(i, []))
        cast_err = row["cast_errors"]
        if not rules and not cast_err:
            passed.append(i)
            continue
        parts = [f"{r} ({severities.get(r, 'blocking')})" for r in rules]
        if cast_err:
            parts.append(f"invalid type: {cast_err}")
        # Keep the original rule_ids if the new failure is only a type error,
        # so the row can still be traced back to its rule and owner.
        failed.append({"file_name": row["file_name"], "line_no": int(row["line_no"]),
                       "rule_ids_failed": ",".join(row_failures.get(i, []))
                                          or row["rule_ids_failed"],
                       "reason": "replay failed: " + "; ".join(parts)})

    # sales_clean: no address columns (privacy minimisation, see src/db.py)
    clean_cols = ", ".join(CLEAN_COLUMNS)
    typed_cols = ", ".join(f"TRY_CAST({c} AS {t})" for c, t in CLEAN_COLUMNS.items())
    ok = fixed.loc[passed, [*CLEAN_COLUMNS, "file_name", "line_no", "day"]]
    ko = pd.DataFrame(failed, columns=["file_name", "line_no", "rule_ids_failed", "reason"])

    with get_connection(db_path) as con:
        con.register("ok_rows", ok)
        con.register("ko_rows", ko)
        con.execute("BEGIN TRANSACTION")
        try:
            # Keeps the original file_name, line_no and day: full traceability.
            con.execute(f"""
                INSERT OR REPLACE INTO sales_clean ({clean_cols}, file_name, line_no, day, loaded_at)
                SELECT {typed_cols}, file_name, line_no, day, current_timestamp FROM ok_rows
            """)
            con.execute("""
                UPDATE sales_quarantine q SET status = 'replayed', replayed_at = current_timestamp
                FROM ok_rows o WHERE q.file_name = o.file_name AND q.line_no = o.line_no
            """)
            con.execute("""
                UPDATE sales_quarantine q SET status = 'new',
                    rule_ids_failed = k.rule_ids_failed, reason = k.reason
                FROM ko_rows k WHERE q.file_name = k.file_name AND q.line_no = k.line_no
            """)
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        finally:
            con.unregister("ok_rows")
            con.unregister("ko_rows")

    return {"fixed": len(fixed), "replayed": len(passed), "still_failing": len(failed),
            "failures": failed}


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Fix and replay quarantined rows")
    parser.add_argument("--db", default=str(DB_PATH), help="path to the DuckDB file")
    sub = parser.add_subparsers(dest="cmd")

    p_list = sub.add_parser("list", help="show quarantined rows")
    p_list.add_argument("--file", help="only this file_name (e.g. day_2.csv)")
    p_list.add_argument("--status", choices=["new", "fixed", "replayed"])
    p_list.add_argument("--show-values", action="store_true",
                        help="print the values of the failed rules' columns")

    p_fix = sub.add_parser("fix", help="correct quarantined rows and mark them fixed")
    p_fix.add_argument("--file", help="file_name of the row (e.g. day_2.csv)")
    p_fix.add_argument("--line", type=int, help="line_no of the row")
    p_fix.add_argument("--set", action="append", default=[], metavar="COL=VALUE",
                       help="corrected value (repeatable); NULL empties it")
    p_fix.add_argument("--from-csv", help="CSV with file_name, line_no + corrected columns")

    p_run = sub.add_parser("run", help="revalidate fixed rows and replay those that pass")
    p_run.add_argument("--file", help="only this file_name")

    args = parser.parse_args()
    cmd = args.cmd or "run"

    if cmd == "list":
        df = list_quarantine(args.db, args.file, args.status, args.show_values)
        if df.empty:
            print("Quarantine is empty.")
        else:
            with pd.option_context("display.max_rows", 200, "display.width", 200,
                                   "display.max_colwidth", 80):
                print(df.to_string(index=False))

    elif cmd == "fix":
        try:
            if args.from_csv:
                n = fix_from_csv(args.from_csv, args.db)
                print(f"{n} row(s) marked fixed from {args.from_csv}")
            else:
                if not (args.file and args.line):
                    parser.error("fix needs --file and --line (or --from-csv)")
                fix_row(args.file, args.line, _parse_assignments(args.set), args.db)
                cols = ", ".join(c.partition("=")[0] for c in args.set) or "no column changed"
                print(f"{args.file}:{args.line} marked fixed ({cols})")
        except (LookupError, ValueError) as e:
            sys.exit(f"error: {e}")

    else:
        r = replay(args.db, getattr(args, "file", None))
        print(f"Replay: {r['fixed']} fixed row(s) -> {r['replayed']} replayed to sales_clean, "
              f"{r['still_failing']} still failing (back to 'new')")
        for f in r.get("failures", []):
            print(f"  {f['file_name']}:{f['line_no']}  {f['reason']}")


if __name__ == "__main__":
    main()
