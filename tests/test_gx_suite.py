"""Tests of the GX suite (owner: Quality & Privacy).

Run: pytest -q tests/test_gx_suite.py
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quality.gx_suite import build_suite, load_catalogue, validate  # noqa: E402
from src.ingest import read_raw_csv  # noqa: E402

BROKEN_LIVE = ROOT / "data" / "broken_live.csv"


@pytest.fixture(scope="module")
def catalogue():
    return {r["rule_id"]: r for r in load_catalogue()}


@pytest.fixture(scope="module")
def broken_live():
    df, problems = read_raw_csv(BROKEN_LIVE)
    assert not problems
    return df


# --- Traceability: every expectation goes back to a rule and its owner -------

def test_at_least_15_expectations():
    assert len(build_suite()) >= 15


def test_every_expectation_has_a_rule_with_an_owner(catalogue):
    for expectation in build_suite():
        rule_id = expectation.meta.get("rule_id")
        assert rule_id, f"{type(expectation).__name__} has no rule_id"
        assert rule_id in catalogue, f"{rule_id} is not in the catalogue"
        assert catalogue[rule_id]["owner"], f"{rule_id} has no owner"


def test_every_catalogue_rule_is_coded(catalogue):
    coded = {e.meta["rule_id"] for e in build_suite()}
    missing = set(catalogue) - coded
    assert not missing, f"rules without expectation: {sorted(missing)}"


# --- validate() on the live demo file ----------------------------------------

def test_broken_live_rows(broken_live):
    """Same lines as the README table (line = index + 2)."""
    result = validate(broken_live)
    lines = {i + 2: ids for i, ids in result["row_failures"].items()}
    assert result["file_failures"] == []
    assert lines[5] == ["R09"]
    assert lines[12] == ["R10"]
    assert lines[23] == ["R06", "R19"]
    assert lines[37] == ["R11"]
    assert lines[47] == ["R13"]


def test_renamed_column_rejects_the_file(broken_live):
    df = broken_live.rename(columns={"valeur_fonciere": "valeur_fonciere_eur"})
    result = validate(df)
    assert "R01" in result["file_failures"]
    assert result["row_failures"] == {}


def test_empty_file_is_rejected(broken_live):
    assert "R02" in validate(broken_live.iloc[0:0])["file_failures"]


def test_duplicate_only_flags_the_copy(broken_live):
    df = broken_live.iloc[[0, 1, 0]].reset_index(drop=True)  # row 0 delivered twice
    rows = validate(df)["row_failures"]
    assert "R17" not in rows.get(0, [])  # the original enters
    assert "R17" in rows[2]               # the copy is quarantined
