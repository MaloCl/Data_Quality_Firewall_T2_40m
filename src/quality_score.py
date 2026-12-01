"""Daily quality score of the Data Quality Firewall.

Owner: Quality & Privacy.

Rules from quality_policy.md §4, thresholds from governance/policy.toml:
- global score    = rows accepted / rows received x 100 (rejected file = 0%)
- dimension score = % of received rows passing all rules of that dimension
                    (blocking and warning). A failed file rule sets its
                    dimension to 0% for that file.
- color           = green >= green_min, orange >= orange_min, red below

Result written in the quality_scores table (dimension = 'global' + one row
per dimension). Called by src/ingest.py after each file.

Usage:
    python src/quality_score.py            # recompute every ingested day
    python src/quality_score.py --day 4    # recompute one day
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from quality.gx_suite import load_catalogue, validate  # noqa: E402
from src.db import DB_PATH, DVF_COLUMNS, get_connection, init_db  # noqa: E402

POLICY_PATH = ROOT / "governance" / "policy.toml"
FILE_RULES_IN_REASON = re.compile(r"file rejected \(([^)]*)\)")  # set by ingest.py


# --- Policy (single place where policy.toml is read by Q&P) -------------------

def load_policy(path: Path = POLICY_PATH) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


def color(score: float, policy: dict | None = None) -> str:
    """Color of a score according to the Lead's thresholds."""
    thresholds = (policy or load_policy())["score"]
    if score >= thresholds["green_min"]:
        return "green"
    if score >= thresholds["orange_min"]:
        return "orange"
    return "red"


# --- Failed rules of each row of the day ---------------------------------------

def _as_raw_text(df: pd.DataFrame) -> pd.DataFrame:
    """Typed rows of sales_clean back to the raw text format of validate()."""
    raw = df.reindex(columns=list(DVF_COLUMNS))  # missing columns -> empty
    return raw.apply(lambda col: col.map(lambda v: None if pd.isna(v) else str(v)))


def _failed_rules_per_row(con, day: int) -> list[set[str]]:
    """One set of failed rule_ids per received row of the day."""
    rows: list[set[str]] = []

    # Quarantined rows: their rules are stored by ingest.py
    quarantine = con.execute("""
        SELECT rule_ids_failed, reason FROM sales_quarantine WHERE day = ?
    """, [day]).df()
    for rule_ids, reason in zip(quarantine["rule_ids_failed"], quarantine["reason"]):
        ids = set(rule_ids.split(",")) if isinstance(rule_ids, str) and rule_ids else set()
        match = FILE_RULES_IN_REASON.search(reason or "")
        if match:  # whole file rejected by a file rule (R01, R02)
            ids |= {r.strip() for r in match.group(1).split(",")}
        rows.append(ids)

    # Accepted rows: warnings are not stored, so validate them again.
    # Replayed rows are skipped, they were already counted in quarantine.
    clean = con.execute("""
        SELECT * REPLACE (CAST(date_mutation AS VARCHAR) AS date_mutation)
        FROM sales_clean c
        WHERE c.day = ? AND NOT EXISTS (
            SELECT 1 FROM sales_quarantine q
            WHERE q.file_name = c.file_name AND q.line_no = c.line_no)
    """, [day]).df()
    if len(clean):
        failures = validate(_as_raw_text(clean))["row_failures"]
        rows += [set(failures.get(i, [])) for i in range(len(clean))]
    return rows


# --- Score -------------------------------------------------------------------

def compute_score(day: int, db_path: Path | str = DB_PATH) -> dict[str, float]:
    """Compute and store the scores of one day. Returns {dimension: score}."""
    policy = load_policy()
    dimension_of = {r["rule_id"]: r["dimension"] for r in load_catalogue()}

    init_db(db_path)
    with get_connection(db_path) as con:
        n_files, rows_in, rows_ok = con.execute("""
            SELECT count(*), coalesce(sum(rows_in), 0), coalesce(sum(rows_ok), 0)
            FROM ingestion_log WHERE day = ?
        """, [day]).fetchone()
        if n_files == 0:
            return {}  # nothing ingested that day

        failed = _failed_rules_per_row(con, day)
        scores = {"global": 100.0 * rows_ok / rows_in if rows_in else 0.0}
        for dimension in policy["dimensions"]:
            n_failed = sum(1 for ids in failed
                           if any(dimension_of.get(r) == dimension for r in ids))
            scores[dimension] = 100.0 * (rows_in - n_failed) / rows_in if rows_in else 0.0
        scores = {d: round(s, 2) for d, s in scores.items()}

        con.execute("DELETE FROM quality_scores WHERE day = ?", [day])  # idempotent
        con.executemany(
            "INSERT INTO quality_scores (day, dimension, score, color) VALUES (?, ?, ?, ?)",
            [[day, d, s, color(s, policy)] for d, s in scores.items()])

    print(f"  score day {day}: {scores['global']:g}% {color(scores['global'], policy)}")
    return scores


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute the daily quality scores")
    parser.add_argument("--day", type=int, help="only this day (default: every day)")
    parser.add_argument("--db", default=str(DB_PATH), help="path to the DuckDB file")
    args = parser.parse_args()

    if args.day is not None:
        days = [args.day]
    else:
        with get_connection(args.db, read_only=True) as con:
            days = [d for (d,) in con.execute(
                "SELECT DISTINCT day FROM ingestion_log ORDER BY day").fetchall()]
    for day in days:
        compute_score(day, args.db)


if __name__ == "__main__":
    main()
