"""Dashboard of the Data Quality Firewall (Streamlit).

Owner: Quality & Privacy.

    streamlit run app/dashboard.py

Shows the latest alerts, the daily score trend, the score per dimension and,
for every rule, its owner and the rows it sent to quarantine.

Privacy (quality_policy.md §6 and §9): only file names, line numbers,
rule_ids, reasons and counts are read. Never a value of a row. Local only.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from quality.gx_suite import load_catalogue  # noqa: E402
from src.db import DB_PATH, get_connection  # noqa: E402
from src.quality_score import FILE_RULES_IN_REASON, load_policy  # noqa: E402

DB = Path(os.environ.get("FIREWALL_DB", DB_PATH))  # FIREWALL_DB: used by the tests

# Status colors (fixed palette), always shown with a label or an icon
STATUS_COLORS = {"green": "#0aac23", "orange": "#fbb315", "red": "#dc3c3d"}
STATUS_ICONS = {"green": "🟢", "orange": "🟠", "red": "🔴"}
LINE_COLOR = "#257de0"
NEUTRAL = "#8a8a8a"


# --- Data ---------------------------------------------------------------------

def load_data() -> dict[str, pd.DataFrame]:
    """Read the tables in one short read-only connection (no lock kept)."""
    with get_connection(DB, read_only=True) as con:
        return {
            "log": con.execute("SELECT * FROM ingestion_log ORDER BY day, file_name").df(),
            "scores": con.execute("SELECT * FROM quality_scores ORDER BY day").df(),
            "alerts": con.execute("""
                SELECT ts, day, severity, rule_id,
                       string_agg(recipient_role, ', ' ORDER BY recipient_role) AS recipients,
                       message
                FROM alerts GROUP BY ts, day, severity, rule_id, message
                ORDER BY ts DESC""").df(),
            # No DVF column here: privacy
            "quarantine": con.execute("""
                SELECT day, file_name, line_no, status, rule_ids_failed, reason
                FROM sales_quarantine ORDER BY day, file_name, line_no""").df(),
        }


def rules_of(rule_ids, reason) -> list[str]:
    """Rules of a quarantined row (row rules + file rule of a rejected file)."""
    rule_ids = rule_ids if isinstance(rule_ids, str) else ""  # empty cell = NaN
    reason = reason if isinstance(reason, str) else ""
    ids = [r for r in rule_ids.split(",") if r]
    match = FILE_RULES_IN_REASON.search(reason)
    if match:
        ids += [r.strip() for r in match.group(1).split(",") if r.strip() not in ids]
    return ids


# --- Charts -------------------------------------------------------------------

def status_scale() -> alt.Scale:
    return alt.Scale(domain=list(STATUS_COLORS), range=list(STATUS_COLORS.values()))


def trend_chart(daily: pd.DataFrame, policy: dict) -> alt.Chart:
    """Global score per day, threshold lines, rejected days at the bottom."""
    accepted = daily.loc[daily["file_status"] == "accepted", "score"]
    y_min = min(90.0, float(accepted.min()) - 2 if len(accepted) else 90.0)
    data = daily.assign(
        plotted=daily["score"].clip(lower=y_min),
        label=[("file rejected" if s == "rejected" else f"{v:g}%") if c == "red" else ""
               for v, c, s in zip(daily["score"], daily["color"], daily["file_status"])])

    y_scale = alt.Scale(domain=[y_min, 100], clamp=True)  # shared by every layer
    x = alt.X("day:O", title="Day", axis=alt.Axis(labelAngle=0))
    y = alt.Y("plotted:Q", title="Global score (%)", scale=y_scale)
    tooltip = [alt.Tooltip("day:O", title="Day"),
               alt.Tooltip("score:Q", title="Score (%)"),
               alt.Tooltip("color:N", title="Status"),
               alt.Tooltip("file_status:N", title="File"),
               alt.Tooltip("rows_ok:Q", title="Rows accepted"),
               alt.Tooltip("rows_in:Q", title="Rows received")]

    base = alt.Chart(data)
    line = base.mark_line(color=LINE_COLOR, strokeWidth=2).encode(x=x, y=y)
    points = base.mark_point(filled=True, size=120, opacity=1).encode(
        x=x, y=y, tooltip=tooltip,
        color=alt.Color("color:N", scale=status_scale(),
                        legend=alt.Legend(title="Status", orient="top")))
    # Direct labels on red days only: above the point, or right of it when rejected
    red = base.transform_filter("datum.file_status == 'accepted'")
    rejected = base.transform_filter("datum.file_status == 'rejected'")
    labels = (red.mark_text(dy=-14, fontWeight="bold").encode(x=x, y=y, text="label:N")
              + rejected.mark_text(align="left", dx=10, fontWeight="bold").encode(
                  x=x, y=y, text="label:N"))

    thresholds = pd.DataFrame([
        {"y": policy["score"]["green_min"], "text": f"green ≥ {policy['score']['green_min']:g}%"},
        {"y": policy["score"]["orange_min"], "text": f"red < {policy['score']['orange_min']:g}%"},
    ])
    y_rule = alt.Y("y:Q", scale=y_scale)
    rules = alt.Chart(thresholds).mark_rule(strokeDash=[4, 4], color=NEUTRAL).encode(y=y_rule)
    rule_labels = alt.Chart(thresholds).mark_text(
        align="left", baseline="top", dy=3, color=NEUTRAL).encode(
        y=y_rule, x=alt.value(4), text="text:N")

    return (rules + rule_labels + line + points + labels).properties(height=320)


def dimension_chart(scores: pd.DataFrame, policy: dict) -> alt.Chart:
    """Score of each dimension per day: colored cell + value written inside."""
    order = ["global", *policy["dimensions"]]
    data = scores.assign(
        text=scores["score"].map(lambda v: f"{v:g}"),
        ink=scores["color"].map(lambda c: "#0b0b0b" if c == "orange" else "#ffffff"))
    x = alt.X("day:O", title="Day", axis=alt.Axis(labelAngle=0),
              scale=alt.Scale(paddingInner=0.08))
    y = alt.Y("dimension:N", title=None, sort=order, scale=alt.Scale(paddingInner=0.08))
    cells = alt.Chart(data).mark_rect(cornerRadius=4).encode(
        x=x, y=y,
        color=alt.Color("color:N", scale=status_scale(),
                        legend=alt.Legend(title="Status", orient="top")),
        tooltip=[alt.Tooltip("day:O", title="Day"), alt.Tooltip("dimension:N"),
                 alt.Tooltip("score:Q", title="Score (%)"), alt.Tooltip("color:N", title="Status")])
    values = alt.Chart(data).mark_text(fontSize=12).encode(
        x=x, y=y, text="text:N", color=alt.Color("ink:N", scale=None))
    return (cells + values).properties(height=230)


# --- Page ---------------------------------------------------------------------

st.set_page_config(page_title="Data Quality Firewall", page_icon="🛡️", layout="wide")

head, refresh = st.columns([6, 1])
head.title("Data Quality Firewall · DVF Côte-d'Or 2024")
head.caption("Runs locally. Shows rule_ids and counts only, never a row value "
             "(quality_policy.md §9).")
refresh.button("Refresh", icon=":material/refresh:", width="stretch")

if not DB.exists():
    st.info("No database yet. Run `scripts/demo.sh` (or `python scripts/run_7_days.py`).")
    st.stop()
try:
    data = load_data()
except duckdb.Error:
    st.warning("The database is busy (an ingestion is running). Refresh in a few seconds.")
    st.stop()

policy = load_policy()
catalogue = pd.DataFrame(load_catalogue())
roles = {code: role.get("person", "") for code, role in policy["roles"].items()}
log, scores, alerts, quarantine = (data[k] for k in ("log", "scores", "alerts", "quarantine"))

if log.empty:
    st.info("Nothing ingested yet.")
    st.stop()

quarantine["rules"] = [rules_of(r, why) for r, why in
                       zip(quarantine["rule_ids_failed"], quarantine["reason"])]
owner_of = dict(zip(catalogue["rule_id"], catalogue["owner"]))
quarantine["owners"] = quarantine["rules"].map(
    lambda ids: ", ".join(sorted({owner_of.get(r, "?") for r in ids})))

# Daily view: global score + what happened to the files of the day
global_scores = scores[scores["dimension"] == "global"][["day", "score", "color"]]
files = log.groupby("day").agg(
    rows_in=("rows_in", "sum"), rows_ok=("rows_ok", "sum"),
    file_status=("file_status", lambda s: "rejected" if (s == "rejected").any() else "accepted"),
).reset_index()
daily = global_scores.merge(files, on="day")

# KPIs
last = daily.iloc[-1]
k1, k2, k3, k4 = st.columns(4)
k1.metric(f"Score day {last['day']}", f"{last['score']:g}%", border=True,
          help="Rows accepted / rows received")
k1.caption(f"{STATUS_ICONS[last['color']]} {last['color']}")
k2.metric("Files rejected", f"{(log['file_status'] == 'rejected').sum()} / {len(log)}", border=True)
k3.metric("Rows to fix (status new)", int((quarantine["status"] == "new").sum()), border=True)
k4.metric("Alerts raised", len(alerts), border=True)

# Latest alert, then the list
st.subheader("Alerts")
if alerts.empty:
    st.success("No alert raised.", icon="✅")
else:
    a = alerts.iloc[0]
    box = st.error if a["severity"] == "P1" else st.warning
    box(f"**{a['severity']} · day {a['day']} → {a['recipients']}**  \n{a['message']}", icon="🚨")
    with st.expander(f"All alerts ({len(alerts)})"):
        st.dataframe(alerts, hide_index=True, column_config={
            "ts": st.column_config.DatetimeColumn("Time", format="YYYY-MM-DD HH:mm:ss"),
            "rule_id": "Rules", "recipients": "Sent to (roles)"})

# Score trend
st.subheader("Quality score per day")
st.altair_chart(trend_chart(daily, policy), width="stretch")
with st.expander("Data"):
    st.dataframe(daily, hide_index=True)

st.subheader("Score per dimension")
st.altair_chart(dimension_chart(scores, policy), width="stretch")

# Rules and owners
st.subheader("Rules, owners and quarantine")
st.caption("Every rule goes back to an owner role (rule_catalogue.csv). "
           "The person holding each role is listed in policy.toml.")
exploded = quarantine.explode("rules")
counts = exploded.groupby("rules").size()
to_fix = exploded[exploded["status"] == "new"].groupby("rules").size()
rules_table = catalogue.assign(
    held_by=catalogue["owner"].map(roles),
    quarantined=catalogue["rule_id"].map(counts).fillna(0).astype(int),
    to_fix=catalogue["rule_id"].map(to_fix).fillna(0).astype(int),
)[["rule_id", "dimension", "column", "severity", "owner", "held_by", "approved_by",
   "approved_on", "quarantined", "to_fix", "business_meaning"]]
st.dataframe(rules_table, hide_index=True, column_config={
    "owner": "Owner (role)", "held_by": "Held by",
    "quarantined": st.column_config.NumberColumn("Rows quarantined"),
    "to_fix": st.column_config.NumberColumn("Still to fix"),
    "business_meaning": st.column_config.TextColumn("Business meaning", width="large")})

# Quarantined rows (no row value, only where and why)
st.subheader("Quarantined rows")
f1, f2 = st.columns(2)
day_choice = f1.selectbox("Day", ["All", *sorted(quarantine["day"].unique())])
status_choice = f2.multiselect("Status", ["new", "fixed", "replayed"],
                               default=["new", "fixed", "replayed"])
rows = quarantine[quarantine["status"].isin(status_choice)]
if day_choice != "All":
    rows = rows[rows["day"] == day_choice]
st.dataframe(rows.drop(columns=["rules"]), hide_index=True, column_config={
    "line_no": "Line", "rule_ids_failed": "Rules", "owners": "Owner (role)"})
st.caption(f"{len(rows)} row(s). Row values are only visible to the Custodian and the "
           "Steward (src/replay.py list --show-values).")
