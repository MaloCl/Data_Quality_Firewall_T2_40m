"""Build the 7 simulated daily drops and the live-demo broken file.

Owner: Steward.

    python scripts/make_days.py          # no argument needed (run_7_days.py calls it)
    python scripts/make_days.py --live   # also rebuild data/broken_live.csv (committed file)

Input : every CSV in data/sample/ (geo-dvf sample, Côte-d'Or 2024, see docs/data_source.md)
Output: data/landing/day_1.csv ... day_7.csv
        data/landing/manifest.csv   which line of which file breaks which rule (demo cheat sheet)
        data/broken_live.csv        the file injected live during the demo

Every injected defect is linked to a rule_id of governance/rule_catalogue.csv.
line_no follows src/ingest.py: line 1 is the header, the first data row is line 2.

The 7 days tell a story (global score = accepted rows / received rows):
    day 1  clean drop                                   -> green
    day 2  a few typos (negative price, 4-digit postcode) -> green
    day 3  dates and duplicates go wrong                -> orange
    day 4  rows from the wrong commune/département       -> red   (alert A2), file still accepted (< 10%)
    day 5  partner renamed valeur_fonciere               -> file rejected by R01 (alert A1)
    day 6  partner fixed the schema, some errors remain  -> orange
    day 7  back to normal                                -> green

The output is deterministic (fixed seed): same sample in, same files out.
"""

from __future__ import annotations

import csv
import random
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = ROOT / "data" / "sample"
LANDING = ROOT / "data" / "landing"
BROKEN_LIVE = ROOT / "data" / "broken_live.csv"
MANIFEST = LANDING / "manifest.csv"

SEED = 42
DAYS = 7
LIVE_ROWS = 50  # rows held out of the 7 days for broken_live.csv
RENAMED = ("valeur_fonciere", "valeur_fonciere_eur")  # day 5 schema break (R01)


# --------------------------------------------------------------------------
# Defect injectors: each one breaks exactly one rule on one row (in place).
# `needs` = column that must be filled for the defect to make sense.
# --------------------------------------------------------------------------

def _negative_price(r):
    r["valeur_fonciere"] = "-" + r["valeur_fonciere"]
    return "negative price"


def _postcode_4_digits(r):
    r["code_postal"] = r["code_postal"][1:]  # spreadsheet dropped the leading digit
    return "postcode with 4 digits"


def _future_date(r):
    r["date_mutation"] = "2027-" + r["date_mutation"][5:]
    return "sale date in the future"


def _french_date_format(r):
    y, m, d = r["date_mutation"].split("-")
    r["date_mutation"] = f"{d}/{m}/{y}"
    return "date written DD/MM/YYYY"


def _missing_id(r):
    r["id_mutation"] = None
    return "id_mutation empty"


def _missing_date(r):
    r["date_mutation"] = None
    return "date_mutation empty"


def _other_departement(r):
    r["code_departement"] = "71"  # Saône-et-Loire row in a Côte-d'Or feed
    return "code_departement is 71, not 21"


def _commune_other_departement(r):
    r["code_commune"] = "25" + r["code_commune"][2:]
    return "code_commune does not start with 21"


def _unknown_nature(r):
    r["nature_mutation"] = "Donation"
    return "unknown nature_mutation 'Donation'"


def _short_parcel(r):
    r["id_parcelle"] = r["id_parcelle"][:13]
    return "id_parcelle with 13 characters"


def _date_previous_year(r):
    r["date_mutation"] = "2023-" + r["date_mutation"][5:]
    return "sale dated 2023, outside the covered year"


def _huge_surface(r):
    r["surface_reelle_bati"] = "50000"
    return "built surface 50,000 m2 (warning)"


def _swapped_coordinates(r):
    r["longitude"], r["latitude"] = r["latitude"], r["longitude"]
    return "longitude and latitude swapped (warning)"


def _too_many_rooms(r):
    r["nombre_pieces_principales"] = "45"
    return "45 main rooms (warning)"


def _unknown_premises(r):
    r["type_local"] = "Chateau"
    return "unknown type_local 'Chateau' (warning)"


INJECTORS = {
    # name: (rule_id, column that must be filled, function)
    "negative_price": ("R09", "valeur_fonciere", _negative_price),
    "postcode_4": ("R10", "code_postal", _postcode_4_digits),
    "future_date": ("R06", "date_mutation", _future_date),
    "french_date": ("R05", "date_mutation", _french_date_format),
    "missing_id": ("R03", "id_mutation", _missing_id),
    "missing_date": ("R04", "date_mutation", _missing_date),
    "other_dept": ("R11", "code_departement", _other_departement),
    "commune_dept": ("R18", "code_commune", _commune_other_departement),
    "unknown_nature": ("R07", "nature_mutation", _unknown_nature),
    "short_parcel": ("R15", "id_parcelle", _short_parcel),
    "previous_year": ("R19", "date_mutation", _date_previous_year),
    "huge_surface": ("R13", "surface_reelle_bati", _huge_surface),
    "swapped_coords": ("R16", "longitude", _swapped_coordinates),
    "many_rooms": ("R14", "nombre_pieces_principales", _too_many_rooms),
    "unknown_premises": ("R12", "type_local", _unknown_premises),
}

