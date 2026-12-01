"""Great Expectations suite of the Data Quality Firewall.

Owner: Quality & Privacy.

Builds one expectation per rule of governance/rule_catalogue.csv, tagged with
its rule_id. Parameters are read from the catalogue, not written here.

validate(df) -> {
    "file_failures": ["R01", ...],               # file-level rules failed
    "row_failures":  {row_index: ["R09", ...]},  # rules failed by each row
    "rule_counts":   {"R09": 1, ...},            # rows failed per rule
}
"""

from __future__ import annotations

import csv
import json
import os
import sys
from datetime import datetime
from functools import lru_cache
from pathlib import Path

os.environ.setdefault("GX_ANALYTICS_ENABLED", "False")  # offline, no telemetry

import great_expectations as gx  # noqa: E402
import great_expectations.expectations as gxe  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.db import DVF_COLUMNS  # noqa: E402

CATALOGUE_PATH = ROOT / "governance" / "rule_catalogue.csv"

DUPLICATE_RULE_ID = "R17"
DATE_COLUMN = "date_mutation"
PARSED_DATE_COLUMN = "date_mutation_as_date"  # parsed copy, for date ranges
NUMERIC_COLUMNS = [c for c, t in DVF_COLUMNS.items() if t in ("DOUBLE", "INTEGER")]

# Special values used in the catalogue's `parameters` column
ALL_COLUMNS_TOKENS = {"src/db.py DVF_COLUMNS", "all DVF_COLUMNS"}
TODAY_TOKEN = "today"


# --- Catalogue -> expectations ----------------------------------------------

def load_catalogue(path: Path = CATALOGUE_PATH) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return [{k: (v or "").strip() for k, v in row.items()} for row in csv.DictReader(f)]


def _expectation_class(gx_name: str):
    """expect_column_values_to_not_be_null -> ExpectColumnValuesToNotBeNull"""
    class_name = "".join(part.capitalize() for part in gx_name.split("_"))
    try:
        return getattr(gxe, class_name)
    except AttributeError:
        raise ValueError(f"unknown GX expectation in the catalogue: {gx_name}") from None


def _as_datetime(value):
    if value == TODAY_TOKEN:
        return datetime.combine(datetime.now().date(), datetime.max.time())
    return datetime.fromisoformat(value)


def _resolve(params: dict) -> dict:
    """Replace the special values of the catalogue by real values."""
    out = {}
    for key, value in params.items():
        if isinstance(value, str) and value in ALL_COLUMNS_TOKENS:
            value = list(DVF_COLUMNS)
        elif key == "value_pairs_set":
            value = [tuple(pair) for pair in value]
        out[key] = value
    return out


def _columns(rule: dict) -> list[str]:
    return [c.strip() for c in rule["column"].split(",") if c.strip()]


def expectations_for_rule(rule: dict) -> list:
    """GX expectation(s) of one catalogue rule."""
    cls = _expectation_class(rule["gx_expectation"])
    params = _resolve(json.loads(rule["parameters"] or "{}"))
    meta = {"rule_id": rule["rule_id"], "owner": rule["owner"],
            "severity": rule["severity"], "dimension": rule["dimension"]}
    columns = _columns(rule)
    name = rule["gx_expectation"]

    # Whole table: R01, R02, R17
    if name.startswith("expect_table_") or name.startswith("expect_compound_"):
        return [cls(**params, meta=meta)]

    # Pair of columns: R20
    if name.startswith("expect_column_pair_"):
        return [cls(column_A=columns[0], column_B=columns[1], **params, meta=meta)]

    # Several columns: R16 (longitude, latitude)
    if len(columns) > 1:
        return [cls(column=c, **params[c], meta=meta) for c in columns]

    column = columns[0]
    # Date ranges (R06, R19) are compared as dates, not as text
    if column == DATE_COLUMN and name == "expect_column_values_to_be_between":
        column = PARSED_DATE_COLUMN
        params = {k: _as_datetime(v) if k in ("min_value", "max_value") else v
                  for k, v in params.items()}
    return [cls(column=column, **params, meta=meta)]


@lru_cache(maxsize=1)
def _context():
    """In-memory GX context, created once."""
    context = gx.get_context(mode="ephemeral")
    try:  # hide GX progress bars
        from great_expectations.data_context.types.base import ProgressBarsConfig
        context.variables.progress_bars = ProgressBarsConfig(globally=False)
    except Exception:
        pass
    return context


