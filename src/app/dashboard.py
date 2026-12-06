"""Streamlit dashboard: do announced Autobahn roadworks end on time?"""

from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st


def project_root() -> Path:
    """Find the project root by walking up to the folder containing pyproject.toml."""
    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").exists():
            return parent
    raise RuntimeError("pyproject.toml not found above the dashboard file")


SERVING = project_root() / "data" / "serving"

STATUS_COLORS = {
    "End date extended": "#d62728",
    "End date shortened": "#2ca02c",
    "Unchanged so far": "#1f77b4",
}


@st.cache_data(ttl=300)
def load(name: str) -> pd.DataFrame:
    path = SERVING / f"{name}.parquet"
    return duckdb.sql(f"SELECT * FROM read_parquet('{path}')").df()


def status_label(shift_days) -> str:
    if pd.notna(shift_days) and shift_days > 0:
        return "End date extended"
    if pd.notna(shift_days) and shift_days < 0:
        return "End date shortened"
    return "Unchanged so far"


st.set_page_config(page_title="Autobahn Roadworks Lifecycle", layout="wide")
st.title("Do Autobahn roadworks end on time?")
st.caption(
    "Source: Autobahn GmbH open API. Hourly snapshots are collected by this project. "
    "All times are UTC."
)

with st.expander("How to read this dashboard", expanded=True):
    st.markdown(
        "- **Project (measure):** one construction project. It can consist of several "
        "**phases**, and each phase has its own announced end date.\n"
        "- **Map points:** each point is one long-term roadwork phase that is in the "
        "latest snapshot, drawn at the coordinate the API gives for it.\n"
        "- **Colors:** the status of the whole *project* the point belongs to. "
        "Red means the announced project end moved later, green means earlier, and blue "
        "means no change has been observed *since we first saw it*. Blue does not mean "
        "'on time'.\n"
        "- **Observation window is short,** so treat the numbers as early indicators."
    )

snapshots = load("snapshot_log")
measures = load("fct_measure_lifecycle")
phases = load("fct_phase_lifecycle")
latest = load("latest_roadworks")

# --- Key numbers -----------------------------------------------------------
last_snapshot = snapshots["snapshot_ts"].max()
now = datetime.now(UTC).replace(tzinfo=None)
hours_since = (now - last_snapshot.to_pydatetime()).total_seconds() / 3600
extended = int((measures["project_end_shift_days"] > 0).sum())
shortened = int((measures["project_end_shift_days"] < 0).sum())

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Snapshots", len(snapshots), help="Number of collection runs stored so far.")
c2.metric(
    "Observed since",
    str(snapshots["snapshot_ts"].min().date()),
    help="Date of the first snapshot. Nothing before this date is known.",
)
c3.metric(
    "Hours since last snapshot",
    f"{hours_since:.1f}",
    help="A high value means collection has stopped or the data was not refreshed.",
)
c4.metric(
    "Projects tracked",
    len(measures),
    help="Distinct construction projects (measures) seen in any long-term roadwork.",
)
c5.metric(
    "Extended / shortened",
    f"{extended} / {shortened}",
    help="Projects whose announced end date moved later / earlier since first seen.",
)

# --- Map with legend and filters ---------------------------------------------
st.subheader("Long-term roadworks in the latest snapshot")

points = latest.dropna(subset=["lat", "lon"]).merge(
    measures[["measure_id", "project_end_shift_days"]], on="measure_id", how="left"
)
points["status"] = points["project_end_shift_days"].map(status_label)
points["project_end_shift_days"] = points["project_end_shift_days"].fillna(0)

st.sidebar.header("Filters")
road_choice = st.sidebar.multiselect("Motorway", sorted(points["road_id"].unique()))
status_choice = st.sidebar.multiselect(
    "Project status", list(STATUS_COLORS), default=list(STATUS_COLORS)
)
include_future = st.sidebar.checkbox("Include roadworks that have not started yet", value=True)

view = points[points["status"].isin(status_choice)]
if road_choice:
    view = view[view["road_id"].isin(road_choice)]
if not include_future:
    view = view[~view["future"]]

st.caption(f"Showing {len(view)} of {len(points)} roadworks. Hover a point for details.")

fig = px.scatter_map(
    view,
    lat="lat",
    lon="lon",
    color="status",
    color_discrete_map=STATUS_COLORS,
    category_orders={"status": list(STATUS_COLORS)},
    hover_name="title",
    hover_data={
        "road_id": True,
        "phase_end_utc": True,
        "project_end": True,
        "project_end_shift_days": True,
        "future": True,
        "lat": False,
        "lon": False,
        "status": False,
    },
    labels={
        "road_id": "Motorway",
        "phase_end_utc": "Phase end (UTC)",
        "project_end": "Project end",
        "project_end_shift_days": "Project end shift (days)",
        "future": "Not started yet",
    },
    center={"lat": 51.2, "lon": 10.4},
    zoom=5,
    height=600,
    map_style="open-street-map",
)
fig.update_traces(marker={"size": 9})
fig.update_layout(
    legend_title_text="Project end date",
    legend={"orientation": "h", "y": 1.02, "x": 0},
    margin={"l": 0, "r": 0, "t": 30, "b": 0},
)
st.plotly_chart(fig, use_container_width=True)

# --- Largest changes ---------------------------------------------------------
st.subheader("Phases whose announced end date moved")
st.caption(
    "Shift = latest announced phase end minus first announced phase end, in days. "
    "Positive means later than first announced."
)
shifts = phases[phases["end_shift_days"].fillna(0) != 0].sort_values(
    "end_shift_days", ascending=False
)
st.dataframe(
    shifts[
        [
            "identifier",
            "measure_id",
            "road_id",
            "announced_end_first",
            "announced_end_latest",
            "end_shift_days",
            "still_in_feed",
        ]
    ].rename(
        columns={
            "identifier": "Phase ID",
            "measure_id": "Project ID",
            "road_id": "Motorway",
            "announced_end_first": "First announced end",
            "announced_end_latest": "Latest announced end",
            "end_shift_days": "Shift (days)",
            "still_in_feed": "Still in feed",
        }
    ),
    use_container_width=True,
)

# --- Coverage ----------------------------------------------------------------
st.subheader("Collection coverage")
per_day = (
    snapshots.assign(day=snapshots["snapshot_ts"].dt.date)
    .groupby("day")
    .size()
    .rename("snapshots")
    .reset_index()
)
bar = px.bar(
    per_day,
    x="day",
    y="snapshots",
    labels={"day": "Day (UTC)", "snapshots": "Snapshots collected"},
)
st.plotly_chart(bar, use_container_width=True)
st.caption("Days with few snapshots mean data gaps. Gaps limit what the analysis can claim.")

with st.expander("Method and limits"):
    st.markdown(
        "- A roadwork leaving the feed does not prove it was finished.\n"
        "- Phases change more often than projects, so projects are the unit for "
        "overrun questions.\n"
        "- Status compares the first and the latest observed project end date only."
    )
