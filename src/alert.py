"""Alerts of the Data Quality Firewall.

Owner: Quality & Privacy.

Alert matrix from quality_policy.md §5 (levels and recipients in policy.toml):
- A1 (file_rejected): the file is rejected            -> P1
- A2 (score_red):     the global score of the day is red -> P2
  (not sent for a rejected file: A1 already covers it)

Each alert is written to the `alerts` table (one row per recipient role),
to alerts/alerts.log and to the console. No network: the demo runs offline.

Privacy (quality_policy.md §9): messages only contain rule_ids, row counts,
file name, day and score. Never a value of a row (address, parcel, price...).
"""

from __future__ import annotations

import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.db import DB_PATH, get_connection, init_db  # noqa: E402
from src.quality_score import color, load_policy  # noqa: E402

LOG_PATH = ROOT / "alerts" / "alerts.log"


def alert_for(event: str, policy: dict) -> dict:
    """Row of the alert matrix (policy.toml) for one event."""
    for alert in policy["alerts"]:
        if alert["event"] == event:
            return alert
    raise KeyError(f"event {event!r} is not in the alert matrix")


def _quarantined_rules(con, file_name: str) -> Counter:
    """How many quarantined rows of the file fail each rule."""
    counts = Counter()
    for (rule_ids,) in con.execute(
            "SELECT rule_ids_failed FROM sales_quarantine WHERE file_name = ?",
            [file_name]).fetchall():
        counts.update(r for r in (rule_ids or "").split(",") if r)
    return counts


def _day_score(con, day: int, ingestion: dict) -> float:
    """Global score of the day (quality_scores), or of the file if not computed."""
    row = con.execute("SELECT score FROM quality_scores WHERE day = ? AND dimension = 'global'",
                      [day]).fetchone()
    if row:
        return row[0]
    return 100.0 * ingestion["rows_ok"] / ingestion["rows_in"] if ingestion["rows_in"] else 0.0


def _write(alert: dict, day: int, rule_id: str | None, message: str,
           db_path, log_path: Path) -> dict:
    ts = datetime.now()  # full precision: two alerts in the same second stay ordered
    recipients = alert["recipients"]
    with get_connection(db_path) as con:
        con.executemany(
            "INSERT INTO alerts (ts, day, severity, rule_id, recipient_role, message) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [[ts, day, alert["level"], rule_id, role, message] for role in recipients])

    line = (f"{ts:%Y-%m-%d %H:%M:%S} {alert['level']} {alert['id']} day={day} rule={rule_id or '-'} "
            f"to={','.join(recipients)} | {message}")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(f"  ALERT {alert['level']} {alert['id']} -> {', '.join(recipients)}: {message}")
    return {"id": alert["id"], "severity": alert["level"], "rule_id": rule_id,
            "recipients": recipients, "message": message}


def send_alert(day: int, ingestion: dict, db_path: Path | str = DB_PATH,
               log_path: Path = LOG_PATH) -> list[dict]:
    """Raise the alerts of one ingested file. Returns the alerts sent."""
    policy = load_policy()
    file_name = ingestion["file_name"]
    init_db(db_path)

    # A1: file rejected
    if ingestion["file_status"] == "rejected":
        rule_ids = ",".join(ingestion.get("file_rule_ids") or [])
        cause = f"rules {rule_ids} failed" if rule_ids else \
                "more than the allowed share of rows fail a blocking rule"
        message = (f"File {file_name} (day {day}) rejected: {cause}. "
                   f"{ingestion['rows_in']} rows quarantined, none loaded. "
                   f"The partner must resend a corrected file.")
        return [_write(alert_for("file_rejected", policy), day, rule_ids or None,
                       message, db_path, log_path)]

    # A2: global score of the day is red
    with get_connection(db_path, read_only=True) as con:
        score = _day_score(con, day, ingestion)
        rules = _quarantined_rules(con, file_name)
    if color(score, policy) != "red":
        return []

    top = ", ".join(f"{r} ({n})" for r, n in rules.most_common(5)) or "warnings only"
    message = (f"Day {day} quality score {score:g}% is red "
               f"(< {policy['score']['orange_min']:g}%). File {file_name}: "
               f"{ingestion['rows_quarantined']}/{ingestion['rows_in']} rows quarantined. "
               f"Rules: {top}.")
    return [_write(alert_for("score_red", policy), day, ",".join(sorted(rules)) or None,
                   message, db_path, log_path)]
