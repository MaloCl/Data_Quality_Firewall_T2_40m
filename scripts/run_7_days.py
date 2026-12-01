"""Ingest the 7 simulated days, one after the other.

Owner: Custodian.

    python scripts/run_7_days.py            # reset the database, then day_1 ... day_7
    python scripts/run_7_days.py --keep     # keep the existing database
    python scripts/run_7_days.py --regen    # regenerate the landing files first

The daily files data/landing/day_N.csv are produced by scripts/make_days.py
(Steward) from data/sample/. If they are missing, make_days.py is run first.
Each day goes through src/ingest.py (validation, quarantine, score, alert).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.db import DB_PATH, TABLES, get_connection, init_db  # noqa: E402
from src.ingest import ingest_file  # noqa: E402

LANDING = ROOT / "data" / "landing"
MAKE_DAYS = ROOT / "scripts" / "make_days.py"


def ensure_landing_files(landing: Path, days: int, regen: bool) -> None:
    missing = [d for d in range(1, days + 1) if not (landing / f"day_{d}.csv").exists()]
    if not (regen or missing):
        return
    if not MAKE_DAYS.exists():
        if len(missing) == days:
            sys.exit(f"No landing file day_1..{days}.csv in {landing} and "
                     f"{MAKE_DAYS.relative_to(ROOT)} (Steward) is not delivered yet.")
        return  # some days missing: they are skipped with a warning
    print(f"Generating landing files with {MAKE_DAYS.relative_to(ROOT)} ...")
    subprocess.run([sys.executable, str(MAKE_DAYS)], cwd=ROOT, check=True)


def run_days(landing: Path, days: int, db_path: Path | str, keep: bool) -> list[dict]:
    init_db(db_path, reset=not keep)
    results = []
    for day in range(1, days + 1):
        path = landing / f"day_{day}.csv"
        print(f"\n=== Day {day}: {path.name} ===")
        if not path.exists():
            # Alert A3 (file_missing) is documented but not implemented (policy §5).
            print(f"  WARNING: {path.name} missing, day skipped")
            continue
        s = ingest_file(path, day, db_path)
        print(f"  {s['file_status'].upper():8} in={s['rows_in']} ok={s['rows_ok']} "
              f"quarantined={s['rows_quarantined']}")
        results.append(s)
    return results


def print_summary(db_path: Path | str) -> None:
    with get_connection(db_path, read_only=True) as con:
        print("\n=== ingestion_log ===")
        print(con.execute("""
            SELECT day, file_name, rows_in, rows_ok, rows_quarantined, file_status
            FROM ingestion_log ORDER BY day, file_name
        """).df().to_string(index=False))
        counts = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES}
    print("\n=== table row counts ===")
    for table, n in counts.items():
        print(f"  {table:18} {n}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest data/landing/day_1..7.csv")
    parser.add_argument("--days", type=int, default=7, help="number of days (default 7)")
    parser.add_argument("--landing", default=str(LANDING), help="folder of day_N.csv files")
    parser.add_argument("--db", default=str(DB_PATH), help="path to the DuckDB file")
    parser.add_argument("--keep", action="store_true", help="do not reset the database first")
    parser.add_argument("--regen", action="store_true",
                        help="regenerate the landing files with make_days.py")
    args = parser.parse_args()

    landing = Path(args.landing)
    ensure_landing_files(landing, args.days, args.regen)
    run_days(landing, args.days, args.db, args.keep)
    print_summary(args.db)


if __name__ == "__main__":
    main()