@lru_cache(maxsize=1)
def _suites() -> tuple[gx.ExpectationSuite, gx.ExpectationSuite]:
    """Two suites: file-level rules and row-level rules."""
    _context()  # GX needs a context before building a suite
    file_suite = gx.ExpectationSuite(name="dvf_firewall_file")
    row_suite = gx.ExpectationSuite(name="dvf_firewall_rows")
    for rule in load_catalogue():
        target = file_suite if rule["severity"] == "file" else row_suite
        for expectation in expectations_for_rule(rule):
            target.add_expectation(expectation)
    return file_suite, row_suite


def build_suite() -> list:
    """All expectations (used by the traceability test)."""
    file_suite, row_suite = _suites()
    return [*file_suite.expectations, *row_suite.expectations]


# --- Validation ---------------------------------------------------------------

@lru_cache(maxsize=1)
def _batch_definition():
    asset = _context().data_sources.add_pandas("dvf").add_dataframe_asset("daily_drop")
    return asset.add_batch_definition_whole_dataframe("whole_file")


def _run(suite: gx.ExpectationSuite, df: pd.DataFrame):
    batch = _batch_definition().get_batch(batch_parameters={"dataframe": df})
    return batch.validate(suite, result_format="COMPLETE").results


def _typed_view(df: pd.DataFrame) -> pd.DataFrame:
    """Copy of the file with numbers and dates converted (invalid -> empty)."""
    view = df.copy()
    for column in NUMERIC_COLUMNS:
        if column in view.columns:
            view[column] = pd.to_numeric(view[column], errors="coerce")
    if DATE_COLUMN in view.columns:
        view[PARSED_DATE_COLUMN] = pd.to_datetime(
            view[DATE_COLUMN], format="%Y-%m-%d", errors="coerce")
    return view


def validate(df: pd.DataFrame) -> dict:
    """Validate one daily file (see the contract at the top)."""
    file_failures: list[str] = []
    row_failures: dict[int, list[str]] = {}
    rule_counts: dict[str, int] = {}
    file_suite, row_suite = _suites()

    # 1. File rules first: if the schema is broken, row rules are skipped
    for result in _run(file_suite, df):
        if not result.success:
            file_failures.append(result.expectation_config.meta["rule_id"])
    if file_failures:
        return {"file_failures": sorted(set(file_failures)), "row_failures": {},
                "rule_counts": {}}

    # 2. Row rules
    duplicate_copy = df[list(DVF_COLUMNS)].duplicated(keep="first")
    for result in _run(row_suite, _typed_view(df)):
        rule_id = result.expectation_config.meta["rule_id"]
        if result.exception_info.get("raised_exception"):
            file_failures.append(rule_id)  # rule crashed: reject the file
            continue
        indexes = result.result.get("unexpected_index_list") or []
        if rule_id == DUPLICATE_RULE_ID:
            # Keep only the copies, the first occurrence is valid (D12)
            indexes = [i for i in indexes if duplicate_copy.loc[i]]
        for i in indexes:
            ids = row_failures.setdefault(int(i), [])
            if rule_id not in ids:  # R16 has two expectations
                ids.append(rule_id)
        rule_counts[rule_id] = rule_counts.get(rule_id, 0) + len(indexes)

    return {"file_failures": sorted(set(file_failures)),
            "row_failures": {i: sorted(ids) for i, ids in sorted(row_failures.items())},
            "rule_counts": {r: n for r, n in sorted(rule_counts.items()) if n}}


# --- Command line (checks only) ---------------------------------------------

def main() -> None:
    if len(sys.argv) < 2:
        expectations = build_suite()
        for e in expectations:
            m = e.meta
            target = getattr(e, "column", None) or getattr(e, "column_A", None) or "table"
            print(f"{m['rule_id']}  {m['severity']:8}  {m['owner']:10}  "
                  f"{type(e).__name__}({target})")
        print(f"{len(expectations)} expectations, "
              f"{len({e.meta['rule_id'] for e in expectations})} rules")
        return

    from src.ingest import read_raw_csv
    df, problems = read_raw_csv(Path(sys.argv[1]))
    if problems:
        print("read problems:", "; ".join(problems))
    result = validate(df)
    print(f"{len(df)} rows | file failures: {result['file_failures'] or 'none'}")
    for rule_id, n in result["rule_counts"].items():
        print(f"  {rule_id}: {n} row(s)")
    for i, ids in result["row_failures"].items():
        print(f"  line {i + 2}: {', '.join(ids)}")  # line 1 = header


if __name__ == "__main__":
    main()
