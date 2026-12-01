"""Tests of the alerts and of the privacy rule (owner: Quality & Privacy).

Run: pytest -q tests/test_alert.py
"""
import sys
from functools import partial
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import src.ingest  # noqa: E402
from quality.gx_suite import validate  # noqa: E402
from src.alert import alert_for, send_alert  # noqa: E402
from src.db import get_connection  # noqa: E402
from src.quality_score import compute_score, load_policy  # noqa: E402

BROKEN_LIVE = ROOT / "data" / "broken_live.csv"
SENSITIVE_COLUMNS = ["adresse_numero", "adresse_nom_voie", "adresse_code_voie",
                     "id_parcelle", "longitude", "latitude", "valeur_fonciere"]


@pytest.fixture()
def run(tmp_path, monkeypatch):
    """Ingest a file with the real pipeline, into a temporary DB and log."""
    db, log = tmp_path / "test.duckdb", tmp_path / "alerts.log"
    monkeypatch.setattr(src.ingest, "_load_hooks", lambda: (
        validate,
        partial(compute_score, db_path=db),
        partial(send_alert, db_path=db, log_path=log)))

    def _run(path, day):
        src.ingest.ingest_file(path, day, db_path=db)
        with get_connection(db, read_only=True) as con:
            alerts = con.execute("SELECT * FROM alerts").df()
        return alerts, (log.read_text(encoding="utf-8") if log.exists() else "")
    return _run


def _renamed_file(tmp_path):
    path = tmp_path / "day_5.csv"
    text = BROKEN_LIVE.read_text(encoding="utf-8")
    path.write_text(text.replace("valeur_fonciere", "valeur_fonciere_eur", 1), encoding="utf-8")
    return path


def _clean_file(tmp_path):
    df = pd.read_csv(BROKEN_LIVE, dtype=str, keep_default_na=False)
    defect_lines = [5, 12, 14, 23, 37, 47]
    path = tmp_path / "day_1.csv"
    df.drop(index=[line - 2 for line in defect_lines]).to_csv(path, index=False)
    return path


# --- Alert matrix --------------------------------------------------------------

def test_red_score_sends_a2_to_steward_and_lead(run):
    alerts, log = run(BROKEN_LIVE, 8)
    a2 = alert_for("score_red", load_policy())
    assert set(alerts["severity"]) == {a2["level"]}
    assert sorted(alerts["recipient_role"]) == sorted(a2["recipients"])
    assert "R09" in alerts["rule_id"].iloc[0]
    assert "A2" in log


def test_rejected_file_sends_a1_to_custodian_lead_partner(run, tmp_path):
    alerts, log = run(_renamed_file(tmp_path), 5)
    a1 = alert_for("file_rejected", load_policy())
    assert set(alerts["severity"]) == {a1["level"]}
    assert sorted(alerts["recipient_role"]) == sorted(a1["recipients"])
    assert set(alerts["rule_id"]) == {"R01"}
    assert "A2" not in log  # no double alert for a rejected file


def test_green_day_sends_no_alert(run, tmp_path):
    alerts, log = run(_clean_file(tmp_path), 1)
    assert alerts.empty
    assert log == ""


# --- Privacy: no personal data in alerts and logs (quality_policy.md §9) -------

def test_alerts_contain_no_personal_data(run, tmp_path):
    run(BROKEN_LIVE, 8)                             # A2
    alerts, log = run(_renamed_file(tmp_path), 5)  # A1 (alerts holds both)
    text = " ".join(alerts["message"]) + " " + log

    df = pd.read_csv(BROKEN_LIVE, dtype=str, keep_default_na=False)
    for column in SENSITIVE_COLUMNS:
        for value in df[column]:
            if len(value) >= 4:  # skip tiny values like "5" that match counts
                assert value not in text, f"{column} value found in an alert"
