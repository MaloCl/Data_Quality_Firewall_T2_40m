"""Tests of the Streamlit dashboard (owner: Quality & Privacy).

Run: pytest -q tests/test_dashboard.py
"""
import sys
from functools import partial
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import src.ingest  # noqa: E402
from quality.gx_suite import validate  # noqa: E402
from src.alert import send_alert  # noqa: E402
from src.quality_score import compute_score  # noqa: E402

DASHBOARD = str(ROOT / "app" / "dashboard.py")
BROKEN_LIVE = ROOT / "data" / "broken_live.csv"
SENSITIVE_COLUMNS = ["adresse_numero", "adresse_nom_voie", "adresse_code_voie",
                     "id_parcelle", "longitude", "latitude", "valeur_fonciere"]


@pytest.fixture()
def app(tmp_path, monkeypatch):
    """Dashboard on a temporary DB: day 5 rejected (R01), day 8 = broken_live."""
    db = tmp_path / "test.duckdb"
    monkeypatch.setattr(src.ingest, "_load_hooks", lambda: (
        validate, partial(compute_score, db_path=db),
        partial(send_alert, db_path=db, log_path=tmp_path / "alerts.log")))
    renamed = tmp_path / "day_5.csv"
    renamed.write_text(BROKEN_LIVE.read_text(encoding="utf-8").replace(
        "valeur_fonciere", "valeur_fonciere_eur", 1), encoding="utf-8")
    src.ingest.ingest_file(renamed, 5, db_path=db)
    src.ingest.ingest_file(BROKEN_LIVE, 8, db_path=db)

    monkeypatch.setenv("FIREWALL_DB", str(db))
    return AppTest.from_file(DASHBOARD, default_timeout=120).run()


def test_dashboard_runs(app):
    assert not app.exception
    assert app.metric[0].label == "Score day 8"
    assert app.metric[0].value == "92%"


def test_latest_alert_is_shown(app):
    assert "day 8" in app.warning[0].value  # A2 (P2) of broken_live


def test_every_rule_is_shown_with_its_owner(app):
    rules = next(df.value for df in app.dataframe if "owner" in df.value.columns)
    assert len(rules) >= 15
    assert rules["owner"].str.strip().ne("").all()


def test_no_personal_data_on_screen(app):
    shown = " ".join(df.value.astype(str).to_csv() for df in app.dataframe)
    shown += " ".join(e.value for e in [*app.warning, *app.error, *app.caption])
    raw = pd.read_csv(BROKEN_LIVE, dtype=str, keep_default_na=False)
    for column in SENSITIVE_COLUMNS:
        for value in raw[column]:
            if len(value) >= 4:  # skip tiny values like "5" that match counts
                assert value not in shown, f"{column} value shown on the dashboard"
