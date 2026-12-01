"""Contrôles de cohérence du pack gouvernance (owner : Owner & Lead).

Vérifie que la politique, sa configuration, le RACI et le catalogue de règles
disent la même chose. Lancer : pytest -q tests/test_governance.py
"""
import csv
import re
import tomllib
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GOV = ROOT / "governance"
CATALOGUE = GOV / "rule_catalogue.csv"
CATALOGUE_COLUMNS = [
    "rule_id", "dimension", "column", "description_metier", "expectation_gx",
    "parametres", "severity", "owner", "approved_by", "approved_on",
]


@pytest.fixture(scope="module")
def policy():
    with open(GOV / "policy.toml", "rb") as f:
        return tomllib.load(f)


@pytest.fixture(scope="module")
def catalogue():
    if not CATALOGUE.exists():
        pytest.skip("rule_catalogue.csv pas encore livré par le Steward")
    with open(CATALOGUE, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames, list(reader)


# --- RACI -------------------------------------------------------------------

def raci_rows():
    """Lignes du tableau RACI : [n°, activité, Lead, Steward, Custodian, Q&P, Partenaire]."""
    rows = []
    for line in (GOV / "RACI.md").read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0].isdigit():
            rows.append(cells)
    return rows


def test_raci_has_activities():
    assert len(raci_rows()) >= 6


@pytest.mark.parametrize("row", raci_rows(), ids=lambda r: f"activite_{r[0]}")
def test_raci_exactly_one_accountable(row):
    roles = row[2:]
    accountable = [c for c in roles if "A" in c.split("/")]
    assert len(accountable) == 1, f"Activité {row[0]} ({row[1]}) : {len(accountable)} A au lieu de 1"


@pytest.mark.parametrize("row", raci_rows(), ids=lambda r: f"activite_{r[0]}")
def test_raci_someone_does_the_work(row):
    assert any("R" in c.split("/") for c in row[2:]), f"Activité {row[0]} : aucun R"


# --- Politique ----------------------------------------------------------------

def test_score_thresholds_are_ordered(policy):
    s = policy["score"]
    assert 0 < s["orange_min"] < s["green_min"] <= 100


def test_policy_document_matches_config(policy):
    """Les seuils écrits dans quality_policy.md sont ceux de policy.toml."""
    doc = (GOV / "quality_policy.md").read_text(encoding="utf-8")
    fmt = lambda x: f"{x:g} %"
    for value in (policy["score"]["green_min"], policy["score"]["orange_min"],
                  policy["file_rejection"]["max_quarantined_pct"]):
        assert fmt(value) in doc, f"Seuil {fmt(value)} absent de quality_policy.md"


def test_alert_recipients_are_known_roles(policy):
    roles = set(policy["roles"])
    for alert in policy["alerts"]:
        assert alert["recipients"], f"{alert['id']} sans destinataire"
        unknown = set(alert["recipients"]) - roles
        assert not unknown, f"{alert['id']} : rôles inconnus {unknown}"


def test_alert_ids_unique(policy):
    ids = [a["id"] for a in policy["alerts"]]
    assert len(ids) == len(set(ids))


# --- Catalogue de règles (livré par le Steward) --------------------------------

def test_catalogue_columns(catalogue):
    fieldnames, _ = catalogue
    assert fieldnames == CATALOGUE_COLUMNS


def test_catalogue_has_15_rules(catalogue):
    _, rules = catalogue
    assert len(rules) >= 15


def test_rule_ids_unique_and_well_formed(catalogue):
    _, rules = catalogue
    ids = [r["rule_id"] for r in rules]
    assert all(re.fullmatch(r"R\d{2,3}", i) for i in ids), ids
    assert len(ids) == len(set(ids)), "rule_id en double"
    retired = GOV / "rule_catalogue_retired.csv"
    if retired.exists():
        with open(retired, newline="", encoding="utf-8") as f:
            reused = set(ids) & {r["rule_id"] for r in csv.DictReader(f)}
        assert not reused, f"rule_id retirés réutilisés : {reused}"


def test_every_rule_conforms_to_policy(catalogue, policy):
    _, rules = catalogue
    roles = set(policy["roles"])
    for r in rules:
        rid = r["rule_id"]
        assert r["severity"] in policy["severities"], f"{rid} : sévérité {r['severity']!r}"
        assert r["dimension"] in policy["dimensions"], f"{rid} : dimension {r['dimension']!r}"
        assert r["owner"] in roles, f"{rid} : owner {r['owner']!r} n'est pas un rôle connu"
        assert r["approved_by"] == "lead", f"{rid} : non approuvée par le Lead"
        date.fromisoformat(r["approved_on"])  # lève une erreur si la date est invalide
        assert r["description_metier"].strip(), f"{rid} : pas de sens métier"


def test_every_dimension_has_a_rule(catalogue, policy):
    _, rules = catalogue
    missing = set(policy["dimensions"]) - {r["dimension"] for r in rules}
    assert not missing, f"Dimensions sans règle : {missing}"


def test_file_level_rules_exist(catalogue):
    _, rules = catalogue
    assert any(r["severity"] == "file" for r in rules), "aucune règle de schéma/fichier"