# How many rows of each defect per day. "duplicates" = rows delivered twice (R17).
PLAN: dict[int, dict[str, int]] = {
    1: {},
    2: {"negative_price": 3, "postcode_4": 2},
    3: {"future_date": 4, "french_date": 3, "missing_id": 3, "duplicates": 4,
        "huge_surface": 2},
    4: {"other_dept": 8, "commune_dept": 6, "unknown_nature": 5, "short_parcel": 6,
        "missing_date": 5, "huge_surface": 3, "swapped_coords": 5},
    5: {"negative_price": 2},  # + renamed column: the whole file is rejected anyway
    6: {"negative_price": 4, "previous_year": 4, "postcode_4": 4,
        "unknown_premises": 3, "many_rooms": 2},
    7: {"negative_price": 1, "many_rooms": 2},
}

# broken_live.csv: 4 blocking rows out of 50 (8%): accepted, red score, alert A2.
# Line 5 is the easy one to fix live (negative price -> remove the minus sign).
LIVE_PLAN = [  # (line_no, defect)
    (5, "negative_price"),
    (12, "postcode_4"),
    (23, "future_date"),
    (37, "other_dept"),
    (44, "huge_surface"),
]


# --------------------------------------------------------------------------

def load_sample() -> pd.DataFrame:
    files = sorted(SAMPLE_DIR.glob("*.csv"))
    if not files:
        raise SystemExit(f"No CSV in {SAMPLE_DIR.relative_to(ROOT)}: add the DVF sample first "
                         "(see docs/data_source.md).")
    df = pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False, na_values=[""])
                    for f in files], ignore_index=True)
    # Raw DVF repeats some rows verbatim (about 7% in 2024). The base must be
    # clean so that every duplicate in the output is one we injected (R17).
    df = df.drop_duplicates().sample(frac=1, random_state=SEED).reset_index(drop=True)
    return df.astype(object).where(df.notna(), None)


def inject(rows: list[dict], plan: dict[str, int], rng: random.Random) -> list[tuple]:
    """Apply the day's plan in place. Returns [(row_object, rule_id, description)]."""
    used: set[int] = set()
    defects = []
    for name, count in plan.items():
        if name == "duplicates":
            continue
        rule_id, needs, func = INJECTORS[name]
        candidates = [i for i, r in enumerate(rows) if i not in used and r.get(needs)]
        for i in rng.sample(candidates, count):
            used.add(i)
            defects.append((rows[i], rule_id, func(rows[i])))
    # Duplicates: copy untouched rows and insert the copy at a random place.
    for _ in range(plan.get("duplicates", 0)):
        i = rng.choice([i for i in range(len(rows)) if i not in used])
        used.add(i)
        copy = dict(rows[i])
        rows.insert(rng.randrange(len(rows) + 1), copy)
        defects.append((copy, "R17", "same row delivered twice"))
    return defects


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=columns).to_csv(path, index=False, encoding="utf-8",
                                               lineterminator="\n")


def manifest_rows(file_name: str, rows: list[dict], defects: list[tuple]) -> list[dict]:
    line_of = {id(r): i + 2 for i, r in enumerate(rows)}  # header = line 1
    out = [{"file_name": file_name, "line_no": line_of[id(r)], "rule_id": rid,
            "defect": desc} for r, rid, desc in defects]
    return sorted(out, key=lambda d: d["line_no"])


def main() -> None:
    base = load_sample()
    columns = list(base.columns)
    records = base.to_dict("records")
    live, days_pool = records[:LIVE_ROWS], records[LIVE_ROWS:]
    rng = random.Random(SEED)

    manifest: list[dict] = []
    size = len(days_pool) // DAYS
    for day in range(1, DAYS + 1):
        rows = [dict(r) for r in days_pool[(day - 1) * size: day * size]]
        defects = inject(rows, PLAN[day], rng)
        cols = list(columns)
        name = f"day_{day}.csv"
        if day == 5:
            cols = [RENAMED[1] if c == RENAMED[0] else c for c in cols]
            for r in rows:
                r[RENAMED[1]] = r.pop(RENAMED[0])
            manifest.append({"file_name": name, "line_no": 1, "rule_id": "R01",
                             "defect": f"column {RENAMED[0]} renamed {RENAMED[1]}: file rejected"})
        write_csv(LANDING / name, rows, cols)
        manifest += manifest_rows(name, rows, defects)
        print(f"{name}: {len(rows)} rows, {len(defects)} injected defects")

    # Live demo file. It is committed, so it is only rebuilt on request
    # (--live): the README names its broken lines.
    if "--live" in sys.argv or not BROKEN_LIVE.exists():
        live_rows = [dict(r) for r in live]
        live_defects, used = [], set()
        for line_no, name in LIVE_PLAN:
            rule_id, needs, func = INJECTORS[name]
            # First row at or after the planned line whose target column is filled.
            i = next(i for i in range(line_no - 2, len(live_rows))
                     if i not in used and live_rows[i].get(needs))
            used.add(i)
            r = live_rows[i]
            before = r[needs]
            live_defects.append((r, rule_id, f"{func(r)} (fix: {needs}={before})"))
        write_csv(BROKEN_LIVE, live_rows, columns)
        live_manifest = manifest_rows(BROKEN_LIVE.name, live_rows, live_defects)
        manifest += live_manifest
        print(f"{BROKEN_LIVE.name}: {len(live_rows)} rows, {len(live_defects)} injected defects")
        for d in live_manifest:
            print(f"  line {d['line_no']}: {d['rule_id']} {d['defect']}")

    with open(MANIFEST, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["file_name", "line_no", "rule_id", "defect"])
        w.writeheader()
        w.writerows(manifest)
    print(f"Manifest: {MANIFEST.relative_to(ROOT)} ({len(manifest)} defects)")


if __name__ == "__main__":
    main()
