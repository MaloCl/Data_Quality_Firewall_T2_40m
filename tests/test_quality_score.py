"""Tests of the daily quality score (owner: Quality & Privacy).

Run: pytest -q tests/test_quality_score.py
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.db import get_connection  # noqa: E402
from src.ingest import ingest_file  # noqa: E402
from src.quality_score import color, compute_score, load_policy  # noqa: E402

BROKEN_LIVE = ROOT / "data" / "broken_live.csv"


# --- Colors follow the Lead's thresholds (policy.toml) -------------------------

def test_color_thresholds():
    policy = load_policy()
    green, orange = policy["score"]["green_min"], policy["score"]["orange_min"]
    assert color(green, policy) == "green"
    assert color(100, policy) == "green"
    assert color(green - 0.01, policy) == "orange"
    assert color(orange, policy) == "orange"
    assert color(orange - 0.01, policy) == "red"


# --- Score on a known case: broken_live.csv (50 rows) ----------------------------

@pytest.fixture()
def db(tmp_path):
    return tmp_path / "test.duckdb"  # temporary database, deleted after the test


def test_score_of_broken_live(db):
    ingest_file(BROKEN_LIVE, day=8, db_path=db, run_hooks=False)
    scores = compute_score(8, db)

    assert scores["global"] == 92.0        # 46 accepted / 50 received
    assert scores["validity"] == 92.0      # lines 5, 12, 23 + warning line 47
    assert scores["completeness"] == 98.0  # line 14: empty price (R08 warning)
    assert scores["consistency"] == 98.0   # line 37: département 71 (R11)
    assert scores["timeliness"] == 98.0    # line 23: sale in 2027 (R19)
    assert scores["uniqueness"] == 100.0


def test_scores_are_stored_with_their_color(db):
    ingest_file(BROKEN_LIVE, day=8, db_path=db, run_hooks=False)
    compute_score(8, db)
    compute_score(8, db)  # computing twice must not duplicate rows
    with get_connection(db, read_only=True) as con:
        rows = dict(con.execute(
            "SELECT dimension, color FROM quality_scores WHERE day = 8").fetchall())
    assert len(rows) == 6  # global + 5 dimensions
    assert rows["global"] == "red"
    assert rows["completeness"] == "green"


def test_rejected_file_scores_zero(db, tmp_path):
    broken = tmp_path / "renamed.csv"
    text = BROKEN_LIVE.read_text(encoding="utf-8")
    broken.write_text(text.replace("valeur_fonciere", "valeur_fonciere_eur", 1),
                      encoding="utf-8")
    ingest_file(broken, day=5, db_path=db, run_hooks=False)
    scores = compute_score(5, db)

    assert scores["global"] == 0.0
    assert scores["validity"] == 0.0  # R01 (schema) is a validity rule


def test_day_without_file_has_no_score(db):
    assert compute_score(42, db) == {}
